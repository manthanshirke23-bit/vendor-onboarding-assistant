import tempfile
import unittest
from pathlib import Path

import generate_data
from onboarding.extract import extract, validate
from onboarding.security import DEMO_PASSWORD, AccessDenied, login
from onboarding.workflow import Workflow, WorkflowError

REASON = "Verified the original documents"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.inbox = Path(tmp.name) / "inbox"
        generate_data.generate(self.inbox)
        self.wf = Workflow(Path(tmp.name) / "data")
        self.priya, self.arjun, self.nimbus = (login(n, DEMO_PASSWORD) for n in ("priya", "arjun", "nimbus"))

    def submit(self, sid):
        return self.wf.submit(self.priya, self.inbox / sid)

    def test_statuses(self):
        expected = {"SUP001": "PENDING_REVIEW", "SUP002": "ACTION_REQUIRED", "SUP003": "ACTION_REQUIRED",
                    "SUP004": "EXCEPTION_REVIEW", "SUP005": "ACTION_REQUIRED", "SUP006": "EXCEPTION_REVIEW"}
        for sid, status in expected.items():
            self.assertEqual(self.submit(sid), status, sid)

    def test_supplier_cannot_see_others_and_values_are_masked(self):
        self.submit("SUP001")
        self.submit("SUP002")
        with self.assertRaises(AccessDenied):
            self.wf.view(self.nimbus, "SUP002")
        self.assertTrue(self.wf.view(self.priya, "SUP001")["registration"]["pan"].startswith("*"))

    def test_approval_gate(self):
        self.submit("SUP001")
        with self.assertRaises(WorkflowError):
            self.wf.decide(self.arjun, "SUP001", True, REASON, True)
        self.wf.recommend(self.priya, "SUP001")
        with self.assertRaises(AccessDenied):
            self.wf.decide(self.priya, "SUP001", True, REASON, True)
        with self.assertRaises(WorkflowError):
            self.wf.decide(self.arjun, "SUP001", True, REASON, False)
        self.wf.decide(self.arjun, "SUP001", True, REASON, True)
        self.assertEqual(self.wf.view(self.arjun, "SUP001")["status"], "APPROVED")
        self.assertEqual(self.submit("SUP001"), "PENDING_REVIEW")  # re-upload voids approval

    def test_bad_ai_output_is_rejected(self):
        with self.assertRaises(ValueError):
            validate({"document_type": "PAN_CARD", "status": "APPROVED"})
        self.assertEqual(extract("")["document_type"], "OTHER")

    def test_audit_tampering_detected(self):
        self.submit("SUP001")
        path = self.wf.audit.path
        path.write_text(path.read_text().replace("priya", "mallory", 1))
        self.assertFalse(self.wf.audit.verify())


if __name__ == "__main__":
    unittest.main()
