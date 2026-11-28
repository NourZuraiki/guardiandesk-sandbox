"""H agent sessions for GuardianDesk.

One H session per call. The agent looks the policy up in the legacy portal with a
real browser, and uses custom tools (run in this process) for the ticket, the
procedure store and the coordinator handoff.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable, Literal, Optional

from pydantic import BaseModel, Field

from hai_agents import Client, tool

PORTAL_URL = os.environ.get(
    "PORTAL_URL", "https://nourzuraiki.github.io/guardiandesk-sandbox/pas/"
)
AGENT = os.environ.get("H_AGENT", "h/web-surfer-flash")


def _load_key() -> None:
    """`holo login` stores the key in ~/.config/hai/.env; scripts need it in the env."""
    if os.environ.get("HAI_API_KEY"):
        return
    # The project .env wins; an empty value there falls through to the holo login key.
    for env_file in (Path(__file__).resolve().parent.parent / ".env", Path.home() / ".config" / "hai" / ".env"):
        if not env_file.exists():
            continue
        for line in env_file.read_text().splitlines():
            if line.startswith("HAI_API_KEY="):
                value = line.split("=", 1)[1].strip().strip("'\"")
                if value:
                    os.environ["HAI_API_KEY"] = value
                    return


class CallOutcome(BaseModel):
    policy_found: bool = Field(description="False if the portal search found no such policy")
    policy_id: str
    policyholder: str = ""
    case_type: str = Field(description="'hospital_admission' if Summary shows an open assistance case, else 'none'")
    coverage: Literal["covered", "excluded", "unclear"]
    estimate_state: Literal["missing", "received", "unclear"]
    rider_code: str = Field(default="", description="Code of the rider that decides this case, e.g. 8B or 4B")
    rider_excerpt: str = Field(default="", description="Exact text of that rider copied from the portal")
    ticket_id: str = ""
    handled_by: Literal["learned_procedure", "coordinator_handoff", "human_review"]
    rule_id: str = Field(default="", description="ID of the procedure used or saved")
    customer_response: str = Field(default="", description="Draft reply for the operator to read to the caller")
    draft_request: str = Field(default="", description="Unsent draft to hospital billing, if the procedure calls for one")


PROMPT = """You are the back-office agent for a travel insurer's assistance desk.
A caller has just phoned. Transcript of the call (call ID {call_id}):

\"\"\"{transcript}\"\"\"

Do these steps in order. Use only what you read on screen; never guess.

1. Call the tool create_ticket once with the call ID and a one-line summary.
2. In the browser (Wrenfield Mutual policy system, already open): if a maintenance
   popup is showing press OK. Type the policy number from the transcript into the
   search box and press Search. If no policy is found, stop and answer with
   policy_found=false and handled_by="human_review".
3. Read the Summary tab: policyholder, the "Open assistance case" box, and its
   "Cost estimate" line. "NOT RECEIVED" means estimate_state is "missing".
4. Click the tab "Exclusions & Riders" and read the riders. If Rider 4B is marked
   as an exclusion that applies to this policyholder, coverage is "excluded" and
   the deciding rider is 4B. Otherwise coverage is "covered" and the deciding
   rider is 8B. Copy the deciding rider's text exactly.
5. Call recall_procedure with case_type, coverage and estimate_state.
   - If it returns a procedure: follow its action. Write customer_response and,
     if the action asks for one, draft_request (addressed to the hospital billing
     desk, asking for an itemised written cost estimate, quoting the case
     reference). Do NOT call hand_off_to_coordinator. handled_by="learned_procedure".
   - If it returns no procedure: call hand_off_to_coordinator with the facts and
     the exact rider text. It returns the actions the coordinator took on this
     case. Then call save_procedure once, with conditions equal to this case's
     verified facts and the action the coordinator chose. handled_by="coordinator_handoff".
   customer_response is two or three sentences the operator can read to the
   caller: say what was checked and what the next step is. Nothing has been sent
   yet: a human coordinator must approve any request first, so never say "we have
   sent" or "we have asked". Never promise that a guarantee or payment will be
   made, and never tell the caller a claim is refused; a human decides that.
6. Answer, filling ticket_id and rule_id. Do not press Validate, Transmit or any payment button, and never enter a PIN.
"""


def run_call(
    *,
    call_id: str,
    transcript: str,
    create_ticket: Callable[[str, str], str],
    recall_procedure: Callable[[str, str, str], dict],
    hand_off: Callable[[dict], dict],
    save_procedure: Callable[[dict], dict],
    on_session: Optional[Callable[[str, Optional[str]], None]] = None,
    max_time_s: float = 420,
) -> tuple[Optional[CallOutcome], dict]:
    """Run one call through H. Returns (outcome, meta)."""
    _load_key()
    client = Client()

    @tool(name="create_ticket")
    def _create_ticket(call_id: str, summary: str) -> str:
        """Create the Zendesk ticket for this call. Returns the ticket ID. Call once."""
        return create_ticket(call_id, summary)

    @tool(name="recall_procedure")
    def _recall(case_type: str, coverage: str, estimate_state: str) -> dict:
        """Look up a saved procedure matching these verified case facts. Returns {"found": false} if none."""
        return recall_procedure(case_type, coverage, estimate_state)

    @tool(name="hand_off_to_coordinator")
    def _hand_off(
        policy_id: str,
        policyholder: str,
        case_type: str,
        coverage: str,
        estimate_state: str,
        rider_code: str,
        rider_excerpt: str,
        reason: str,
    ) -> dict:
        """Hand this case to the human coordinator with the portal evidence. Waits for her, then returns the actions she took."""
        return hand_off(
            {
                "policy_id": policy_id,
                "policyholder": policyholder,
                "case_type": case_type,
                "coverage": coverage,
                "estimate_state": estimate_state,
                "rider_code": rider_code,
                "rider_excerpt": rider_excerpt,
                "reason": reason,
            }
        )

    @tool(name="save_procedure")
    def _save(
        when_case_type: str,
        when_coverage: str,
        when_estimate_state: str,
        action: str,
        description: str,
    ) -> dict:
        """Save a reusable procedure learned from the coordinator's actions. `action` must be the action ID she chose. Returns the rule ID or an error."""
        return save_procedure(
            {
                "when": {
                    "case_type": when_case_type,
                    "coverage": when_coverage,
                    "estimate_state": when_estimate_state,
                },
                "action": action,
                "description": description,
            }
        )

    started = time.time()
    session = client.start_session(
        agent=AGENT,
        messages=PROMPT.format(call_id=call_id, transcript=transcript.strip()),
        answer_schema=CallOutcome,
        tools=[_create_ticket, _recall, _hand_off, _save],
        overrides={"agent.environments[kind=web].start_url": PORTAL_URL},
        max_time_s=max_time_s,
    )
    view_url = None
    try:
        view_url = session.get().agent_view_url
    except Exception:
        pass
    if on_session:
        on_session(session.id, view_url)

    result = session.wait_for_completion(timeout_seconds=max_time_s + 120)
    meta = {
        "session_id": session.id,
        "agent_view_url": view_url,
        "status": str(result.status),
        "seconds": round(time.time() - started, 1),
        "error": result.error,
    }
    outcome = result.answer if isinstance(result.answer, CallOutcome) else None
    # The wait can return on "idle" a moment before the answer is readable (seen
    # live on 28 Nov). Re-read the session's answer for a few seconds before giving up.
    for _ in range(6):
        if outcome is not None:
            break
        try:
            changes = client.sessions.get_session_changes(session.id, from_index=0, include_events=False)
            raw = changes.model_dump().get("answer") if changes is not None else None
            if raw:
                outcome = CallOutcome.model_validate(raw)
                meta["answer_recovered"] = True
                break
        except Exception as exc:
            meta["answer_error"] = f"{type(exc).__name__}: {exc}"[:200]
        time.sleep(2)
    return outcome, meta
