"""GuardianDesk orchestrator and coordinator screen.

    .venv/bin/uvicorn orchestrator.app:app --port 8000

Call transcript -> H session (ticket, portal lookup, recall) -> either reuse a
learned procedure, or hand off to the coordinator, capture her named actions on
the review card, and let H derive a procedure that the store validates.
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

from . import store, tickets
from .h_agent import run_call

ROOT = Path(__file__).resolve().parent.parent
HANDOFF_TIMEOUT_S = 300


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


_load_dotenv()
app = FastAPI(title="GuardianDesk")
_lock = threading.Lock()
CASES: dict[str, dict] = {}
_waiters: dict[str, threading.Event] = {}

FIXTURES = {
    "UK-88412": "Caller: Hi, I've been admitted to hospital. Can you check my cover? My policy number is UK-88412.",
    "UK-99204": "Caller: Hello, I'm in hospital in Lisbon with chest pain. Am I covered? My policy number is UK-99204.",
    "UK-00000": "Caller: I've been admitted to hospital. My policy number is UK-00000.",
}


def _policy_id(raw: str) -> str:
    """Speech-to-text writes "UK88412"; the portal and our records use "UK-88412"."""
    m = re.fullmatch(r"\s*([A-Za-z]{2})[\s-]?(\d{5})\s*", raw or "")
    return f"{m.group(1).upper()}-{m.group(2)}" if m else raw


def _event(case: dict, text: str, kind: str = "info") -> None:
    case["events"].append({"t": time.strftime("%H:%M:%S"), "kind": kind, "text": text})


def _run(call_id: str) -> None:
    case = CASES[call_id]

    def create_ticket(cid: str, summary: str) -> str:
        t = tickets.create(call_id, summary, case["transcript"])
        case["ticket"] = t
        _event(case, f"H created ticket {t['id']}" + (" (simulated, Zendesk not configured)" if t["simulated"] else ""), "tool")
        return t["id"]

    def recall(case_type: str, coverage: str, estimate_state: str) -> dict:
        r = store.recall(case_type, coverage, estimate_state)
        case["facts"].update(case_type=case_type, coverage=coverage, estimate_state=estimate_state)
        if r["found"]:
            case["rule_used"] = r["rule_id"]
            _event(case, f"H recalled procedure {r['rule_id']}: {r['action_label']}", "recall")
        else:
            _event(case, "H found no saved procedure for these facts", "recall")
        return r

    def hand_off(facts: dict) -> dict:
        facts["policy_id"] = _policy_id(facts.get("policy_id", ""))
        case["facts"].update(facts)
        case["handoffs"] += 1
        case["status"] = "awaiting_coordinator"
        _event(case, f"H handed the case to the coordinator: {facts.get('reason', '')}", "handoff")
        ev = _waiters.setdefault(call_id, threading.Event())
        if not ev.wait(HANDOFF_TIMEOUT_S):
            _event(case, "Coordinator did not respond in time", "error")
            return {"error": "The coordinator did not respond. Answer with handled_by='human_review'."}
        case["status"] = "learning"
        _event(case, "Coordinator's action trace returned to H", "handoff")
        return {
            "coordinator_actions": case["actions"],
            "allowed_actions": store.ACTIONS,
            "instruction": "Call save_procedure with this case's verified facts as conditions and the action ID she chose.",
        }

    def save(proposed: dict) -> dict:
        r = store.save(proposed, source_case={**case["facts"], "call_id": call_id}, observed_actions=case["actions"])
        if r.get("saved"):
            case["rule_saved"] = r["rule_id"]
            _event(case, f"Procedure {r['rule_id']} validated against her actions and saved", "learn")
        else:
            _event(case, f"Proposed procedure rejected: {r['error']}", "error")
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
            case["status"] = "human_review"
            _event(case, f"H gave no valid answer ({meta.get('status')}): routed to human review", "error")
            return
        outcome.policy_id = _policy_id(outcome.policy_id)
        case["outcome"] = outcome.model_dump()
        for k in ("policy_id", "policyholder", "case_type", "coverage", "estimate_state", "rider_code", "rider_excerpt"):
            if getattr(outcome, k):
                case["facts"].setdefault(k, getattr(outcome, k))
        if not outcome.policy_found or outcome.handled_by == "human_review":
            case["status"] = "human_review"
            _event(case, "Policy lookup failed or was ambiguous: routed to human review", "error")
            return
        case["status"] = "done"
        if outcome.draft_request:
            tickets.add_internal_note(call_id, "UNSENT DRAFT (needs coordinator approval)\n\n" + outcome.draft_request)
        _event(case, f"H finished in {meta['seconds']}s ({outcome.handled_by.replace('_', ' ')})", "h")
    except Exception as exc:  # demo must degrade to a human, never crash
        case["status"] = "human_review"
        case["error"] = f"{type(exc).__name__}: {exc}"[:300]
        _event(case, f"Error: {case['error']}: routed to human review", "error")
        traceback.print_exc()


class NewCall(BaseModel):
    transcript: str | None = None
    policy: str | None = None


@app.post("/api/calls")
def new_call(body: NewCall) -> dict:
    transcript = body.transcript or FIXTURES.get(body.policy or "UK-88412")
    if not transcript:
        raise HTTPException(400, "No transcript")
    with _lock:
        call_id = f"call-{len(CASES) + 1:03d}"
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
            "rule_saved": None,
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
    """Staged call recording -> transcript, with ElevenLabs Scribe."""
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


@app.get("/api/state")
def state() -> dict:
    return {
        "cases": list(CASES.values()),
        "rules": store.all_rules(),
        "actions": store.ACTIONS,
        "integrations": {
            "zendesk": tickets.configured(),
            "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY")),
        },
    }


@app.post("/api/reset")
def reset() -> dict:
    if any(c["status"] in ("running", "awaiting_coordinator", "learning") for c in CASES.values()):
        raise HTTPException(409, "A call is still in progress")
    CASES.clear()
    _waiters.clear()
    tickets.reset()
    store.clear()
    return {"ok": True}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "dashboard" / "index.html")
