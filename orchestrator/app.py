"""GuardianDesk orchestrator and coordinator screen.

    .venv/bin/uvicorn orchestrator.app:app --port 8000

Call transcript -> H session (ticket, portal lookup, recall from Cognee) -> either
reuse a learned procedure, or stop for the coordinator, capture her named actions
on the review card, and let H derive a procedure that the store validates.

The app, not the model, decides when a human is needed:
  - no learned procedure for the verified facts: ask once, then learn
  - a critical case (an exclusion, or cover that cannot be established): ask every time
  - the policy cannot be found, or H ends without a decision: human review
  - anything sent or paid: always a human
"""

from __future__ import annotations

import os
import re
import threading
import time
import traceback
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import memory, store, tickets
from .h_agent import run_call

ROOT = Path(__file__).resolve().parent.parent
HANDOFF_TIMEOUT_S = 300


def _load_dotenv() -> None:
    """Load .env. Blank values are skipped, so a key pasted on a later line still counts."""
    env = ROOT / ".env"
    if not env.exists():
        return
    values: dict[str, str] = {}
    for line in env.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            v = v.strip().strip("'\"")
            if v:
                values[k.strip()] = v
    for k, v in values.items():
        os.environ.setdefault(k, v)


_load_dotenv()
memory.start()  # Cognee imports and warms up in the background
app = FastAPI(title="GuardianDesk")
_lock = threading.Lock()
CASES: dict[str, dict] = {}
_waiters: dict[str, threading.Event] = {}

FIXTURES = {
    "UK-88412": "Caller: Hi, I've been admitted to hospital. Can you check my cover? My policy number is UK-88412.",
    "UK-99204": "Caller: Hello, I'm in hospital in Lisbon with chest pain. Am I covered? My policy number is UK-99204.",
    "UK-00000": "Caller: I've been admitted to hospital. My policy number is UK-00000.",
}
SOURCE_LABEL = {"cognee": "Cognee", "json_fallback": "the local file (Cognee fallback)", "json": "the local file"}


def _policy_id(raw: str) -> str:
    """Speech-to-text writes "UK88412"; the portal and our records use "UK-88412"."""
    m = re.fullmatch(r"\s*([A-Za-z]{2})[\s-]?(\d{5})\s*", raw or "")
    return f"{m.group(1).upper()}-{m.group(2)}" if m else raw


def _event(case: dict, text: str, kind: str = "info") -> None:
    case["events"].append({"t": time.strftime("%H:%M:%S"), "kind": kind, "text": text})


def _human_review(case: dict, reason: str, text: str) -> None:
    case["status"] = "human_review"
    case["stop"] = {"reason": reason, "text": text}
    _event(case, f"Routed to human review: {text}", "error")


def _fallback_draft(facts: dict) -> str:
    return (
        "Dear Billing Team,\n\n"
        f"We are the travel insurer for {facts.get('policyholder') or 'the patient'} "
        f"(policy {facts.get('policy_id', '')}), currently admitted to your facility. "
        "Please send us an itemised written cost estimate for the treatment provided and planned, "
        "so that we can assess a guarantee of payment.\n\n"
        "Kind regards,\nWrenfield Mutual Assistance Desk"
    )


def _run(call_id: str) -> None:
    case = CASES[call_id]

    def create_ticket(cid: str, summary: str) -> str:
        t = tickets.create(call_id, summary, case["transcript"])
        if case["ticket"] is None:
            _event(case, f"H created ticket {t['id']}" + (" (simulated, Zendesk not configured)" if t["simulated"] else ""), "tool")
        case["ticket"] = t
        return t["id"]

    def recall(case_type: str, coverage: str, estimate_state: str) -> dict:
        facts = {
            "case_type": case_type.strip().lower().replace(" ", "_"),
            "coverage": coverage.strip().lower(),
            "estimate_state": estimate_state.strip().lower(),
        }
        case["facts"].update(facts)
        critical = store.critical_reason(facts)
        if critical:
            case["critical"] = critical
            _event(case, f"Critical case: {critical}. A human decides these every time, so memory is not used", "critical")
            return {
                "found": False,
                "critical": True,
                "reason": critical,
                "instruction": "Call hand_off_to_coordinator now with the facts and the exact rider text.",
            }
        rule, info = store.recall(**facts)
        case["memory"] = info
        where = SOURCE_LABEL[info["source"]]
        if info["source"] == "json_fallback":
            _event(case, f"Cognee could not answer ({info.get('note')}); used the local audit file", "error")
        if rule is None:
            _event(case, f"Asked {where}: no learned procedure for these facts ({info['seconds']}s)", "recall")
            return {
                "found": False,
                "instruction": "Call hand_off_to_coordinator now with the facts and the exact rider text.",
            }
        case["rule_used"], case["rule_action"] = rule["rule_id"], rule["action"]
        _event(
            case,
            f"Recalled {rule['rule_id']} from {where} in {info['seconds']}s: {rule['action_label']} "
            f"(learned from {rule['source_case']['call_id']})",
            "recall",
        )
        return {
            "found": True,
            "rule_id": rule["rule_id"],
            "action": rule["action"],
            "action_label": rule["action_label"],
            "learned_from_call": rule["source_case"]["call_id"],
            "draft_request_needed": rule["action"] in store.NEEDS_DRAFT,
            "instruction": "Follow this procedure. Do not call hand_off_to_coordinator. Answer with handled_by='learned_procedure'.",
        }

    def hand_off(facts: dict) -> dict:
        if case["rule_used"]:  # the agent may not stop for a human when a learned procedure applies
            return {"error": f"Procedure {case['rule_used']} applies to this case. Follow it; do not hand off."}
        if case["handoffs"] == 0:  # H may repeat a tool call; count and announce the handoff once
            facts["policy_id"] = _policy_id(facts.get("policy_id", ""))
            for k in store.FACT_KEYS:  # the facts memory was asked about stay authoritative
                if k in case["facts"]:
                    facts.pop(k, None)
            case["facts"].update(facts)
            case["handoffs"] = 1
            critical = case.get("critical")
            case["stop"] = (
                {"reason": "critical", "text": f"Critical: {critical}. A human decides these every time."}
                if critical
                else {"reason": "no_learned_procedure", "text": "No learned procedure for this situation yet."}
            )
            case["status"] = "awaiting_coordinator"
            _event(case, f"H stopped for the coordinator. {case['stop']['text']}", "handoff")
        if not _waiters.setdefault(call_id, threading.Event()).wait(HANDOFF_TIMEOUT_S):
            _event(case, "Coordinator did not respond in time", "error")
            return {"error": "The coordinator did not respond. Answer with handled_by='human_review'."}
        chosen = next((a["action"] for a in case["actions"] if a["kind"] == "choice"), None)
        if case["status"] == "awaiting_coordinator":
            case["status"] = "learning"
            _event(case, "Coordinator's action trace returned to H", "handoff")
        result = {
            "coordinator_actions": case["actions"],
            "chosen_action": chosen,
            "draft_request_needed": chosen in store.NEEDS_DRAFT,
        }
        if case.get("critical"):
            result["instruction"] = (
                "This is a critical case and is never automated. Do NOT call save_procedure. "
                "Answer now with handled_by='coordinator_handoff'."
            )
        else:
            result["instruction"] = (
                f"Call save_procedure once: conditions equal to this case's verified facts, action '{chosen}'. "
                "Then answer with handled_by='coordinator_handoff'."
            )
        return result

    def on_memory(rule_id: str, result: dict) -> None:
        cloud = result.get("cloud")
        if cloud:  # second report: the display copy in Cognee Cloud
            if cloud["status"] == "pushed":
                _event(case, f"Cognee Cloud updated with {rule_id}: {cloud['nodes']} nodes, {cloud['edges']} edges in {cloud['seconds']}s", "learn")
            else:
                _event(case, f"Cognee Cloud was not updated ({cloud['error']}); local memory is unaffected", "error")
        elif result["status"] == "stored":
            _event(case, f"Cognee stored {rule_id} in {result['seconds']}s", "learn")
        elif result["status"] == "failed":
            _event(case, f"Cognee could not store {rule_id} ({result['error']}); it is kept in the local audit file", "error")

    def save(proposed: dict) -> dict:
        r = store.save(
            proposed,
            source_case={**case["facts"], "call_id": call_id},
            observed_actions=case["actions"],
            on_memory=on_memory,
        )
        if r.get("saved"):
            if not case["rule_saved"]:
                _event(case, f"Procedure {r['rule_id']} validated against her actions and saved; writing it to Cognee", "learn")
            case["rule_saved"] = r["rule_id"]
        else:
            _event(case, f"Procedure not saved: {r['error']}", "info" if case.get("critical") else "error")
        return r

    def on_session(sid: str, url: str | None) -> None:
        case["session_id"], case["agent_view_url"] = sid, url
        _event(case, f"H session {sid[:8]} started in the legacy portal", "h")

    try:
        outcome, meta = run_call(
            call_id=call_id,
            transcript=case["transcript"],
            create_ticket=create_ticket,
            recall_procedure=recall,
            hand_off=hand_off,
            save_procedure=save,
            on_session=on_session,
        )
        case["meta"] = meta
        if outcome is None:
            _human_review(case, "no_answer", f"H gave no valid answer ({meta.get('status')}).")
            return
        outcome.policy_id = _policy_id(outcome.policy_id)
        out = outcome.model_dump()
        for k in ("policy_id", "policyholder", "case_type", "coverage", "estimate_state", "rider_code", "rider_excerpt"):
            if out.get(k):
                case["facts"].setdefault(k, out[k])
        case["outcome"] = out
        if not outcome.policy_found or outcome.handled_by == "human_review":
            _human_review(case, "lookup_failed", "The policy lookup failed or was ambiguous, so GuardianDesk did not act.")
            return

        # What happened is read from the tool calls, not from what H says happened.
        chosen = next((a["action"] for a in case["actions"] if a["kind"] == "choice"), None)
        coordinator_saved = any(a["kind"] == "save" for a in case["actions"])
        if case["rule_used"] and not case["handoffs"]:
            path, action = "learned_procedure", case["rule_action"]
        elif case["handoffs"] and coordinator_saved:
            path, action = "coordinator_handoff", chosen
        else:
            _human_review(case, "no_decision", "H finished without a recalled procedure or a coordinator decision.")
            return
        out.update(
            handled_by=path,
            action=action,
            rule_id=case["rule_used"] or case["rule_saved"] or "",
            customer_response=store.REPLIES[action],  # fixed wording: never claims anything was sent
        )
        if action in store.NEEDS_DRAFT:
            out["draft_request"] = out.get("draft_request") or _fallback_draft(case["facts"])
            tickets.add_internal_note(call_id, "UNSENT DRAFT (needs coordinator approval)\n\n" + out["draft_request"])
        else:
            out["draft_request"] = ""
        case["status"] = "done"
        _event(case, f"H finished in {meta['seconds']}s ({path.replace('_', ' ')})", "h")
    except Exception as exc:  # the demo must degrade to a human, never crash
        case["error"] = f"{type(exc).__name__}: {exc}"[:300]
        _human_review(case, "error", case["error"])
        traceback.print_exc()


_call_seq = 0


def _next_call_number() -> int:
    """Number calls after any call a learned procedure already names, so IDs stay unique across restarts."""
    global _call_seq
    learned_from = [
        int(m.group(1))
        for r in store.all_rules()
        if (m := re.fullmatch(r"call-(\d+)", r["source_case"].get("call_id") or ""))
    ]
    _call_seq = max([_call_seq, *learned_from]) + 1
    return _call_seq


class NewCall(BaseModel):
    transcript: str | None = None
    policy: str | None = None


@app.post("/api/calls")
def new_call(body: NewCall) -> dict:
    transcript = body.transcript or FIXTURES.get(body.policy or "UK-88412")
    if not transcript:
        raise HTTPException(400, "No transcript")
    with _lock:
        call_id = f"call-{_next_call_number():03d}"
        CASES[call_id] = {
            "call_id": call_id,
            "transcript": transcript,
            "transcript_source": "ElevenLabs Scribe" if body.transcript else "prepared transcript (fixture)",
            "status": "running",
            "started": time.strftime("%H:%M:%S"),
            "ticket": None,
            "facts": {},
            "actions": [],
            "handoffs": 0,
            "events": [],
            "outcome": None,
            "rule_used": None,
            "rule_action": None,
            "rule_saved": None,
            "critical": None,  # why this case always needs a human, if it does
            "stop": None,      # why H stopped for a human: {"reason", "text"}
            "memory": None,    # how memory answered: {"source", "seconds", "distance", "text", "note"}
            "session_id": None,
            "agent_view_url": None,
        }
    _event(CASES[call_id], f"Call transcript received ({CASES[call_id]['transcript_source']})")
    threading.Thread(target=_run, args=(call_id,), daemon=True).start()
    return {"call_id": call_id}


class Action(BaseModel):
    kind: str  # open_evidence | choice | save
    action: str | None = None


@app.post("/api/cases/{call_id}/actions")
def record_action(call_id: str, body: Action) -> dict:
    """Capture one named coordinator action from the review card."""
    case = CASES.get(call_id)
    if not case or case["status"] != "awaiting_coordinator":
        raise HTTPException(409, "Case is not waiting for the coordinator")
    labels = {
        "open_evidence": f"Opened rider {case['facts'].get('rider_code', '')} evidence",
        "choice": f"Chose: {store.ACTIONS.get(body.action or '', body.action)}",
        "save": "Clicked Save draft",
    }
    if body.kind not in labels or (body.kind == "choice" and body.action not in store.ACTIONS):
        raise HTTPException(400, "Unknown action")
    if body.kind == "save" and not any(a["kind"] == "choice" for a in case["actions"]):
        raise HTTPException(400, "Choose an action before saving")
    if body.kind == "choice":  # the last choice before saving is the one that counts
        case["actions"] = [a for a in case["actions"] if a["kind"] != "choice"]
    entry = {"kind": body.kind, "label": labels[body.kind], "t": time.strftime("%H:%M:%S")}
    if body.action:
        entry["action"] = body.action
    case["actions"].append(entry)
    _event(case, f"Coordinator: {entry['label']}", "coordinator")
    if body.kind == "save":
        _waiters.setdefault(call_id, threading.Event()).set()
    return {"ok": True}


@app.post("/api/transcribe")
async def transcribe(file: UploadFile) -> dict:
    """Call audio (a staged recording or a browser microphone capture) -> transcript, with ElevenLabs Scribe."""
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise HTTPException(503, "ELEVENLABS_API_KEY is not set")
    audio = await file.read()
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": key},
            data={"model_id": "scribe_v1"},
            files={"file": (file.filename or "call.mp3", audio, file.content_type or "audio/mpeg")},
        )
    if not r.is_success:
        raise HTTPException(502, f"ElevenLabs error {r.status_code}: {r.text[:200]}")
    return {"transcript": r.json().get("text", "")}


class Question(BaseModel):
    question: str


@app.post("/api/memory/ask")
def ask_memory(body: Question) -> dict:
    """Ask Cognee, in plain English, what GuardianDesk has learned. For the demo, not the call flow."""
    return memory.ask(body.question)


@app.get("/api/state")
def state() -> dict:
    mem = memory.status()
    return {
        "cases": list(CASES.values()),
        "rules": store.all_rules(),
        "actions": store.ACTIONS,
        "memory": mem,
        "integrations": {
            "zendesk": tickets.configured(),
            "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY")),
            "cognee": bool(mem["enabled"]),
        },
    }


@app.post("/api/reset")
def reset() -> dict:
    if any(c["status"] in ("running", "awaiting_coordinator", "learning") for c in CASES.values()):
        raise HTTPException(409, "A call is still in progress")
    global _call_seq
    CASES.clear()
    _waiters.clear()
    tickets.reset()
    _call_seq = 0
    return {"ok": True, "memory_error": store.clear()}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "dashboard" / "index.html")
