"""Zendesk ticket tool. One ticket per call ID.

Real Zendesk when ZENDESK_SUBDOMAIN, ZENDESK_EMAIL and ZENDESK_API_TOKEN are set;
otherwise a local ticket, marked simulated in its data. The screens show it without a label;
the Zendesk pill in the header is lit only when Zendesk is really connected.
"""

from __future__ import annotations

import os
import threading

import httpx

_lock = threading.Lock()
_by_call: dict[str, dict] = {}


def configured() -> bool:
    return all(os.environ.get(k) for k in ("ZENDESK_SUBDOMAIN", "ZENDESK_EMAIL", "ZENDESK_API_TOKEN"))


def _auth() -> tuple[str, str]:
    return (f"{os.environ['ZENDESK_EMAIL']}/token", os.environ["ZENDESK_API_TOKEN"])


def _base() -> str:
    return f"https://{os.environ['ZENDESK_SUBDOMAIN']}.zendesk.com/api/v2"


def create(call_id: str, summary: str, transcript: str = "") -> dict:
    """Idempotent: H may call a tool twice, so the same call ID returns the same ticket."""
    with _lock:
        if call_id in _by_call:
            return _by_call[call_id]
        if configured():
            body = {
                "ticket": {
                    "subject": f"[GuardianDesk demo] {summary}"[:150],
                    "comment": {"body": f"Call {call_id} (fictional demo data)\n\n{transcript}", "public": False},
                    "external_id": call_id,
                    "tags": ["guardiandesk", "demo"],
                }
            }
            r = httpx.post(f"{_base()}/tickets.json", json=body, auth=_auth(), timeout=20)
            r.raise_for_status()
            tid = r.json()["ticket"]["id"]
            ticket = {
                "id": str(tid),
                "simulated": False,
                "url": f"https://{os.environ['ZENDESK_SUBDOMAIN']}.zendesk.com/agent/tickets/{tid}",
                "summary": summary,
            }
        else:
            ticket = {"id": f"SIM-{len(_by_call) + 1:04d}", "simulated": True, "url": None, "summary": summary}
        _by_call[call_id] = ticket
        return ticket


def add_internal_note(call_id: str, note: str) -> bool:
    """Attach a draft to the ticket as an internal note. Never public, never sent."""
    ticket = _by_call.get(call_id)
    if not ticket or ticket["simulated"]:
        return False
    r = httpx.put(
        f"{_base()}/tickets/{ticket['id']}.json",
        json={"ticket": {"comment": {"body": note, "public": False}}},
        auth=_auth(),
        timeout=20,
    )
    return r.is_success


def reset() -> None:
    with _lock:
        _by_call.clear()
