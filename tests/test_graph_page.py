"""The memory graph page: empty after Reset, Cognee's drawing once a procedure is stored. No credits needed."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orchestrator import memory

memory.start = lambda: None  # tests must never open the live Cognee store

from orchestrator import app, store  # noqa: E402

RULE = {"rule_id": "R-001", "key": "k", "when": {}, "action": "request_written_estimate", "memory": {"status": "stored"}}


class GraphPage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, value in (("DATA", Path(self.tmp.name)), ("RULES", Path(self.tmp.name) / "rules.json")):
            patcher = mock.patch.object(store, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def page(self):
        response = app.memory_graph()
        return response.status_code, response.body.decode()

    def test_empty_memory_waits_and_refreshes_itself(self):
        status, html = self.page()
        self.assertEqual(status, 200)
        self.assertIn("Nothing learned yet", html)
        self.assertIn('http-equiv="refresh"', html)

    def test_a_procedure_still_being_written_says_so(self):
        store._write([dict(RULE, memory={"status": "pending"})])
        self.assertIn("Writing to memory", self.page()[1])

    def test_a_stored_procedure_shows_cognees_drawing(self):
        store._write([RULE])
        drawing = {"ok": True, "html": "<html><body class='g'><svg id='cognee'></svg></body></html>", "error": None}
        with mock.patch.object(memory, "graph_html", lambda: drawing):
            status, html = self.page()
        self.assertEqual(status, 200)
        self.assertIn("<svg id='cognee'>", html)
        self.assertIn("1 procedure learned", html)
        self.assertNotIn('http-equiv="refresh"', html)  # a drawn graph stays put

    def test_a_drawing_failure_is_reported_and_retried(self):
        store._write([RULE])
        with mock.patch.object(memory, "graph_html", lambda: {"ok": False, "html": "", "error": "TimeoutError"}):
            status, html = self.page()
        self.assertEqual(status, 503)
        self.assertIn("TimeoutError", html)
        self.assertIn('http-equiv="refresh"', html)


if __name__ == "__main__":
    unittest.main()
