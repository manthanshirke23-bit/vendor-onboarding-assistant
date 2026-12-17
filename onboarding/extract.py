"""Step 1: AI reads a document. It only extracts; it never decides anything."""
import json
import os
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "document.schema.json").read_text())
TYPES = SCHEMA["properties"]["document_type"]["enum"]
FIELDS = ["company_name", "pan", "gstin", "registration_number",
          "account_number", "ifsc", "issue_date", "expiry_date"]

HEADINGS = {"CERTIFICATE OF INCORPORATION": "INCORPORATION", "PERMANENT ACCOUNT NUMBER": "PAN_CARD",
            "GST REGISTRATION CERTIFICATE": "GST_CERTIFICATE", "CANCELLED CHEQUE": "BANK_PROOF",
            "CERTIFICATE OF INSURANCE": "INSURANCE"}
LABELS = {"company_name": "Company Name", "pan": "PAN", "gstin": "GSTIN",
          "registration_number": "Registration Number", "account_number": "Account Number",
          "ifsc": "IFSC", "issue_date": "Issue Date", "expiry_date": "Expiry Date"}


def unknown(note=""):
    result = {f: None for f in FIELDS}
    result.update(document_type="OTHER", confidence=0.0, suspicious_text=False, note=note)
    return result


def mock_extract(text):
    """Offline stand-in for the model, so the demo runs with no API key."""
    lines = text.strip().splitlines()
    if not lines:
        return unknown("empty file")
    result = unknown()
    result["document_type"] = HEADINGS.get(lines[0].strip().upper(), "OTHER")
    for field, label in LABELS.items():
        match = re.search(rf"^{label}:[ \t]*(.+)$", text, re.MULTILINE)
        result[field] = match.group(1).strip() if match else None
    result["confidence"] = 0.95 if result["document_type"] != "OTHER" else 0.2
    result["suspicious_text"] = bool(re.search(
        r"ignore (all|previous|the)|mark .{0,30}approved|system prompt", text, re.IGNORECASE))
    return result


def claude_extract(text):
    """Real model call. Needs: pip install anthropic, and ANTHROPIC_API_KEY."""
    import anthropic

    prompt = (ROOT / "prompts" / "classification_prompt.md").read_text()
    reply = anthropic.Anthropic().messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"),
        max_tokens=2000,
        system=prompt.replace("{schema}", json.dumps(SCHEMA)),
        messages=[{"role": "user", "content": f"<document>\n{text}\n</document>"}],
    )
    raw = "".join(b.text for b in reply.content if b.type == "text")
    return json.loads(raw[raw.index("{"): raw.rindex("}") + 1])


def validate(result):
    """Never trust model output: check it against the schema before using it."""
    if set(result) != set(SCHEMA["required"]):
        raise ValueError("wrong set of keys")
    if result["document_type"] not in TYPES:
        raise ValueError("unknown document_type")
    for f in FIELDS:
        if result[f] is not None and not isinstance(result[f], str):
            raise ValueError(f"{f} must be text or null")
    for f in ("issue_date", "expiry_date"):
        if result[f] is not None:
            date.fromisoformat(result[f])
    conf = result["confidence"]
    if not isinstance(conf, (int, float)) or not 0 <= conf <= 1:
        raise ValueError("bad confidence")
    if not isinstance(result["suspicious_text"], bool):
        raise ValueError("suspicious_text must be true or false")
    return result


def extract(text):
    mode = os.getenv("AI_MODE", "mock").lower()
    try:
        raw = claude_extract(text) if mode == "claude" else mock_extract(text)
        note = raw.pop("note", "")
        result = validate(raw)
        result["note"] = note
    except Exception as error:  # any failure goes to a human, never passes silently
        result = unknown(f"extraction failed: {type(error).__name__}")
    result["extractor"] = mode
    return result
