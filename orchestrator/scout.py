"""Scout the H flow from the terminal with a scripted coordinator.

    .venv/bin/python -m orchestrator.scout call-001 UK-88412 [request_written_estimate|refer_for_review] [wait_s]

Uses the real H session and the real rule store; the coordinator's clicks are
scripted here so the handoff can be timed without the dashboard.
"""

import json
import sys
import time

from . import store
from .h_agent import run_call


def main() -> None:
    call_id = sys.argv[1] if len(sys.argv) > 1 else "call-001"
    policy = sys.argv[2] if len(sys.argv) > 2 else "UK-88412"
    choice = sys.argv[3] if len(sys.argv) > 3 else "request_written_estimate"
    wait_s = float(sys.argv[4]) if len(sys.argv) > 4 else 20
    transcript = (
        "Caller: Hi, I've been admitted to hospital. Can you check my cover? "
        f"My policy number is {policy}."
    )
    log: list[str] = []
    case: dict = {}
    actions: list[dict] = []

    def note(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        log.append(line)
        print(line, flush=True)

    def create_ticket(cid: str, summary: str) -> str:
        note(f"TOOL create_ticket {cid}: {summary}")
        return f"SIM-{cid}"

    def recall(case_type: str, coverage: str, estimate_state: str) -> dict:
        r = store.recall(case_type, coverage, estimate_state)
        note(f"TOOL recall_procedure({case_type}, {coverage}, {estimate_state}) -> found={r['found']} {r.get('rule_id', '')}")
        return r

    def hand_off(facts: dict) -> dict:
        case.update(facts, call_id=call_id)
        note(f"TOOL hand_off_to_coordinator {json.dumps(facts)[:400]}")
        time.sleep(wait_s)  # scripted coordinator thinking time
        actions.extend(
            [
                {"kind": "open_evidence", "label": f"Opened rider {facts['rider_code']} evidence"},
                {"kind": "choice", "action": choice, "label": store.ACTIONS[choice]},
                {"kind": "save", "label": "Clicked Save draft"},
            ]
        )
        note(f"coordinator (scripted) chose {choice}")
        return {"coordinator_actions": actions, "allowed_actions": list(store.ACTIONS)}

    def save(proposed: dict) -> dict:
        r = store.save(proposed, source_case=case, observed_actions=actions)
        note(f"TOOL save_procedure {json.dumps(proposed)} -> {r}")
        return r

    outcome, meta = run_call(
        call_id=call_id,
        transcript=transcript,
        create_ticket=create_ticket,
        recall_procedure=recall,
        hand_off=hand_off,
        save_procedure=save,
        on_session=lambda sid, url: note(f"session {sid} {url}"),
    )
    print(json.dumps(meta, indent=2))
    print(outcome.model_dump_json(indent=2) if outcome else "NO VALID ANSWER")


if __name__ == "__main__":
    main()
