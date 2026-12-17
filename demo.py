"""Guided live demo. Press Enter between steps (--auto to skip pauses)."""
import shutil
import sys
from pathlib import Path

import generate_data
from onboarding.security import DEMO_PASSWORD, AccessDenied, login
from onboarding.workflow import Workflow, WorkflowError

ROOT = Path(__file__).resolve().parent
AUTO = "--auto" in sys.argv


def step(title):
    if not AUTO:
        input("\n[Enter to continue]")
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def attempt(label, action):
    try:
        action()
        print(f"  OK       {label}")
    except (AccessDenied, WorkflowError) as error:
        print(f"  BLOCKED  {label}\n           -> {error}")


def main():
    shutil.rmtree(ROOT / "demo_data", ignore_errors=True)
    generate_data.generate()
    wf = Workflow(ROOT / "demo_data")
    priya, arjun, nimbus = (login(n, DEMO_PASSWORD) for n in ("priya", "arjun", "nimbus"))

    step("1. Uploads trigger extraction, checklist rules and routing")
    for folder in sorted((ROOT / "inbox").iterdir()):
        print(f"  {folder.name}: {wf.submit(priya, folder)}")

    step("2. Procurement exception queue")
    for sid, issue in wf.exception_queue(priya):
        print(f"  {sid}  {issue['kind']:<13}{issue['detail']}")

    step("3. Checklist and request for a supplier with missing items")
    print(wf.output(priya, "SUP005", "checklist.md"))
    print(wf.output(priya, "SUP005", "request_to_supplier.txt"))

    step("4. Access control")
    attempt("supplier views own record", lambda: wf.view(nimbus, "SUP001"))
    attempt("supplier views another company", lambda: wf.view(nimbus, "SUP002"))
    for user in (priya, arjun):
        reg = wf.view(user, "SUP001")["registration"]
        print(f"  {user.role:<12} sees PAN {reg['pan']}, account {reg['account_number']}")

    step("5. AI output alone never approves")
    print(f"  SUP001 passed every check but is only: {wf.view(arjun, 'SUP001')['status']}")
    reason = "Checked originals and called the bank"
    attempt("approver approves before procurement review",
            lambda: wf.decide(arjun, "SUP001", True, reason, True))
    attempt("procurement tries to approve", lambda: wf.decide(priya, "SUP001", True, reason, True))
    attempt("procurement recommends", lambda: wf.recommend(priya, "SUP001"))
    attempt("approval without verifying originals", lambda: wf.decide(arjun, "SUP001", True, reason))
    attempt("approval after human verification", lambda: wf.decide(arjun, "SUP001", True, reason, True))
    attempt("approve supplier with a planted instruction",
            lambda: wf.decide(arjun, "SUP006", True, reason, True))

    step("6. Supplier sends the missing PAN card and the workflow reruns")
    (ROOT / "inbox" / "SUP002" / "pan.txt").write_text(
        "PERMANENT ACCOUNT NUMBER\nCompany Name: Orion Sample Logistics Private Limited\nPAN: AAACC1002F\n")
    orion = login("orion", DEMO_PASSWORD)
    print(f"  SUP002: {wf.submit(orion, ROOT / 'inbox' / 'SUP002')}")

    step("7. Audit trail")
    for e in wf.audit.entries():
        if e["action"] in ("ACCESS_DENIED", "APPROVAL_BLOCKED", "RECOMMENDED", "APPROVED"):
            print(f"  {e['time']}  {e['actor']:<7}{e['action']:<18}{e['supplier']}")
    print(f"  Hash chain intact: {wf.audit.verify()}")


if __name__ == "__main__":
    main()
