"""Step 3: trigger, extract, check, route, and let humans decide."""
import hashlib
import json
import re
from pathlib import Path

from . import rules
from .extract import extract
from .security import PERMISSIONS, Audit, mask, require

REG_FIELDS = ["supplier_id", "company_name", "pan", "gstin", "account_number", "ifsc"]
SENSITIVE = ["pan", "gstin", "account_number"]


class WorkflowError(Exception):
    pass


class Workflow:
    def __init__(self, data_dir):
        self.data = Path(data_dir)
        self.audit = Audit(self.data / "audit.jsonl")

    # ---------- storage ----------
    def _dir(self, supplier_id):
        if not re.fullmatch(r"SUP\d{3}", supplier_id):
            raise WorkflowError("supplier id must look like SUP001")
        return self.data / "records" / supplier_id

    def _load(self, supplier_id):
        path = self._dir(supplier_id) / "record.json"
        if not path.exists():
            raise WorkflowError(f"no submission for {supplier_id}")
        return json.loads(path.read_text())

    def _save(self, record):
        folder = self._dir(record["registration"]["supplier_id"])
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = folder / "record.json"
        path.write_text(json.dumps(record, indent=2))
        path.chmod(0o600)
        (folder / "checklist.md").write_text(self._checklist_text(record))
        (folder / "request_to_supplier.txt").write_text(self._request_text(record))

    # ---------- trigger ----------
    def submit(self, user, package):
        """Process a folder holding registration.json and document text files."""
        package = Path(package)
        registration = json.loads((package / "registration.json").read_text())
        missing = [f for f in REG_FIELDS if not str(registration.get(f, "")).strip()]
        if missing:
            raise WorkflowError(f"registration form is missing: {', '.join(missing)}")
        sid = registration["supplier_id"]
        self._dir(sid)
        require(user, "submit", self.audit, sid)

        documents = []
        for path in sorted(package.glob("*.txt")):
            raw = path.read_bytes()
            documents.append({"file": path.name, "sha256": hashlib.sha256(raw).hexdigest(),
                              "data": extract(raw.decode("utf-8", errors="replace"))})
        checklist, issues = rules.evaluate(registration, documents)
        # A new upload always replaces the record, so any earlier approval is void.
        record = {"registration": registration, "documents": documents, "checklist": checklist,
                  "issues": issues, "status": rules.status_for(issues),
                  "recommended_by": None, "decision": None}
        self._save(record)
        self.audit.write(user.name, "SUBMITTED", sid, f"{len(documents)} files -> {record['status']}")
        if issues:
            self.audit.write("system", "ROUTED_TO_PROCUREMENT", sid, f"{len(issues)} issue(s)")
        return record["status"]

    # ---------- read ----------
    def view(self, user, supplier_id):
        require(user, "view", self.audit, supplier_id)
        record = self._load(supplier_id)
        if "view_sensitive" not in PERMISSIONS[user.role]:
            for block in [record["registration"]] + [d["data"] for d in record["documents"]]:
                for field in SENSITIVE:
                    block[field] = mask(block.get(field))
        if user.role == "supplier":  # internal review flags and notes stay internal
            record["issues"] = [i for i in record["issues"] if i["kind"] != "REVIEW"]
            record["decision"] = record["recommended_by"] = None
        self.audit.write(user.name, "VIEWED", supplier_id)
        return record

    def all_records(self, user):
        require(user, "view_all", self.audit)
        paths = sorted((self.data / "records").glob("SUP*/record.json"))
        return [json.loads(p.read_text()) for p in paths]

    def exception_queue(self, user):
        order = {"INCONSISTENT": 0, "REVIEW": 1, "EXPIRED": 2, "MISSING": 3}
        rows = [(r["registration"]["supplier_id"], i) for r in self.all_records(user) for i in r["issues"]]
        return sorted(rows, key=lambda row: (order[row[1]["kind"]], row[0]))

    def output(self, user, supplier_id, name):
        require(user, "view", self.audit, supplier_id)
        self._load(supplier_id)
        if user.role == "supplier" and name == "checklist.md":
            return self._checklist_text(self.view(user, supplier_id))
        return (self._dir(supplier_id) / name).read_text()

    # ---------- human decisions ----------
    def recommend(self, user, supplier_id):
        require(user, "recommend", self.audit, supplier_id)
        record = self._load(supplier_id)
        if record["status"] != "PENDING_REVIEW":
            raise WorkflowError(f"cannot recommend while status is {record['status']}")
        record["recommended_by"] = user.name
        self._save(record)
        self.audit.write(user.name, "RECOMMENDED", supplier_id)

    def decide(self, user, supplier_id, approve, reason, originals_verified=False):
        require(user, "decide", self.audit, supplier_id)
        record = self._load(supplier_id)
        if len(reason.strip()) < 10:
            raise WorkflowError("give a reason of at least 10 characters")
        if record["status"] in ("APPROVED", "REJECTED"):
            raise WorkflowError(f"already {record['status']}; a new submission is needed")
        if approve:
            _, issues = rules.evaluate(record["registration"], record["documents"])  # re-check today
            gate = {
                "status is PENDING_REVIEW": record["status"] == "PENDING_REVIEW",
                "no open checklist issues today": not issues,
                "procurement recommended it": bool(record["recommended_by"]),
                "approver is not the recommender": record["recommended_by"] != user.name,
                "originals verified by a person": originals_verified,
            }
            failed = [name for name, ok in gate.items() if not ok]
            if failed:
                self.audit.write(user.name, "APPROVAL_BLOCKED", supplier_id, "; ".join(failed))
                raise WorkflowError("approval blocked: " + "; ".join(failed))
        record["status"] = "APPROVED" if approve else "REJECTED"
        record["decision"] = {"by": user.name, "reason": reason.strip(), "originals_verified": originals_verified}
        self._save(record)
        self.audit.write(user.name, record["status"], supplier_id, reason.strip())

    # ---------- generated documents ----------
    @staticmethod
    def _checklist_text(record):
        reg = record["registration"]
        lines = [f"# Onboarding checklist: {reg['supplier_id']} {reg['company_name']}",
                 f"Status: **{record['status']}**", "", "| Document | Result |", "|---|---|"]
        lines += [f"| {rules.REQUIRED[k]} | {v} |" for k, v in record["checklist"].items()]
        lines += ["", "## Open issues"]
        lines += [f"- [{i['kind']}] {i['detail']}" for i in record["issues"]] or ["- None"]
        if record["decision"]:
            lines += ["", f"Decision by {record['decision']['by']}: {record['decision']['reason']}"]
        return "\n".join(lines) + "\n"

    @staticmethod
    def _request_text(record):
        reg = record["registration"]
        # Internal review flags stay with procurement and are not sent to the supplier.
        asks = [i for i in record["issues"] if i["kind"] != "REVIEW"]
        if not asks:
            return "No items to request from the supplier.\n"
        action = {"MISSING": "Please send", "EXPIRED": "Please send a current copy",
                  "INCONSISTENT": "Please correct or explain"}
        body = "\n".join(f"{n}. {action[i['kind']]}: {i['detail']}." for n, i in enumerate(asks, 1))
        return (f"To: {reg['company_name']} ({reg['supplier_id']})\n"
                f"Subject: Action needed to complete your supplier onboarding\n\n"
                f"Hello,\n\nWe need the following before we can continue your registration:\n\n{body}\n\n"
                f"Please upload the corrected documents.\n\nProcurement Team\n")
