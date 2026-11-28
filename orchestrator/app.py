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

import contextlib
import hashlib
import os
import re
import threading
import time
import traceback
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from . import incidents, memory, store, tickets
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


@contextlib.asynccontextmanager
async def _lifespan(_: FastAPI):
    threading.Thread(target=_warm_voice, daemon=True).start()  # have the spoken lines ready before a case needs them
    yield


app = FastAPI(title="GuardianDesk", lifespan=_lifespan)
_lock = threading.Lock()
CASES: dict[str, dict] = {}
_waiters: dict[str, threading.Event] = {}

FIXTURES = {
    "UK-88412": "Caller: Hi, I've been admitted to hospital. Can you check my cover? My policy number is UK-88412.",
    "UK-99204": "Caller: Hello, I'm in hospital in Lisbon with chest pain. Am I covered? My policy number is UK-99204.",
    "UK-00000": "Caller: I've been admitted to hospital. My policy number is UK-00000.",
}
SOURCE_LABEL = {"cognee": "Cognee", "json_fallback": "the local file (Cognee fallback)", "json": "the local file"}
VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "Xb7hH8MSUJpSbSDYk0k2")  # "Alice": clear, British
VOICE_DIR = ROOT / "data" / "voice"


def _voice_lines() -> dict[str, str]:
    return {"stuck": store.STUCK_PROMPT, **{f"why_{action}": q for action, q in store.WHY_PROMPTS.items()}}


def _speech(name: str) -> Path | None:
    """ElevenLabs audio for one of GuardianDesk's spoken lines. Generated once, then served from disk."""
    text, key = _voice_lines().get(name), os.environ.get("ELEVENLABS_API_KEY")
    if not text or not key:
        return None
    path = VOICE_DIR / f"{name}-{hashlib.sha1((VOICE_ID + text).encode()).hexdigest()[:10]}.mp3"
    if not path.exists():
        r = httpx.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": key},
            json={"text": text, "model_id": "eleven_flash_v2_5"},
            timeout=30,
        )
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("audio"):
            return None
        VOICE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
    return path


def _warm_voice() -> None:
    for name in _voice_lines():
        try:
            _speech(name)
        except Exception:
            pass  # no audio is not fatal: the question is always shown as text too


def _policy_id(raw: str) -> str:
    """Speech-to-text writes "UK88412"; the portal and our records use "UK-88412"."""
    m = re.fullmatch(r"\s*([A-Za-z]{2})[\s-]?(\d{5})\s*", raw or "")
    return f"{m.group(1).upper()}-{m.group(2)}" if m else raw


SPOKEN_POLICY = re.compile(r"(?<![A-Za-z])([A-Za-z])[\s.]*([A-Za-z])[\s.:-]*((?:\d[\s-]*){5})(?!\d)")


def _spoken_policy(transcript: str) -> str | None:
    """The policy number the caller gave, as UK-88412, or None if they gave none.

    The app reads it, not the model: with no number in the transcript, H once opened a
    demo policy listed on the portal's welcome page and answered for the wrong customer.
    """
    m = SPOKEN_POLICY.search(transcript or "")
    if not m:
        return None
    return f"{m.group(1)}{m.group(2)}".upper() + "-" + re.sub(r"\D", "", m.group(3))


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


VERIFIED_TTL_S = float(os.environ.get("PORTAL_CHECK_TTL_S", "600"))  # 0 = check the portal on every call
_verified: dict[str, dict] = {}  # policy number -> the last successful portal check: {"at", "call_id", "facts"}


def _recent_check(policy: str | None) -> dict | None:
    """The last portal check of this policy, if it is recent enough to rely on.

    A second call about a policy H read a minute ago does not need the portal read again. Critical
    cases are never reused: they go through the portal and a human every time.
    """
    entry = _verified.get(policy or "")
    if not entry or VERIFIED_TTL_S <= 0 or time.time() - entry["at"] > VERIFIED_TTL_S:
        return None
    return None if store.critical_reason(entry["facts"]) else entry


def _remember_check(call_id: str, case: dict) -> None:
    """Note that H has just read this policy in the portal, for the next call about it."""
    if case.get("critical") or not case["facts"].get("coverage"):
        return
    _verified[case["spoken_policy"]] = {
        "at": case.get("checked_at") or time.time(),
        "call_id": call_id,
        "facts": {k: case["facts"].get(k, "") for k in (*store.FACT_KEYS, "policyholder", "rider_code", "rider_excerpt")},
    }


def _run(call_id: str) -> None:
    case = CASES[call_id]
    began = time.time()

    def recall(case_type: str, coverage: str, estimate_state: str) -> dict:
        facts = {
            "case_type": case_type.strip().lower().replace(" ", "_"),
            "coverage": coverage.strip().lower(),
            "estimate_state": estimate_state.strip().lower(),
        }
        case["facts"].update(facts)
        if case.get("verified_from") is None:  # H has just read these facts off the portal
            case["checked_at"] = time.time()
        critical = store.critical_reason(facts)
        if critical:
            case["critical"] = critical
            _event(case, f"Critical case: {critical}. A human decides these every time, so memory is not used", "critical")
            if case["incident"] is None:  # H may repeat a tool call; raise the incident once
                inc = incidents.create(call_id, case["spoken_policy"], critical, (case["ticket"] or {}).get("id", ""))
                case["incident"] = inc
                _event(case, f"Incident {inc['reference']} raised" + (f" ({inc['error']})" if inc["error"] else ""), "critical")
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
        if rule.get("reason"):
            _event(case, f'Why, in the coordinator\'s own words: "{rule["reason"]}"', "recall")
        return {
            "found": True,
            "rule_id": rule["rule_id"],
            "action": rule["action"],
            "action_label": rule["action_label"],
            "learned_from_call": rule["source_case"]["call_id"],
            "draft_request_needed": rule["action"] in store.NEEDS_DRAFT,
            "reason_the_coordinator_gave": rule.get("reason", ""),
            "instruction": "Follow this procedure. Do not call hand_off_to_coordinator. Answer with handled_by='learned_procedure'.",
        }

    def hand_off(facts: dict) -> dict:
        if case["rule_used"]:  # the agent may not stop for a human when a learned procedure applies
            return {"error": f"Procedure {case['rule_used']} applies to this case. Follow it; do not hand off."}
        opened = _policy_id(facts.get("policy_id", ""))
        if opened != case["spoken_policy"]:  # never ask the coordinator about someone else's policy
            return {"error": f"You opened policy {opened} but the caller's policy is {case['spoken_policy']}. Search for {case['spoken_policy']}."}
        if case["handoffs"] == 0:  # H may repeat a tool call; count and announce the handoff once
            facts["policy_id"] = opened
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
            # File the procedure the moment she saves: her choice plus the facts H verified. Memory starts
            # writing at once, so the next call does not wait for H to get round to it.
            filed = save({"when": {k: case["facts"].get(k) for k in store.FACT_KEYS}, "action": chosen, "description": ""})
            _remember_check(call_id, case)
            if filed.get("saved"):
                result["rule_id"] = filed["rule_id"]
                result["instruction"] = (
                    f"The procedure is saved as {filed['rule_id']}. Do not call save_procedure. "
                    f"Answer now with handled_by='coordinator_handoff' and rule_id='{filed['rule_id']}'."
                )
            else:
                result["instruction"] = "Answer now with handled_by='coordinator_handoff'."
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

    def conclude(out: dict, how: str) -> None:
        """Close the case from what actually happened (the tool calls), not from what H says happened."""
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
        _event(case, f"{how} ({path.replace('_', ' ')})", "h")

    try:
        ticket = tickets.create(call_id, f"Assistance call about policy {case['spoken_policy']}", case["transcript"])
        case["ticket"] = ticket
        _event(case, f"Ticket {ticket['id']} opened", "tool")

        # A policy H read in the portal a few minutes ago is not read again: go straight to memory.
        recent = _recent_check(case["spoken_policy"])
        wanted = {k: recent["facts"][k] for k in store.FACT_KEYS} if recent else None
        if recent and any(r["when"] == wanted for r in store.all_rules()):
            age = int(time.time() - recent["at"])
            facts = recent["facts"]
            _event(case, f"Policy {case['spoken_policy']} was checked in the policy system {age}s ago on {recent['call_id']}, so H did not check it again", "h")
            case["verified_from"] = {"call_id": recent["call_id"], "seconds_ago": age}
            case["facts"].update({k: v for k, v in facts.items() if v}, policy_id=case["spoken_policy"])
            if recall(*(facts[k] for k in store.FACT_KEYS)).get("found"):
                out = {
                    "policy_found": True, "policy_id": case["spoken_policy"], "policyholder": facts.get("policyholder", ""),
                    **{k: facts[k] for k in store.FACT_KEYS},
                    "rider_code": facts.get("rider_code", ""), "rider_excerpt": facts.get("rider_excerpt", ""),
                    "ticket_id": ticket["id"], "draft_request": "",
                }
                case["outcome"] = out
                case["meta"] = {"seconds": round(time.time() - began, 1), "status": "portal check reused", "session_id": None, "agent_view_url": None, "error": None}
                conclude(out, f"Answered in {case['meta']['seconds']}s with no H session")
                return
            case["verified_from"] = None  # memory did not return it after all: read the portal as usual

        outcome, meta = run_call(
            call_id=call_id,
            transcript=case["transcript"],
            policy_id=case["spoken_policy"],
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
        if outcome.policy_id != case["spoken_policy"]:
            _human_review(
                case,
                "policy_mismatch",
                f"H read policy {outcome.policy_id}, but the caller said {case['spoken_policy']}. GuardianDesk did not act.",
            )
            return

        out["ticket_id"] = ticket["id"]
        conclude(out, f"H finished in {meta['seconds']}s")
        if case["status"] == "done":
            _remember_check(call_id, case)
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
            "spoken_policy": _spoken_policy(transcript),  # read from the transcript by the app
            "verified_from": None,  # set when a recent portal check was reused: {"call_id", "seconds_ago"}
            "checked_at": None,  # when H reported what it read in the portal on this call
            "critical": None,  # why this case always needs a human, if it does
            "incident": None,  # raised for a critical case: {"reference", "title", "simulated", "url", "error", "at"}
            "stop": None,      # why H stopped for a human: {"reason", "text"}
            "memory": None,    # how memory answered: {"source", "seconds", "distance", "text", "note"}
            "session_id": None,
            "agent_view_url": None,
        }
    case = CASES[call_id]
    _event(case, f"Call transcript received ({case['transcript_source']})")
    if case["spoken_policy"] is None:  # nothing to look up: do not let the agent pick a policy
        _human_review(case, "no_policy_number", "The caller gave no policy number, so GuardianDesk did not look anything up.")
        return {"call_id": call_id}
    threading.Thread(target=_run, args=(call_id,), daemon=True).start()
    return {"call_id": call_id}


class Action(BaseModel):
    kind: str  # open_evidence | choice | reason | save
    action: str | None = None
    text: str | None = None  # for "reason": what she said when asked why


@app.post("/api/cases/{call_id}/actions")
def record_action(call_id: str, body: Action) -> dict:
    """Capture one named coordinator action from the review card."""
    case = CASES.get(call_id)
    if not case or case["status"] != "awaiting_coordinator":
        raise HTTPException(409, "Case is not waiting for the coordinator")
    labels = {
        "open_evidence": f"Opened rider {case['facts'].get('rider_code', '')} evidence",
        "choice": f"Chose: {store.ACTIONS.get(body.action or '', body.action)}",
        "reason": f'Said why: "{(body.text or "").strip()[:400]}"',
        "portal": f"In the portal: {(body.text or '').strip()[:140]}",  # sent by the watcher on the portal page
        "save": "Clicked Save draft",
    }
    if body.kind not in labels or (body.kind == "choice" and body.action not in store.ACTIONS):
        raise HTTPException(400, "Unknown action")
    if body.kind in ("reason", "portal") and len((body.text or "").strip()) < 3:
        raise HTTPException(400, "Nothing was heard" if body.kind == "reason" else "Nothing to note")
    if body.kind == "portal" and case["actions"] and case["actions"][-1]["label"] == labels["portal"]:
        return {"ok": True}  # the same step twice in a row is one note
    if body.kind == "save" and not any(a["kind"] == "choice" for a in case["actions"]):
        raise HTTPException(400, "Choose an action before saving")
    if body.kind in ("choice", "reason"):  # the last choice, and the last reason, before saving are the ones that count
        case["actions"] = [a for a in case["actions"] if a["kind"] != body.kind]
    entry = {"kind": body.kind, "label": labels[body.kind], "t": time.strftime("%H:%M:%S")}
    if body.action:
        entry["action"] = body.action
    if body.kind == "reason":
        chosen = next((a["action"] for a in case["actions"] if a["kind"] == "choice"), None)
        entry.update(text=body.text.strip()[:400], question=store.WHY_PROMPTS.get(chosen, "Why?"))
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


@app.post("/api/memory/push")
def push_memory() -> dict:
    """Copy the local Cognee graph to Cognee Cloud now. Progress shows under memory.cloud in /api/state."""
    if not memory.push_to_cloud():
        raise HTTPException(503, "Cognee Cloud is not set up: add COGNEE_SERVICE_URL and COGNEE_API_KEY to .env")
    return {"started": True}


@app.get("/api/state")
def state() -> dict:
    mem = memory.status()
    return {
        "cases": list(CASES.values()),
        "rules": store.all_rules(),
        "actions": store.ACTIONS,
        "prompts": {"stuck": store.STUCK_PROMPT, "why": store.WHY_PROMPTS},  # spoken at /api/voice/stuck and /api/voice/why_<action>
        "memory": mem,
        "integrations": {
            "zendesk": tickets.configured(),
            "incident_io": incidents.configured(),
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
    incidents.reset()
    _verified.clear()
    _call_seq = 0
    return {"ok": True, "memory_error": store.clear()}


@app.get("/api/voice/{name}")
def voice(name: str) -> FileResponse:
    """One of GuardianDesk's spoken lines, in an ElevenLabs voice: "stuck", or "why_<action id>"."""
    path = _speech(name)
    if path is None:
        raise HTTPException(404, "No audio for that line")
    return FileResponse(path, media_type="audio/mpeg")


@app.api_route("/api/staged-call", methods=["GET", "HEAD"])
def staged_call() -> FileResponse:
    """The staged recording, so the caller page can still place a call when no microphone is available."""
    recording = ROOT / "fixtures" / "staged_call_uk88412.mp3"
    if not recording.exists():
        raise HTTPException(404, "No staged recording in this build")
    return FileResponse(recording, media_type="audio/mpeg")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "dashboard" / "index.html")


WATCHER = r'''
<script>
/* GuardianDesk watcher. Added by the app when the portal is opened with ?watch=<call id>.
   It notes what the coordinator does here (tabs opened, buttons pressed, fields set) and sends each
   step to that case. It never reads the PIN, and it captures actions, not video. */
(function () {
  var qs = new URLSearchParams(location.search), watch = qs.get('watch');
  if (!watch) return;
  var frame = document.createElement('div');
  frame.style.cssText = 'position:fixed;inset:0;border:6px solid #b3261e;pointer-events:none;z-index:99998';
  var bar = document.createElement('div');
  bar.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:99999;background:#b3261e;color:#fff;font:600 13px/1.35 -apple-system,"Segoe UI",sans-serif;padding:8px 16px;display:flex;gap:10px;align-items:center';
  bar.innerHTML = '<span id="gdDot" style="flex:none;width:11px;height:11px;border-radius:50%;background:#fff"></span>' +
    '<span>RECORDING · GuardianDesk is noting each step</span>' +
    '<span id="gdLast" style="margin-left:auto;font-weight:400"></span>' +
    '<button id="gdBack" type="button" style="flex:none;font:600 13px inherit;padding:6px 12px;border-radius:7px;border:0;background:#fff;color:#b3261e;cursor:pointer">Done · back to GuardianDesk</button>';
  var look = document.createElement('style');
  look.textContent = '.rider{cursor:pointer}.rider:hover{outline:2px solid #b3261e}.rider.gd-open{outline:3px solid #b3261e;background:#fff3b0}';
  document.head.appendChild(look);
  document.body.appendChild(frame); document.body.appendChild(bar);
  document.body.style.paddingBottom = '44px';
  setInterval(function () { var d = document.getElementById('gdDot'); d.style.opacity = d.style.opacity === '0.25' ? '1' : '0.25'; }, 500);
  var last = '';
  function note(text) {
    if (text === last) return;
    last = text;
    document.getElementById('gdLast').textContent = 'Noted: ' + text;
    fetch('/api/cases/' + encodeURIComponent(watch) + '/actions', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: 'portal', text: text }) }).catch(function () {});
  }
  function clean(s) { return String(s || '').replace(/\s+/g, ' ').replace(/\*/g, '').trim().slice(0, 70); }
  document.getElementById('gdBack').addEventListener('click', function () {   // back to the coordinator tab
    try { if (window.opener && !window.opener.closed) window.opener.focus(); } catch (err) {}
    window.close();
    setTimeout(function () { location.href = '/'; }, 300);   // this tab was not opened from GuardianDesk: go there instead
  });
  document.addEventListener('click', function (e) {
    var rider = e.target.closest ? e.target.closest('.rider') : null;
    if (rider) {   // clicking a rider picks it out, and is noted like any other step
      Array.prototype.forEach.call(document.querySelectorAll('.rider.gd-open'), function (r) { r.classList.remove('gd-open'); });
      rider.classList.add('gd-open');
      var head = rider.querySelector('h4');
      note('opened ' + clean(head && head.firstChild ? head.firstChild.textContent : 'a rider'));
      return;
    }
    var el = e.target.closest ? e.target.closest('button, [role="tab"], a') : null;
    if (!el || bar.contains(el)) return;
    var text = clean(el.innerText || el.value || el.title);
    if (!text) return;
    note((el.getAttribute('role') === 'tab' ? 'opened the "' : 'pressed "') + text + (el.getAttribute('role') === 'tab' ? '" tab' : '"'));
  }, true);
  document.addEventListener('change', function (e) {
    var el = e.target;
    if (!el.matches || !el.matches('input, select, textarea')) return;
    var name = clean(el.labels && el.labels[0] ? el.labels[0].innerText : (el.id || el.name || 'a field'));
    if (el.type === 'password' || /pin/i.test((el.id || '') + (el.name || ''))) { note('entered the coordinator PIN (value not recorded)'); return; }
    note('set "' + name + '" to "' + clean(el.tagName === 'SELECT' ? el.options[el.selectedIndex].text : el.value) + '"');
  }, true);
  note('opened policy ' + clean(qs.get('policy') || 'search') + ' in the portal');
})();
</script>
'''


GRAPH_WAITING = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="3">
<title>GuardianDesk memory</title></head>
<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0f1117;color:#e6e6ef;font:16px/1.5 -apple-system,'Segoe UI',Inter,sans-serif">
<div style="text-align:center;max-width:460px;padding:24px"><div style="font-size:13px;letter-spacing:1px;text-transform:uppercase;color:#9d86e8">GuardianDesk memory · Cognee</div>
<h1 style="font-size:24px;margin:10px 0">{headline}</h1><p style="color:#a5a8b6;margin:0">{detail}</p></div></body></html>"""
GRAPH_LABEL = (  # says where the drawing comes from, then fades so it never covers Cognee's own controls
    "<style>@keyframes gdfade{{to{{opacity:0;visibility:hidden}}}}</style>"
    '<div onclick="this.remove()" style="position:fixed;left:12px;bottom:12px;z-index:99999;background:#16181dcc;color:#fff;'
    "border-radius:8px;padding:7px 12px;font:13px/1.3 -apple-system,'Segoe UI',Inter,sans-serif;animation:gdfade .6s 6s forwards\">"
    "GuardianDesk memory · {count} learned · drawn by Cognee from this machine's store</div>"
)


@app.get("/graph")
def memory_graph() -> HTMLResponse:
    """Cognee's drawing of what GuardianDesk has learned. Empty after Reset; it fills in by itself once a procedure is stored."""
    rules = store.all_rules()
    stored = [r for r in rules if (r.get("memory") or {}).get("status") == "stored"]
    if not stored:
        writing = any((r.get("memory") or {}).get("status") == "pending" for r in rules)
        if writing:
            return HTMLResponse(GRAPH_WAITING.format(headline="Writing to memory…", detail="Cognee is storing what GuardianDesk just learned. This page updates by itself."))
        return HTMLResponse(GRAPH_WAITING.format(headline="Nothing learned yet", detail="This page fills in by itself when a coordinator teaches GuardianDesk something."))
    drawn = memory.graph_html()
    if not drawn["ok"] or not drawn["html"]:
        return HTMLResponse(GRAPH_WAITING.format(headline="The graph is not ready", detail=f"Cognee could not draw it yet ({drawn['error']}). Trying again."), status_code=503)
    label = GRAPH_LABEL.format(count=f"{len(stored)} procedure" + ("" if len(stored) == 1 else "s"))
    return HTMLResponse(re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + label, drawn["html"], count=1))


@app.get("/portal")
def watched_portal() -> HTMLResponse:
    """The legacy portal with GuardianDesk's watcher added, for the coordinator to work in while it takes notes.

    Open it as /portal?policy=UK-88412&nomodal=1&watch=<call id>. The hosted portal H uses is unchanged.
    """
    page = (ROOT / "pas" / "index.html").read_text()
    return HTMLResponse(page.replace("</body>", WATCHER + "</body>", 1))


@app.get("/call")
@app.get("/call.html")
def caller_page() -> FileResponse:
    """The caller's side of the demo: speak into the microphone, watch the call being handled."""
    page = ROOT / "dashboard" / "call.html"
    if not page.exists():
        raise HTTPException(404, "The caller page is not in this build")
    return FileResponse(page)
