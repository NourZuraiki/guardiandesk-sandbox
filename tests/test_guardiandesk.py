"""The rules GuardianDesk must not break: when it stops for a human, and what memory may apply.

A scripted stand-in plays H, so these need no API credits and never touch Cognee.

    python -m unittest discover -s tests -v
"""

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from orchestrator import memory

memory.start = lambda: None  # tests must never open the live Cognee store

from orchestrator import app, store, tickets  # noqa: E402
from orchestrator.h_agent import CallOutcome  # noqa: E402

A = {"case_type": "hospital_admission", "coverage": "covered", "estimate_state": "missing"}
EXCLUDED = {"case_type": "hospital_admission", "coverage": "excluded", "estimate_state": "received"}
FACTS = {"policy_id": "UK88412", "policyholder": "Eleanor Marsh", "case_type": "hospital_admission",
         "rider_code": "8B", "rider_excerpt": "Emergency medical...", "reason": "no procedure"}
ACTS = [{"kind": "open_evidence", "label": "Opened rider 8B evidence"},
        {"kind": "choice", "action": "request_written_estimate", "label": "Chose"},
        {"kind": "save", "label": "Clicked Save draft"}]


def outcome(handled_by, coverage="covered", estimate="missing", found=True, draft=""):
    return CallOutcome(policy_found=found, policy_id="UK88412", policyholder="Eleanor Marsh",
                       case_type="hospital_admission", coverage=coverage, estimate_state=estimate,
                       rider_code="8B", rider_excerpt="x", handled_by=handled_by, draft_request=draft)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for target, value in ((store, {"DATA": Path(self.tmp.name), "RULES": Path(self.tmp.name) / "rules.json"}),
                              (app, {"HANDOFF_TIMEOUT_S": 5, "_call_seq": 0})):
            for name, v in value.items():
                patcher = mock.patch.object(target, name, v)
                patcher.start()
                self.addCleanup(patcher.stop)
        app.CASES.clear()
        app._waiters.clear()
        tickets.reset()
        self.log = {}

    def run_call(self, script, coordinator_action=None):
        """Run one call with `script` standing in for H; click the review card if H stops."""
        with mock.patch.object(app, "run_call", lambda **kw: (script(kw), {"seconds": 1.0, "status": "idle"})):
            call_id = app.new_call(app.NewCall(policy="UK-88412"))["call_id"]
            case = app.CASES[call_id]
            deadline = time.time() + 10
            while case["status"] in ("running", "learning", "awaiting_coordinator") and time.time() < deadline:
                waiting = case["status"] == "awaiting_coordinator"
                if waiting and coordinator_action and not any(a["kind"] == "save" for a in case["actions"]):
                    for body in (app.Action(kind="open_evidence"),
                                 app.Action(kind="choice", action=coordinator_action),
                                 app.Action(kind="save")):
                        app.record_action(call_id, body)
                time.sleep(0.02)
        return case

    def first_call(self, kw):
        kw["create_ticket"]("c", "summary")
        kw["create_ticket"]("c", "summary")  # H may repeat a tool call
        self.log["recall"] = kw["recall_procedure"]("Hospital Admission", "covered", "missing")
        self.log["handoff"] = h = kw["hand_off"](dict(FACTS, coverage="covered", estimate_state="missing"))
        kw["hand_off"](dict(FACTS, coverage="covered", estimate_state="missing"))
        self.log["save"] = kw["save_procedure"]({"when": A, "action": h["chosen_action"], "description": "d"})
        return outcome("learned_procedure")  # H mislabels what it did

    def second_call(self, kw):
        kw["create_ticket"]("c", "summary")
        self.log["recall"] = kw["recall_procedure"]("hospital_admission", "covered", "missing")
        self.log["handoff"] = kw["hand_off"](dict(FACTS, coverage="covered", estimate_state="missing"))  # tries to stop anyway
        return outcome("coordinator_handoff", draft="Dear Billing Desk, please send an estimate.")

    def critical_call(self, kw):
        self.log["recall"] = kw["recall_procedure"]("hospital_admission", "excluded", "received")
        self.log["handoff"] = h = kw["hand_off"](dict(FACTS, rider_code="4B", coverage="excluded", estimate_state="received"))
        self.log["save"] = kw["save_procedure"]({"when": EXCLUDED, "action": h["chosen_action"], "description": "d"})
        return outcome("coordinator_handoff", coverage="excluded", estimate="received", draft="should be dropped")


class WhenTheAgentStops(Base):
    def test_first_call_stops_once_and_learns(self):
        c = self.run_call(self.first_call, "request_written_estimate")
        self.assertEqual((c["status"], c["handoffs"], c["rule_saved"], c["stop"]["reason"]),
                         ("done", 1, "R-001", "no_learned_procedure"))
        self.assertFalse(self.log["recall"]["found"])
        self.assertIn("save_procedure once", self.log["handoff"]["instruction"])
        # the outcome is read from the tool calls, not from H's label
        self.assertEqual((c["outcome"]["handled_by"], c["outcome"]["action"]), ("coordinator_handoff", "request_written_estimate"))
        self.assertEqual(c["outcome"]["customer_response"], store.REPLIES["request_written_estimate"])
        self.assertIn("UK-88412", c["outcome"]["draft_request"])
        self.assertEqual(c["ticket"]["id"], "SIM-0001")
        self.assertEqual(sum("stopped for the coordinator" in e["text"] for e in c["events"]), 1)

    def test_second_call_needs_no_human(self):
        self.run_call(self.first_call, "request_written_estimate")
        c = self.run_call(self.second_call)
        self.assertEqual((c["status"], c["handoffs"], c["rule_used"], c["stop"]), ("done", 0, "R-001", None))
        self.assertIn("error", self.log["handoff"])  # an unnecessary handoff is refused
        self.assertEqual((c["outcome"]["handled_by"], c["outcome"]["rule_id"]), ("learned_procedure", "R-001"))
        self.assertEqual(self.log["recall"]["learned_from_call"], "call-001")
        self.assertEqual(c["call_id"], "call-002")

    def test_claiming_a_procedure_without_memory_or_a_human_goes_to_review(self):
        c = self.run_call(lambda kw: outcome("learned_procedure", draft="x"))
        self.assertEqual((c["status"], c["stop"]["reason"]), ("human_review", "no_decision"))

    def test_critical_case_stops_every_time_and_is_never_learned(self):
        for _ in range(2):
            c = self.run_call(self.critical_call, "refer_for_review")
            self.assertEqual((c["status"], c["handoffs"], c["stop"]["reason"], c["outcome"]["action"]),
                             ("done", 1, "critical", "refer_for_review"))
            self.assertEqual((self.log["save"]["saved"], c["rule_saved"], store.all_rules()), (False, None, []))
            self.assertTrue(self.log["recall"]["critical"])
            self.assertIsNone(c["memory"])  # memory is not consulted for critical cases
            self.assertIn("Do NOT call save_procedure", self.log["handoff"]["instruction"])
            self.assertEqual(c["outcome"]["draft_request"], "")

    def test_failed_lookup_missing_answer_and_crash_go_to_review(self):
        c = self.run_call(lambda kw: outcome("human_review", found=False))
        self.assertEqual((c["status"], c["stop"]["reason"]), ("human_review", "lookup_failed"))
        with mock.patch.object(app, "run_call", lambda **kw: (None, {"status": "failed", "seconds": 2})):
            cid = app.new_call(app.NewCall(policy="UK-88412"))["call_id"]
            time.sleep(0.2)
        self.assertEqual(app.CASES[cid]["stop"]["reason"], "no_answer")

        def boom(**kw):
            raise RuntimeError("network down")

        with mock.patch.object(app, "run_call", boom), mock.patch("traceback.print_exc"):
            cid = app.new_call(app.NewCall(policy="UK-88412"))["call_id"]
            time.sleep(0.2)
        self.assertEqual((app.CASES[cid]["status"], app.CASES[cid]["stop"]["reason"]), ("human_review", "error"))

    def test_coordinator_timeout_goes_to_review(self):
        def waits(kw):
            kw["recall_procedure"]("hospital_admission", "covered", "received")
            self.log["handoff"] = kw["hand_off"](dict(FACTS, coverage="covered", estimate_state="received"))
            return outcome("human_review", estimate="received")

        with mock.patch.object(app, "HANDOFF_TIMEOUT_S", 0.1):
            c = self.run_call(waits)
        self.assertEqual(c["status"], "human_review")
        self.assertIn("error", self.log["handoff"])

    def test_state_has_the_fields_the_ui_reads(self):
        c = self.run_call(self.first_call, "request_written_estimate")
        state = app.state()
        self.assertEqual(sorted(state), ["actions", "cases", "integrations", "memory", "rules"])
        for field in ("status", "handoffs", "stop", "memory", "rule_saved", "rule_used", "facts", "actions", "outcome", "events"):
            self.assertIn(field, c)


class WhatMemoryMayApply(Base):
    CASE = dict(A, call_id="call-001", policy_id="UK-88412", rider_code="8B")

    def save(self, **kw):
        return store.save({"when": A, "action": "request_written_estimate"}, source_case=self.CASE, observed_actions=ACTS, **kw)

    def test_validation(self):
        bad = [
            ({"when": A, "action": "refer_for_review"}, ACTS),                              # not what she chose
            ({"when": dict(A, estimate_state="received"), "action": "request_written_estimate"}, ACTS),  # beyond the facts
            ({"when": A, "action": "request_written_estimate"}, ACTS[:2]),                  # she has not saved
            ({"when": A, "action": "pay_now"}, ACTS),                                       # not an allowed action
        ]
        for proposed, actions in bad:
            self.assertFalse(store.save(proposed, source_case=self.CASE, observed_actions=actions)["saved"], proposed)
        self.assertEqual(self.save()["rule_id"], "R-001")
        self.assertEqual((self.save()["rule_id"], len(store.all_rules())), ("R-001", 1))  # H may call save twice

    def test_without_a_key_the_json_file_is_the_memory(self):
        seen = {}
        self.save(on_memory=lambda rule_id, result: seen.update({rule_id: result}))
        self.assertEqual(seen["R-001"]["status"], "json_only")
        rule, info = store.recall(**A)
        self.assertEqual((rule["rule_id"], info["source"]), ("R-001", "json"))

    def test_cognee_failure_falls_back_and_says_so(self):
        self.save()
        failing = {"ok": False, "candidates": [], "seconds": 1.2, "error": "RateLimitError: no credits"}
        with mock.patch.object(memory, "status", lambda: {"enabled": True}), mock.patch.object(memory, "recall", lambda facts: failing):
            rule, info = store.recall(**A)
            self.assertEqual((rule["rule_id"], info["source"], info["note"]), ("R-001", "json_fallback", "RateLimitError: no credits"))
            self.assertIsNone(store.recall("hospital_admission", "covered", "received")[0])  # nothing on file: still a handoff

    def test_only_an_exact_registered_match_is_applied(self):
        self.save()
        key = store.all_rules()[0]["key"]
        near = {"rule_id": "R-009", "key": "zzzz", "when": dict(A, estimate_state="received"), "action": "refer_for_review", "text": "x", "distance": 0.2}
        stale = {"rule_id": "R-001", "key": "old-key", "when": A, "action": "refer_for_review", "text": "x", "distance": 0.1}
        good = {"rule_id": "R-001", "key": key, "when": A, "action": "request_written_estimate", "text": "stored", "distance": 0.35}
        answer = {"ok": True, "candidates": [near, stale, good], "seconds": 0.3, "error": None}
        with mock.patch.object(memory, "recall", lambda facts: answer):
            rule, info = store.recall(**A)
            self.assertEqual((rule["action"], info["source"], info["distance"]), ("request_written_estimate", "cognee", 0.35))
            store._write([])  # a Cognee entry with no audit record is never applied
            self.assertIsNone(store.recall(**A)[0])

    def test_cognee_missing_a_registered_rule_falls_back(self):
        self.save()
        with mock.patch.object(memory, "recall", lambda facts: {"ok": True, "candidates": [], "seconds": 0.3, "error": None}):
            rule, info = store.recall(**A)
            self.assertEqual((rule["rule_id"], info["source"]), ("R-001", "json_fallback"))


if __name__ == "__main__":
    unittest.main()
