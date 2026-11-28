# GuardianDesk deadline anticipation implementation plan

**Goal** — Page the on-call assistance coordinator before a fictional hospital deposit deadline when a missing estimate is still blocking review of a payment guarantee.

**Architecture** — Keep the two-call teaching and recall flow. Attach a staged hospital deadline to the second call, then let the FastAPI backend evaluate the deadline and send a deduplicated alert through incident.io. The dashboard advances a per-case demo clock and renders the backend's result through its existing state polling.

**Stack** — FastAPI, the existing dashboard and H Company session, HTTPX, and incident.io's generic HTTP alert source.

## Demo contract

- First Marsh call teaches the existing written-estimate procedure. The second Marsh call reuses it with zero coordinator handoffs and produces the unsent draft.
- Explicitly opt the second call into the staged deadline in the dashboard. Set its demo time to 16:29 and its deadline to 17:00 local hospital time on the same fictional day. Use timezone-aware timestamps in the backend. The deposit consequence is a supplied fixture fact.
- The backend checks the completed H outcome, the visible draft, the current estimate status, the pending review status, and the remaining time. A case qualifies when coverage is `covered`, `handled_by` is `learned_procedure`, the draft is present, the estimate is `missing`, review is `pending`, and `0 < deadline - now <= 30 minutes`.
- This is a staged clock. Moving it calls the same backend evaluator that a future scheduled check can invoke. The demo clock is independent of H session latency and the presenter's wall clock.
- The case data for this slice lives with the existing in-memory calls. Learned procedures continue to persist through the existing rule store.

## 1. Model the deadline and test the decision

- [ ] Add a small evaluator in `orchestrator/anticipation.py` that takes a case and an explicit current time. Return the eligibility decision and the reason available for the dashboard.
- [ ] In `orchestrator/app.py`, accept an opt-in deadline scenario when creating the Marsh case. Allocate a UUID for the alert key when the case is created, since display call IDs restart after a reset. Populate the pending-review state when the learned-procedure outcome contains a draft. Model the staged arrival of the estimate separately from H's original observation so the evidence stays intact.
- [ ] In `tests/test_anticipation.py`, assert that 16:29 stays quiet and 16:30 qualifies. Cover received estimate, absent draft, first-call handoff, excluded case, missing deadline, cleared pending state, and the deadline having passed. Run with `python -m unittest discover -s tests -v`.

## 2. Route and deliver one alert

- [ ] In the sponsor workspace, create a generic HTTP alert source named **GuardianDesk** and route it to a demo assistance on-call path. Verify who receives the notification before the rehearsal. Keep the source URL and token in the server environment as `INCIDENT_IO_ALERT_SOURCE_URL` and `INCIDENT_IO_ALERT_SOURCE_TOKEN`. Use a demo route and recipient for test alerts. [incident.io HTTP source setup](https://incident.io/blog/opsgenie-integrations-migration-guide)
- [ ] Add `orchestrator/incident_io.py` for the HTTP POST. Use bearer authentication and send a `firing` alert with title **Hospital deposit deadline at risk**, a stable key such as `guardiandesk:deposit-risk:<case-uuid>`, and a summary of the missing estimate, pending draft, deadline, and next action. Include the Zendesk ticket URL when available. Otherwise use the configured demo dashboard origin and a case link, or include the case ID if no reachable URL exists. Keep transcript, diagnosis, names and draft text in GuardianDesk.
- [ ] In `orchestrator/app.py`, invoke the evaluator on the demo clock endpoint and on call completion. Reserve the send under the existing lock before the HTTP request and release the lock before network I/O. Display **Alert accepted by incident.io** after a successful response. Treat a timeout or failed request as a visible delivery failure while preserving the case and draft. Allow a retry with the same deduplication key, rechecking eligibility before sending. With credentials absent, show **incident.io not configured**.
- [ ] Test the request and authorization with HTTPX's mock transport. Verify repeated evaluations result in one accepted send, concurrent evaluations reserve one sender, and a failed send can retry with the same key. Keep actual paging verification in the demo workspace. [How incident.io handles duplicate alert requests](https://incident.io/changelog/improved-alert-observability)

## 3. Make the risk visible in the dashboard

- [ ] In `dashboard/index.html`, add an explicit **Stage hospital deadline** option on the Marsh fixture and a labelled **Advance demo clock to 4:30 p.m.** button on the eligible case. Add a **Simulate estimate received** control for the quiet-path rehearsal. Both controls update backend state.
- [ ] Distinguish **H finished** from **Draft ready · approval pending**. Show the deposit deadline, the missing estimate and the alert delivery state together. Use the existing event feed for **Deadline risk detected** and **Alert accepted by incident.io**. Acknowledgement is shown in the incident.io console during the demo.
- [ ] If sending a dashboard link, accept a case query parameter and select the corresponding case on load. Verify the link from the on-call recipient's browser during rehearsal.
- [ ] Document setup and rehearsal in the root `README.md`. Start the existing app with `.venv/bin/uvicorn orchestrator.app:app --port 8000`. A fresh environment also needs FastAPI, Uvicorn and python-multipart for the dashboard server and audio upload route.

## 4. Rehearse in this order

1. Begin with a fresh demo. Run Marsh, open Rider 8B evidence, choose the written estimate action, and click **Save draft**. Confirm the learned procedure appears.
2. Run Marsh again with the staged deadline enabled. Confirm zero handoffs, the unsent draft, and no alert at 16:29.
3. Advance to 16:30. Confirm one alert appears in incident.io and its route pages the demo recipient. Acknowledge there and open the case or ticket link.
4. In a separate rehearsal, simulate the estimate arriving before 16:30 and confirm the clock advance stays quiet. Confirm the Whitlock flow and its coordinator handoff still work.
5. Verify a retry or repeated clock action creates no duplicate page. Rehearse account access and recipient routing before going on stage.

**Pitch** — The first call teaches GuardianDesk what to draft. On the next call it gets the draft ready on its own. When it sees that the estimate is still missing and the patient may be asked to pay in 30 minutes, it pages the person who can act.
