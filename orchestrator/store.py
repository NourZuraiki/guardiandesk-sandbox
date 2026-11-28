"""Learned procedures: validate, save, recall.

Cognee (memory.py) is the memory recall reads from. data/rules.json is the audit
log of every validated procedure, and the fallback if Cognee cannot be reached.
A procedure is applied only when its stored conditions equal the new case's
verified facts exactly, whichever memory it came from.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

from . import memory

DATA = Path(__file__).resolve().parent.parent / "data"
RULES = DATA / "rules.json"
_lock = threading.Lock()

# The actions the coordinator can take on the review card.
ACTIONS = {
    "request_written_estimate": "Draft a request to hospital billing for an itemised written estimate",
    "refer_for_review": "Refer the case to the on-call Medical Officer for further review",
}
# What the operator tells the caller. Fixed wording per action, so the reply can never
# claim something was sent or promise a payment: a human approves both.
REPLIES = {
    "request_written_estimate": (
        "We've checked your policy and your emergency medical cover is in place for this admission. "
        "The next step is to get an itemised written estimate from the hospital before we can consider "
        "a guarantee of payment. A coordinator will review that request before it goes to the hospital."
    ),
    "refer_for_review": (
        "We've checked your policy. Before we can confirm the next step, your case needs to be reviewed "
        "by our on-call Medical Officer. A coordinator will be in touch with you shortly."
    ),
}
NEEDS_DRAFT = {"request_written_estimate"}
# What GuardianDesk says aloud (ElevenLabs) while it watches the coordinator work a case it does not know.
STUCK_PROMPT = "I haven't handled a case like this before. Show me what you would do. I'm taking notes."
WHY_PROMPTS = {
    "request_written_estimate": "Why are you requesting a written estimate from the hospital?",
    "refer_for_review": "Why are you referring this case to the Medical Officer?",
}
FACT_KEYS = ("case_type", "coverage", "estimate_state")


def critical_reason(facts: dict) -> Optional[str]:
    """Cases no learned procedure may handle. A human decides these every time."""
    if facts.get("coverage") == "excluded":
        return "an exclusion applies to this policy"
    if facts.get("coverage") != "covered" or facts.get("estimate_state") not in ("missing", "received"):
        return "the cover could not be established from the portal"
    return None


def _read() -> list[dict]:
    if not RULES.exists():
        return []
    return json.loads(RULES.read_text() or "[]")


def _write(rules: list[dict]) -> None:
    DATA.mkdir(exist_ok=True)
    RULES.write_text(json.dumps(rules, indent=2))


def all_rules() -> list[dict]:
    with _lock:
        return _read()


def clear() -> Optional[str]:
    """Forget everything, in both memories. Returns Cognee's error message, if any."""
    with _lock:
        _write([])
    # If this fails, stale Cognee entries are still harmless: recall only accepts a
    # candidate whose rule ID and key are in the (now empty) audit log.
    return memory.forget_all()


def recall(case_type: str, coverage: str, estimate_state: str) -> tuple[Optional[dict], dict]:
    """Return (procedure or None, how memory answered)."""
    facts = {"case_type": case_type, "coverage": coverage, "estimate_state": estimate_state}
    with _lock:
        registry = _read()
    exact = next((r for r in registry if r["when"] == facts), None)

    found = memory.recall(facts)
    info = {"seconds": found["seconds"], "candidates": len(found["candidates"])}
    if not found["ok"]:
        off = not memory.status()["enabled"]
        info.update(source="json" if off else "json_fallback", note=found["error"])
        return exact, info

    for candidate in found["candidates"]:  # closest first
        if candidate.get("when") != facts:
            continue  # near, but not this situation
        rule = next(
            (r for r in registry if r["rule_id"] == candidate.get("rule_id") and r.get("key") == candidate.get("key")),
            None,
        )
        if rule:
            info.update(source="cognee", distance=candidate["distance"], text=candidate["text"])
            return rule, info
    if exact:  # validated and on file, but Cognee did not return it
        info.update(source="json_fallback", note="Cognee did not return this procedure; used the local audit file")
        return exact, info
    info.update(source="cognee")
    return None, info


def _memory_done(notify: Optional[Callable[[str, dict], None]]) -> Callable[[str, dict], None]:
    def done(rule_id: str, result: dict) -> None:
        with _lock:
            rules = _read()
            for rule in rules:
                if rule["rule_id"] == rule_id:
                    rule["memory"] = result
            _write(rules)
        if notify:
            notify(rule_id, result)

    return done


def save(
    proposed: dict,
    *,
    source_case: dict,
    observed_actions: list[dict],
    on_memory: Optional[Callable[[str, dict], None]] = None,
) -> dict:
    """Validate a procedure H proposed against what the coordinator actually did, then store it.

    Rejects a procedure whose action is not the one she chose, whose conditions go
    beyond the verified facts of the case she worked on, or that covers a critical case.
    """
    chosen = next((a["action"] for a in observed_actions if a.get("kind") == "choice"), None)
    saved = any(a.get("kind") == "save" for a in observed_actions)
    action = proposed.get("action")
    when = proposed.get("when") or {}

    critical = critical_reason(source_case)
    if critical:
        return {"saved": False, "error": f"Not saved: {critical}, so a human decides this kind of case every time."}
    if action not in ACTIONS:
        return {"saved": False, "error": f"Unknown action. Use one of: {', '.join(ACTIONS)}"}
    if not saved or chosen is None:
        return {"saved": False, "error": "The coordinator has not saved a decision on this case."}
    if action != chosen:
        return {"saved": False, "error": f"The coordinator chose '{chosen}', not '{action}'."}
    for k in FACT_KEYS:
        if when.get(k) != source_case.get(k):
            return {
                "saved": False,
                "error": f"Condition {k}='{when.get(k)}' does not match the verified case fact '{source_case.get(k)}'.",
            }

    with _lock:
        rules = _read()
        for rule in rules:
            if rule["when"] == {k: when[k] for k in FACT_KEYS}:
                return {"saved": True, "rule_id": rule["rule_id"], "note": "already saved"}
        rule = {
            "rule_id": f"R-{len(rules) + 1:03d}",
            "key": uuid.uuid4().hex[:8],  # ties the Cognee document to this audit entry
            "when": {k: when[k] for k in FACT_KEYS},
            "action": action,
            "action_label": ACTIONS[action],
            "description": proposed.get("description", ""),
            "source_case": {
                "call_id": source_case.get("call_id"),
                "policy_id": source_case.get("policy_id"),
                "rider_code": source_case.get("rider_code"),
            },
            "source_actions": observed_actions,
            # Her own words, as transcribed, when GuardianDesk asked why. Never rewritten by the model.
            "reason": next((a["text"] for a in reversed(observed_actions) if a.get("kind") == "reason" and a.get("text")), ""),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "memory": {"status": "pending"},
        }
        rules.append(rule)
        _write(rules)
    memory.remember(rule, _memory_done(on_memory))
    return {"saved": True, "rule_id": rule["rule_id"]}
