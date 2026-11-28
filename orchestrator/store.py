"""Procedure memory. JSON file first; keep save/recall the same if Cognee replaces it."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
RULES = DATA / "rules.json"
_lock = threading.Lock()

# The actions the coordinator can take on the review card.
ACTIONS = {
    "request_written_estimate": "Draft a request to hospital billing for an itemised written estimate",
    "refer_for_review": "Refer the case to the on-call Medical Officer for further review",
}
FACT_KEYS = ("case_type", "coverage", "estimate_state")


def _read() -> list[dict]:
    if not RULES.exists():
        return []
    return json.loads(RULES.read_text() or "[]")


def all_rules() -> list[dict]:
    with _lock:
        return _read()


def clear() -> None:
    with _lock:
        DATA.mkdir(exist_ok=True)
        RULES.write_text("[]")


def recall(case_type: str, coverage: str, estimate_state: str) -> dict:
    """Return a rule only when every condition matches the new facts exactly."""
    facts = {"case_type": case_type, "coverage": coverage, "estimate_state": estimate_state}
    with _lock:
        for rule in _read():
            if all(rule["when"].get(k) == facts[k] for k in FACT_KEYS):
                return {"found": True, **rule}
    return {"found": False}


def save(proposed: dict, *, source_case: dict, observed_actions: list[dict]) -> dict:
    """Validate a rule H proposed against what the coordinator actually did, then store it.

    Rejects a rule whose action is not the one she chose, or whose conditions go
    beyond the verified facts of the case she worked on.
    """
    chosen = next((a["action"] for a in observed_actions if a.get("kind") == "choice"), None)
    saved = any(a.get("kind") == "save" for a in observed_actions)
    action = proposed.get("action")
    when = proposed.get("when") or {}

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
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        rules.append(rule)
        DATA.mkdir(exist_ok=True)
        RULES.write_text(json.dumps(rules, indent=2))
    return {"saved": True, "rule_id": rule["rule_id"]}
