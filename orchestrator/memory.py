"""Procedure memory in Cognee.

Each learned procedure is written to Cognee as one short document. Recall is a
vector search over those documents (no LLM in the loop, about 0.3 s once warm).
The rule store then checks the stored conditions exactly, so a near match is
never applied.

Recall always reads the local store. When COGNEE_SERVICE_URL and COGNEE_API_KEY
are set, each stored procedure is also pushed to Cognee Cloud so the graph can
be shown there. That push is for display only: if it fails, nothing else changes.

Cognee is async and slow to import, so it lives on its own thread and event
loop. Every operation queues behind one lock: a recall issued while a procedure
is still being written (about 15 s) waits for that write to finish.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parent.parent
DATASET = "guardiandesk_procedures"
RECORD = re.compile(r"Record:\s*(\{.*\})")
CLOUD_TIMEOUT_S = 90
EMPTY_ERRORS = ("DatasetNotFoundError", "RecallPreconditionError")  # nothing stored yet


def _is_empty(exc: BaseException) -> bool:
    """Cognee raises (sometimes wrapped) when asked to recall before anything was stored."""
    text = f"{type(exc).__name__}: {exc}"
    return any(name in text for name in EMPTY_ERRORS)

_state: dict = {
    "enabled": False,   # a key is set and Cognee imported
    "ready": False,     # import and warm-up finished
    "error": None,      # last problem, cleared by the next success
    "version": None,
    "dataset": DATASET,
    "pending_writes": 0,
    # Display copy in Cognee Cloud: off | idle | pushing | pushed | failed
    "cloud": {"configured": False, "status": "off", "error": None},
}
_loop: Optional[asyncio.AbstractEventLoop] = None
_lock: Optional[asyncio.Lock] = None
_cognee = None
_search = None


def status() -> dict:
    return dict(_state)


def start() -> None:
    """Start Cognee in the background. Safe to call twice."""
    global _loop
    if _loop is not None:
        return
    key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not key:
        _state["error"] = "No LLM_API_KEY (or OPENAI_API_KEY) in .env: memory is the JSON file only"
        return
    os.environ["LLM_API_KEY"] = key
    base = ROOT / "data" / "cognee"
    # Cognee reads these at import time. Absolute paths keep its stores inside the repo's ignored data/ folder.
    os.environ.setdefault("SYSTEM_ROOT_DIRECTORY", str(base / "system"))
    os.environ.setdefault("DATA_ROOT_DIRECTORY", str(base / "data"))
    os.environ.setdefault("TELEMETRY_DISABLED", "true")
    os.environ.setdefault("CACHING", "false")  # no cached answers: every recall reads the stored procedures
    os.environ.setdefault("LOG_LEVEL", "ERROR")
    _state["enabled"] = True
    if _cloud_target():
        _state["cloud"] = {"configured": True, "status": "idle", "error": None}
    _loop = asyncio.new_event_loop()
    threading.Thread(target=_loop.run_forever, daemon=True, name="cognee").start()
    asyncio.run_coroutine_threadsafe(_init(), _loop)


async def _init() -> None:
    global _lock, _cognee, _search
    _lock = asyncio.Lock()
    async with _lock:
        started = time.time()
        try:
            import cognee
            from cognee import SearchType

            _cognee, _search = cognee, SearchType
            _state["version"] = getattr(cognee, "__version__", None)
        except Exception as exc:
            _state["enabled"] = False
            _state["error"] = f"Cognee failed to import: {type(exc).__name__}: {exc}"[:300]
            return
        try:  # pay the cold start (about 4 s) now, not on the first call of the demo
            await cognee.recall("warm up", query_type=SearchType.CHUNKS, datasets=[DATASET], top_k=1)
        except Exception as exc:
            if not _is_empty(exc):
                _state["error"] = f"Warm-up failed: {type(exc).__name__}: {exc}"[:300]
        _state["ready"] = True
        _state["init_seconds"] = round(time.time() - started, 1)


def document(rule: dict) -> str:
    """The text Cognee stores for one procedure. The last line is the machine-readable record."""
    when, src = rule["when"], rule["source_case"]
    steps = "; ".join(a["label"] for a in rule["source_actions"] if a.get("kind") != "reason")
    reason = (rule.get("reason") or "").strip()
    why = f'Reason the coordinator gave when asked why: "{reason}"\n' if reason else ""
    record = {"rule_id": rule["rule_id"], "key": rule["key"], "when": when, "action": rule["action"]}
    return (
        f"GuardianDesk learned procedure {rule['rule_id']}.\n"
        f"Applies when: case type is {when['case_type']}; coverage is {when['coverage']}; "
        f"cost estimate is {when['estimate_state']}.\n"
        f"Action: {rule['action']}. {rule['action_label']}.\n"
        f"Learned from the coordinator's actions on {src.get('call_id')} "
        f"(policy {src.get('policy_id')}, rider {src.get('rider_code')}): {steps}.\n"
        f"{why}"
        f"Record: {json.dumps(record, sort_keys=True)}"
    )


def _query(facts: dict) -> str:
    return (
        f"Which learned procedure applies? Case type is {facts['case_type']}; "
        f"coverage is {facts['coverage']}; cost estimate is {facts['estimate_state']}."
    )


def _submit(coro, timeout: float):
    return asyncio.run_coroutine_threadsafe(coro, _loop).result(timeout)


def _describe(exc: BaseException) -> str:
    return (f"{type(exc).__name__}: {exc}".rstrip(": ") or "timed out")[:240]


async def _remember(text: str) -> float:
    async with _lock:
        if _cognee is None:
            raise RuntimeError(_state["error"] or "Cognee is not available")
        started, last = time.time(), None
        for attempt in range(2):  # one retry: OpenAI rate limits are usually brief
            try:
                await _cognee.remember(text, dataset_name=DATASET, self_improvement=False)
                return round(time.time() - started, 1)
            except Exception as exc:
                last = exc
                if attempt == 0:
                    await asyncio.sleep(3)
        raise last


def _cloud_target() -> Optional[tuple[str, str]]:
    url, key = os.environ.get("COGNEE_SERVICE_URL"), os.environ.get("COGNEE_API_KEY")
    return (url.rstrip("/"), key) if url and key else None


async def _push() -> dict:
    """Copy the local graph to Cognee Cloud. Explicit credentials, so the SDK stays in local mode."""
    url, key = _cloud_target()
    async with _lock:
        started = time.time()
        # "preserve" uploads the graph as it is: no LLM calls on the cloud side.
        result = await asyncio.wait_for(_cognee.push(DATASET, url=url, api_key=key), CLOUD_TIMEOUT_S)
        return {
            "status": "pushed",
            "nodes": result.num_nodes,
            "edges": result.num_edges,
            "seconds": round(time.time() - started, 1),
            "error": None,
        }


def push_to_cloud(on_done: Optional[Callable[[dict], None]] = None) -> bool:
    """Push the local graph to Cognee Cloud in the background. Returns False when the cloud is not set up."""
    if not _state["enabled"] or not _cloud_target():
        return False
    _state["cloud"] = {"configured": True, "status": "pushing", "error": None}

    def finished(future) -> None:
        try:
            outcome = future.result()
        except Exception as exc:
            outcome = {"status": "failed", "error": _describe(exc)}
        _state["cloud"] = {"configured": True, "at": time.strftime("%H:%M:%S"), **outcome}
        if on_done:
            on_done(outcome)

    asyncio.run_coroutine_threadsafe(_push(), _loop).add_done_callback(finished)
    return True


def remember(rule: dict, on_done: Callable[[str, dict], None]) -> None:
    """Write a procedure to Cognee in the background, then report how it went.

    on_done is called once when the local write ends. If Cognee Cloud is set up it is
    called a second time, with the same result plus a "cloud" entry, when the push ends.
    """
    rule_id = rule["rule_id"]
    if not _state["enabled"]:
        on_done(rule_id, {"status": "json_only", "error": _state["error"]})
        return
    _state["pending_writes"] += 1

    def finished(future) -> None:
        _state["pending_writes"] -= 1
        try:
            stored = {"status": "stored", "seconds": future.result()}
        except Exception as exc:
            _state["error"] = _describe(exc)
            on_done(rule_id, {"status": "failed", "error": _state["error"]})
            return
        _state["error"] = None
        on_done(rule_id, stored)
        push_to_cloud(lambda outcome: on_done(rule_id, {**stored, "cloud": outcome}))

    asyncio.run_coroutine_threadsafe(_remember(document(rule)), _loop).add_done_callback(finished)


async def _recall(question: str, top_k: int) -> list[dict]:
    async with _lock:
        if _cognee is None:
            raise RuntimeError(_state["error"] or "Cognee is not available")
        try:
            entries = await _cognee.recall(question, query_type=_search.CHUNKS, datasets=[DATASET], top_k=top_k)
        except Exception as exc:
            if _is_empty(exc):
                return []
            raise
    found = []
    for entry in entries or []:
        data = entry.model_dump() if hasattr(entry, "model_dump") else (entry if isinstance(entry, dict) else {})
        text = data.get("text") or ""
        match = RECORD.search(text)
        if not match:  # e.g. Cognee's "memory is still warming up" marker
            continue
        try:
            record = json.loads(match.group(1))
        except ValueError:
            continue
        distance = data.get("score")
        found.append({**record, "text": text, "distance": round(distance, 3) if isinstance(distance, float) else None})
    return found


def recall(facts: dict, timeout: float = 60) -> dict:
    """Ask Cognee for procedures near these facts, closest first.

    Returns {"ok", "candidates", "seconds", "error"}. ok=False means Cognee could
    not be asked, and the caller should fall back to the JSON file.
    """
    if not _state["enabled"]:
        return {"ok": False, "candidates": [], "seconds": 0.0, "error": _state["error"] or "Cognee is off"}
    started = time.time()
    try:
        candidates = _submit(_recall(_query(facts), 8), timeout)
    except Exception as exc:
        _state["error"] = _describe(exc)
        return {"ok": False, "candidates": [], "seconds": round(time.time() - started, 1), "error": _state["error"]}
    _state["error"] = None
    return {"ok": True, "candidates": candidates, "seconds": round(time.time() - started, 1), "error": None}


async def _forget() -> None:
    async with _lock:
        if _cognee is not None:
            await _cognee.forget(everything=True)


def forget_all(timeout: float = 45) -> Optional[str]:
    """Wipe Cognee's memory. Returns an error message, or None when it worked."""
    if not _state["enabled"]:
        return None
    try:
        _submit(_forget(), timeout)
        return None
    except Exception as exc:
        _state["error"] = _describe(exc)
        return _state["error"]


async def _ask(question: str) -> str:
    async with _lock:
        if _cognee is None:
            raise RuntimeError(_state["error"] or "Cognee is not available")
        try:
            entries = await _cognee.recall(question, query_type=_search.GRAPH_COMPLETION, datasets=[DATASET], top_k=5)
        except Exception as exc:
            if _is_empty(exc):
                return "Nothing has been learned yet."
            raise
    for entry in entries or []:
        data = entry.model_dump() if hasattr(entry, "model_dump") else {}
        if data.get("kind") and data.get("text"):
            return data["text"]
    return "Nothing has been learned yet."


def ask(question: str, timeout: float = 60) -> dict:
    """Plain-English question over what has been learned (uses the LLM, about 3 s)."""
    if not _state["enabled"]:
        return {"ok": False, "answer": "", "error": _state["error"] or "Cognee is off"}
    try:
        return {"ok": True, "answer": _submit(_ask(question), timeout), "error": None}
    except Exception as exc:
        return {"ok": False, "answer": "", "error": _describe(exc)}


async def _graph() -> str:
    async with _lock:
        if _cognee is None:
            raise RuntimeError(_state["error"] or "Cognee is not available")
        target = ROOT / "data" / "cognee" / "graph.html"
        return await _cognee.visualize_graph(str(target), include_session_events=False, dataset=DATASET)


def graph_html(timeout: float = 45) -> dict:
    """Cognee's own drawing of the local memory, as a web page. Returns {"ok", "html", "error"}."""
    if not _state["enabled"]:
        return {"ok": False, "html": "", "error": _state["error"] or "Cognee is off"}
    try:
        return {"ok": True, "html": _submit(_graph(), timeout) or "", "error": None}
    except Exception as exc:
        return {"ok": False, "html": "", "error": _describe(exc)}
