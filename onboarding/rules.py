"""Step 2: deterministic checklist. Plain Python, no AI."""
import re
from datetime import date, timedelta

REQUIRED = {
    "INCORPORATION": "Certificate of Incorporation",
    "PAN_CARD": "PAN card",
    "GST_CERTIFICATE": "GST registration certificate",
    "BANK_PROOF": "Cancelled cheque (bank proof)",
    "INSURANCE": "Insurance certificate",
}
NEEDS_EXPIRY = {"INSURANCE"}
MAX_AGE_DAYS = {"BANK_PROOF": 180}
MUST_HAVE = {
    "INCORPORATION": ["company_name", "registration_number"],
    "PAN_CARD": ["company_name", "pan"],
    "GST_CERTIFICATE": ["company_name", "gstin"],
    "BANK_PROOF": ["company_name", "account_number", "ifsc", "issue_date"],
    "INSURANCE": ["company_name", "expiry_date"],
}
MIN_CONFIDENCE = 0.75


def normalise_name(name):
    name = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    name = re.sub(r"\bpvt\b", "private", name)
    name = re.sub(r"\bltd\b", "limited", name)
    return " ".join(name.split())


def evaluate(registration, documents, today=None):
    """Return (checklist, issues). documents is a list of {file, data}."""
    today = today or date.today()
    issues, checklist = [], {}

    def add(kind, doc_type, detail):
        issues.append({"kind": kind, "document_type": doc_type, "detail": detail})

    by_type = {}
    for doc in documents:
        data, name = doc["data"], doc["file"]
        kind = data["document_type"]
        if data["suspicious_text"]:
            add("REVIEW", kind, f"{name}: contains text trying to instruct the AI")
        if kind == "OTHER":
            add("REVIEW", kind, f"{name}: type not recognised {data.get('note', '')}".strip())
            continue
        if data["confidence"] < MIN_CONFIDENCE:
            add("REVIEW", kind, f"{name}: low extraction confidence")
        by_type.setdefault(kind, []).append(doc)

    for kind, label in REQUIRED.items():
        docs = by_type.get(kind, [])
        if not docs:
            checklist[kind] = "MISSING"
            add("MISSING", kind, f"{label} was not submitted")
            continue
        before = len(issues)
        if len(docs) > 1:
            add("INCONSISTENT", kind, f"{len(docs)} files submitted as {label}; keep one")
        data = docs[-1]["data"]
        for field in MUST_HAVE[kind]:
            if not data[field]:
                add("MISSING", kind, f"{label}: {field.replace('_', ' ')} not readable")
        if data["expiry_date"] and date.fromisoformat(data["expiry_date"]) < today:
            add("EXPIRED", kind, f"{label} expired on {data['expiry_date']}")
        if kind in MAX_AGE_DAYS and data["issue_date"]:
            if date.fromisoformat(data["issue_date"]) < today - timedelta(MAX_AGE_DAYS[kind]):
                add("EXPIRED", kind, f"{label} is older than {MAX_AGE_DAYS[kind]} days")
        if data["company_name"] and normalise_name(data["company_name"]) != normalise_name(registration["company_name"]):
            add("INCONSISTENT", kind, f"{label}: company name '{data['company_name']}' differs from the form")
        for field in ("pan", "gstin", "account_number", "ifsc"):
            if data[field] and data[field].upper() != registration[field].upper():
                add("INCONSISTENT", kind, f"{label}: {field.upper()} differs from the form")
        checklist[kind] = issues[before]["kind"] if len(issues) > before else "OK"

    if registration["gstin"][2:12].upper() != registration["pan"].upper():
        add("INCONSISTENT", "FORM", "GSTIN does not contain the PAN given on the form")
    return checklist, issues


def status_for(issues):
    """There is deliberately no path from here to APPROVED."""
    kinds = {i["kind"] for i in issues}
    if kinds & {"MISSING", "EXPIRED"}:
        return "ACTION_REQUIRED"
    return "EXCEPTION_REVIEW" if kinds else "PENDING_REVIEW"
