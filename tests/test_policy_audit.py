import unittest
from unittest.mock import create_autospec

from hai_agents import Client, SessionRunResult

from orchestrator.policy_audit import PolicyAudit, audit_policy


class PolicyAuditTest(unittest.TestCase):
    def setUp(self):
        self.client = create_autospec(Client, instance=True)

    def test_audit_returns_typed_evidence(self):
        evidence = PolicyAudit(policy_id="UK-99204", rider_4b_text="Fictional rider wording")
        self.client.run_session.return_value = SessionRunResult(
            id="demo-session", status="completed", events=[], next_from_index=0,
            answer=evidence,
        )

        self.assertEqual(audit_policy(self.client, "UK-99204"), evidence)
        self.assertIs(self.client.run_session.call_args.kwargs["answer_schema"], PolicyAudit)

    def test_audit_rejects_evidence_for_a_different_policy(self):
        self.client.run_session.return_value = SessionRunResult(
            id="demo-session", status="completed", events=[], next_from_index=0,
            answer=PolicyAudit(policy_id="UK-88412", rider_4b_text=None),
        )

        with self.assertRaisesRegex(RuntimeError, "returned policy UK-88412"):
            audit_policy(self.client, "UK-99204")

    def test_audit_rejects_a_policy_that_could_not_be_opened(self):
        self.client.run_session.return_value = SessionRunResult(
            id="demo-session", status="completed", events=[], next_from_index=0,
            answer=PolicyAudit(policy_id=None, rider_4b_text=None),
        )

        with self.assertRaisesRegex(RuntimeError, "could not open policy UK-99999"):
            audit_policy(self.client, "UK-99999")

    def test_audit_rejects_failed_session_even_with_an_answer(self):
        self.client.run_session.return_value = SessionRunResult(
            id="demo-session", status="failed", events=[], next_from_index=0,
            error_code="insufficient_credit",
            answer=PolicyAudit(policy_id="UK-99204", rider_4b_text=None),
        )

        with self.assertRaisesRegex(RuntimeError, "insufficient_credit"):
            audit_policy(self.client, "UK-99204")
