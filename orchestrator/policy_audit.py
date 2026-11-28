"""Read Rider 4B from the GuardianDesk demo with H Company's Agents API."""

import argparse
import re

from hai_agents import AnswerValidationError, Client, SessionTimeoutError
from hai_agents.core.api_error import ApiError
from pydantic import BaseModel, Field

PAS_URL = "https://nourzuraiki.github.io/guardiandesk-sandbox/pas/"
DEFAULT_POLICY_ID = "UK-99204"


class PolicyAudit(BaseModel):
    policy_id: str | None = Field(
        description="Policy ID displayed on the open record, or null if it could not be opened",
    )
    rider_4b_text: str | None = Field(
        description="Verbatim Rider 4B body text, or null if the rider is absent",
        min_length=1,
    )


def audit_policy(client: Client, policy_id: str = DEFAULT_POLICY_ID) -> PolicyAudit:
    """Return the displayed evidence from a fictional policy record."""
    policy_id = policy_id.strip().upper()
    if not re.fullmatch(r"UK-[0-9]{5}", policy_id):
        raise ValueError("Expected a demo policy ID such as UK-99204.")

    result = client.run_session(
        agent="h/web-surfer-flash",
        overrides={"agent.environments[kind=web].start_url": PAS_URL},
        messages=(
            "On the GuardianDesk demo policy system, press OK on the maintenance notice "
            f"if it appears. Search for policy {policy_id}, open the matching record, "
            "and select Exclusions & Riders. Return the policy ID shown on the record "
            "and copy the Rider 4B body text verbatim, including any MSP status. Use null "
            "for the rider text only if Rider 4B is absent from an opened record. "
            "If you cannot open the record, return null for both fields. "
            "Stop at Exclusions & Riders. Read the page only and leave issuance forms untouched."
        ),
        answer_schema=PolicyAudit,
        max_steps=16,
        max_time_s=180,
    )
    if result.status != "completed" or not isinstance(result.answer, PolicyAudit):
        reason = result.error_code or result.status
        raise RuntimeError(f"Session {result.id} did not return an audit ({reason}).")
    if result.answer.policy_id is None:
        raise RuntimeError(f"Session {result.id} could not open policy {policy_id}.")
    if result.answer.policy_id != policy_id:
        raise RuntimeError(f"Session {result.id} returned policy {result.answer.policy_id}, expected {policy_id}.")
    return result.answer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy_id", nargs="?", default=DEFAULT_POLICY_ID, help="demo policy ID (default UK-99204)")
    args = parser.parse_args()

    try:
        with Client() as client:
            audit = audit_policy(client, args.policy_id)
    except ApiError as exc:
        parser.exit(1, f"H API error ({exc.status_code or 'client setup'}). Check your key and H Platform access.\n")
    except AnswerValidationError:
        parser.exit(1, "H returned an answer that does not match the policy audit schema.\n")
    except SessionTimeoutError:
        parser.exit(1, "The H agent session timed out.\n")
    except (RuntimeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")

    print(audit.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
