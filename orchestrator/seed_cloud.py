"""Fill the Cognee Cloud graph with example procedures, for display.

    .venv/bin/python -m orchestrator.seed_cloud            # send the examples
    .venv/bin/python -m orchestrator.seed_cloud --dry-run  # print them, send nothing

These are fictional examples written by the team. Every one says so in its own
text, so the graph never presents them as something GuardianDesk learned from a
coordinator. They go to Cognee Cloud only: the app's recall reads the local
store and the audit file, so a seeded example can never be applied to a call.

Needs COGNEE_SERVICE_URL and COGNEE_API_KEY in .env. Cognee Cloud runs its own
LLM over each example to build the graph, so this uses the cloud account's quota.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASET = "guardiandesk_procedures"  # same dataset the app pushes to, so it is one graph
LABEL = "SEEDED EXAMPLE (fictional, written by the team for display; not learned from a coordinator)"

# (situation, conditions, action, why)
EXAMPLES = [
    (
        "Hospital admission, cover in place, estimate received and under the coordinator's authority limit",
        "case type is hospital_admission; coverage is covered; cost estimate is received and below 5,000 GBP",
        "Pre-fill the guarantee of payment form and run Validate. A coordinator checks it and signs with their own PIN.",
        "Wrenfield Mutual lets a coordinator issue a guarantee of payment below 5,000 GBP once a written estimate is on file.",
    ),
    (
        "Hospital admission, cover in place, estimate at or above the authority limit",
        "case type is hospital_admission; coverage is covered; cost estimate is received and 5,000 GBP or more",
        "Refer the case to the duty manager for approval before any guarantee of payment is prepared.",
        "Guarantees of 5,000 GBP or more need a second approver.",
    ),
    (
        "Cardiac admission on a policy with Rider 4B",
        "case type is hospital_admission; diagnosis is cardiac; Rider 4B cardiac exclusion applies",
        "Never automated. Hand off to a coordinator and refer to the on-call Medical Officer.",
        "An exclusion may apply, so a human decides every time.",
    ),
    (
        "Outpatient treatment under the excess",
        "case type is outpatient_visit; coverage is covered; cost is below the policy excess",
        "Draft a reply explaining the excess and how to claim receipts on return. A coordinator reviews it before it is sent.",
        "No guarantee of payment is issued for costs below the excess.",
    ),
    (
        "Hospital asks the patient for a cash deposit",
        "case type is hospital_admission; coverage is covered; hospital billing has requested a deposit",
        "Draft a request to hospital billing to accept a guarantee of payment instead of a deposit.",
        "Most network hospitals waive the deposit once the insurer confirms it is assessing the case.",
    ),
    (
        "Medical repatriation requested by the treating doctor",
        "case type is repatriation_request; coverage is covered; fit-to-fly certificate is missing",
        "Draft a request to the treating doctor for a fit-to-fly certificate and refer to the on-call Medical Officer.",
        "Repatriation is arranged only on medical advice.",
    ),
    (
        "Flight cancelled, policy holds Rider 6A travel disruption cover",
        "case type is travel_disruption; Rider 6A is purchased; airline has confirmed the cancellation",
        "Pre-fill the disruption claim with the nightly accommodation and transport limits from Rider 6A and run Validate.",
        "Rider 6A sets fixed nightly and transport limits, so the form can be prepared from the policy record.",
    ),
    (
        "Flight cancelled, Rider 6A not purchased",
        "case type is travel_disruption; Rider 6A is not purchased",
        "Hand off to a coordinator, who explains that disruption cover is not on the policy.",
        "Declining cover is a conversation for a person.",
    ),
    (
        "Policy number not found in the legacy portal",
        "portal search returns no policy, or more than one",
        "Never automated. Send the case to human review with the search that was tried.",
        "Cover cannot be established, so nothing may be drafted.",
    ),
]


def document(number: int, example: tuple[str, str, str, str]) -> str:
    situation, when, action, why = example
    return (
        f"{LABEL}.\n"
        f"GuardianDesk example procedure E-{number:02d} for Wrenfield Mutual, a fictional travel insurer.\n"
        f"Situation: {situation}.\n"
        f"Applies when: {when}.\n"
        f"Action: {action}\n"
        f"Reason: {why}\n"
        "A learned procedure only prepares drafts. Outreach and payment always need a human."
    )


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            v = v.strip().strip("'\"")
            if v:
                os.environ.setdefault(k.strip(), v)


async def seed(dataset: str) -> int:
    url, key = os.environ.get("COGNEE_SERVICE_URL"), os.environ.get("COGNEE_API_KEY")
    if not url or not key:
        print("Set COGNEE_SERVICE_URL and COGNEE_API_KEY in .env first.")
        return 2
    os.environ.setdefault("TELEMETRY_DISABLED", "true")
    os.environ.setdefault("LOG_LEVEL", "ERROR")
    import cognee

    await cognee.serve(url=url.rstrip("/"), api_key=key)  # from here every call goes to the cloud
    failed = 0
    try:
        for number, example in enumerate(EXAMPLES, 1):
            started = time.time()
            try:
                await cognee.remember(document(number, example), dataset_name=dataset)
                print(f"E-{number:02d} sent in {time.time() - started:.1f}s: {example[0]}")
            except Exception as exc:
                failed += 1
                print(f"E-{number:02d} FAILED: {type(exc).__name__}: {exc}"[:300])
    finally:
        # Do not leave a saved cloud login in ~/.cognee for other programs to pick up.
        await cognee.disconnect(clear_saved=True)
    print(f"{len(EXAMPLES) - failed} of {len(EXAMPLES)} examples sent to dataset '{dataset}'.")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Send labelled example procedures to Cognee Cloud.")
    parser.add_argument("--dataset", default=DATASET)
    parser.add_argument("--dry-run", action="store_true", help="print the examples and send nothing")
    args = parser.parse_args()
    if args.dry_run:
        for number, example in enumerate(EXAMPLES, 1):
            print(document(number, example), end="\n\n")
        return 0
    _load_dotenv()
    return asyncio.run(seed(args.dataset))


if __name__ == "__main__":
    sys.exit(main())
