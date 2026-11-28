"""incident.io hook. One incident per critical call.

A critical case (an exclusion applies, or cover cannot be established) is never
automated, so the app raises an incident for it. Real incident.io when
INCIDENT_IO_API_KEY is set; otherwise a local incident, marked simulated in its
data. The screens show it without a label; the incident.io pill in the header
is lit only when incident.io is really connected. Raising an incident is
best-effort: a failure is recorded on the incident and never stops the call.

INCIDENT_IO_MODE defaults to "test", incident.io's own mode for incidents that
are not real. Set it to "standard" to raise real ones.
"""

from __future__ import annotations

import os
import threading
import time
import uuid

import httpx

API = "https://api.incident.io/v2/incidents"
_RUN = uuid.uuid4().hex[:8]  # call IDs restart at call-001, so the idempotency key carries this run too
_lock = threading.Lock()
_by_call: dict[str, dict] = {}


def configured() -> bool:
    return bool(os.environ.get("INCIDENT_IO_API_KEY"))


def create(call_id: str, policy_id: str, reason: str, ticket_id: str = "") -> dict:
    """Idempotent: the same call ID returns the same incident."""
    with _lock:
        if call_id in _by_call:
            return _by_call[call_id]
        title = f"[GuardianDesk demo] Critical case on policy {policy_id or 'unknown'}: {reason}"[:200]
        incident = {
            "reference": f"SIM-INC-{len(_by_call) + 1:03d}",
            "title": title,
            "simulated": True,
            "url": None,
            "error": None,
            "at": time.strftime("%H:%M:%S"),
        }
        if configured():
            body = {
                "idempotency_key": f"guardiandesk-{_RUN}-{call_id}",
                "visibility": "private",
                "mode": os.environ.get("INCIDENT_IO_MODE", "test"),
                "name": title,
                "summary": (
                    f"Call {call_id} (fictional demo data). GuardianDesk stopped for a human because {reason}. "
                    f"Nothing was drafted or sent. Ticket: {ticket_id or 'none'}."
                ),
            }
            try:
                r = httpx.post(
                    API, json=body, headers={"Authorization": f"Bearer {os.environ['INCIDENT_IO_API_KEY']}"}, timeout=10
                )
                r.raise_for_status()
                made = r.json()["incident"]
                incident.update(
                    reference=made.get("reference") or made["id"], simulated=False, url=made.get("permalink")
                )
            except Exception as exc:  # keep the local incident so the coordinator still sees the alert
                detail = getattr(getattr(exc, "response", None), "text", "") or str(exc)
                incident["error"] = f"incident.io was not reached ({type(exc).__name__}: {detail})"[:240]
        _by_call[call_id] = incident
        return incident


def reset() -> None:
    with _lock:
        _by_call.clear()
