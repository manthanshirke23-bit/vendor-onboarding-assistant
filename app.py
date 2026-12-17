"""Interactive menu: registration form, uploads, review and approval."""
import getpass
import json
import shutil
from pathlib import Path

from onboarding.security import AccessDenied, login
from onboarding.workflow import REG_FIELDS, Workflow, WorkflowError

ROOT = Path(__file__).resolve().parent

MENU = """
1 Fill registration form     5 Exception queue
2 Upload a package folder    6 Recommend (procurement)
3 View checklist             7 Approve / reject (approver)
4 View supplier request      8 Verify audit log          0 Exit"""


def register():
    reg = {f: input(f"  {f}: ").strip() for f in REG_FIELDS}
    sid = reg["supplier_id"]
    if not (len(sid) == 6 and sid.startswith("SUP") and sid[3:].isdigit()):
        raise WorkflowError("supplier id must look like SUP007")
    folder = ROOT / "inbox" / sid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "registration.json").write_text(json.dumps(reg, indent=2))
    return folder


def main():
    wf = Workflow(ROOT / "data")
    print("Demo users: priya, arjun, nimbus, orion (password Demo@12345)")
    try:
        user = login(input("Username: ").strip(), getpass.getpass("Password: "))
    except AccessDenied as error:
        return print(error)
    while True:
        print(MENU)
        choice = input("Choose: ").strip()
        try:
            if choice == "0":
                return
            elif choice == "1":
                folder = register()
                input(f"Copy the .txt documents into {folder}, then press Enter...")
                print("Status:", wf.submit(user, folder))
            elif choice == "2":
                folder = input("Folder (e.g. inbox/SUP001): ").strip()
                print("Status:", wf.submit(user, ROOT / folder))
            elif choice in ("3", "4"):
                name = "checklist.md" if choice == "3" else "request_to_supplier.txt"
                print(wf.output(user, input("Supplier id: ").strip(), name))
            elif choice == "5":
                for sid, issue in wf.exception_queue(user):
                    print(sid, issue["kind"], issue["detail"])
            elif choice == "6":
                wf.recommend(user, input("Supplier id: ").strip())
                print("Recommended.")
            elif choice == "7":
                sid = input("Supplier id: ").strip()
                approve = input("approve or reject: ").strip().lower() == "approve"
                reason = input("Reason: ")
                verified = approve and input("Did you verify the originals? (yes/no): ").strip() == "yes"
                wf.decide(user, sid, approve, reason, verified)
                print("Decision recorded.")
            elif choice == "8":
                print("Intact" if wf.audit.verify() else "TAMPERED")
        except (AccessDenied, WorkflowError, FileNotFoundError, json.JSONDecodeError) as error:
            print("Blocked:", error)


if __name__ == "__main__":
    main()
