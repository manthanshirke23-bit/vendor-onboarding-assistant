"""Browser UI. Run `python3 web.py`, then open http://127.0.0.1:8000
Add --reset to start again with fresh synthetic data."""
import hashlib
import html
import json
import secrets
import shutil
import sys
import threading
from email import policy
from email.parser import BytesParser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import os
import generate_data
from onboarding import rules
from onboarding.security import USERS, DEMO_PASSWORD, AccessDenied, login, require
from onboarding.workflow import REG_FIELDS, Workflow, WorkflowError

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "web_data"
SESSIONS = {}
LOCK = threading.Lock()
SLOTS = {"INCORPORATION": "incorporation", "PAN_CARD": "pan", "GST_CERTIFICATE": "gst",
         "BANK_PROOF": "cheque", "INSURANCE": "insurance"}
STATUS = {"PENDING_REVIEW": ("Ready for review", "blue"), "ACTION_REQUIRED": ("Action required", "amber"),
          "EXCEPTION_REVIEW": ("Exception", "red"), "APPROVED": ("Approved", "green"),
          "REJECTED": ("Rejected", "grey")}
RESULT = {"OK": "green", "MISSING": "amber", "EXPIRED": "amber", "INCONSISTENT": "red", "REVIEW": "red"}
FIELD_NAMES = {"supplier_id": "Supplier ID", "company_name": "Company name", "pan": "PAN", "gstin": "GSTIN",
               "account_number": "Bank account number", "ifsc": "IFSC"}
wf = Workflow(DATA)

CSS = """
*{box-sizing:border-box}
body{margin:0;font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;background:#f5f6f8;color:#1c2430}
header{display:flex;gap:24px;align-items:center;padding:12px 28px;background:#13233f;color:#fff}
header a{color:#cfdaee;text-decoration:none}header a:hover{color:#fff}
header .who{margin-left:auto;font-size:13px;color:#cfdaee}
main{max-width:1040px;margin:28px auto;padding:0 20px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:16px;margin:0 0 14px}.sub{color:#64708a;margin:0 0 22px}
.card{background:#fff;border:1px solid #e1e5ec;border-radius:10px;padding:20px;margin-bottom:18px;overflow-x:auto}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin-bottom:18px}
.stat{background:#fff;border:1px solid #e1e5ec;border-radius:10px;padding:16px}
.stat b{display:block;font-size:28px}.stat span{color:#64708a;font-size:13px}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:10px;border-bottom:1px solid #edf0f4}
th{font-size:12px;color:#64708a;font-weight:600}
.badge{display:inline-block;padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;white-space:nowrap}
.blue{background:#e3edff;color:#1d4ea8}.amber{background:#fff1d6;color:#8a5700}.red{background:#fde5e5;color:#a32121}
.green{background:#dff5e5;color:#1c6b35}.grey{background:#eceef2;color:#4d5668}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
label{display:block;font-size:13px;font-weight:600;margin-bottom:4px}
input[type=text],input[type=password],textarea{width:100%;padding:9px 11px;border:1px solid #c9d0dc;border-radius:7px;font:inherit}
button,.button{background:#1f5fd6;color:#fff;border:0;border-radius:7px;padding:9px 18px;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;display:inline-block}
button.danger{background:#b42323}header button{background:transparent;border:1px solid #4d628a;padding:5px 12px}
.flash{padding:12px 16px;border-radius:8px;margin-bottom:18px}
pre{background:#f5f6f8;padding:14px;border-radius:8px;white-space:pre-wrap;overflow-wrap:anywhere}
.login{max-width:380px;margin:9vh auto}.actions{display:flex;gap:10px;margin-top:14px;flex-wrap:wrap}
a{color:#1f5fd6}
body{background:#f3f5f9}
header{position:sticky;top:0;z-index:5;padding:0 28px;min-height:58px;background:#111c34}
header strong{font-size:16px;margin-right:8px}
header nav{display:flex;gap:4px}header nav a{padding:7px 12px;border-radius:7px}
header nav a.on{background:#26385f;color:#fff}
main{max-width:1120px}
.card,.stat{border-color:#e3e7ef;border-radius:14px;box-shadow:0 1px 3px rgba(17,28,52,.06)}
.stat{display:block;color:inherit;text-decoration:none;border-top:4px solid var(--c);transition:transform .12s,box-shadow .12s}
.stat:hover,.stat.on{transform:translateY(-2px);box-shadow:0 8px 20px rgba(17,28,52,.10)}
.stat.on{background:#f0f5ff}.stat b{font-size:30px;line-height:1.2}
tr:hover td{background:#f8faff}th{text-transform:uppercase;letter-spacing:.04em}
.badge{padding:3px 11px}
.bar{display:inline-block;width:110px;height:7px;border-radius:9px;background:#e8ebf1;margin-right:10px;vertical-align:middle;overflow:hidden}
.bar i{display:block;height:100%;background:#2e9e5b}
.hero{display:flex;gap:16px;align-items:center;margin-bottom:18px}.hero h1{margin:0}
.avatar{width:52px;height:52px;border-radius:13px;display:grid;place-items:center;background:#dde8ff;color:#1d4ea8;font-weight:700;font-size:18px;flex:none}
.hero .end{margin-left:auto}
.steps{display:flex;list-style:none;padding:0;margin:0 0 18px;gap:8px;flex-wrap:wrap}
.steps li{flex:1;min-width:150px;background:#fff;border:1px solid #e3e7ef;border-radius:10px;padding:10px 14px;font-size:13px;font-weight:600;color:#7b869c}
.steps li.done{background:#e8f7ed;border-color:#bfe5cb;color:#1c6b35}
.steps li.now{border:2px solid #1f5fd6;color:#1d4ea8}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:18px;align-items:start}
input[type=file]{width:100%;padding:12px;border:1.5px dashed #b9c3d6;border-radius:9px;background:#f9fafd;font-size:13px}
input:focus,textarea:focus{outline:3px solid #c9dafc;border-color:#1f5fd6}
button:hover,.button:hover{filter:brightness(1.1)}
summary{cursor:pointer;padding:6px 0;font-weight:600}
.signin{min-height:100vh;margin:-28px auto;display:grid;place-items:center}
.signin .login{margin:0;width:100%;max-width:440px}
.logo{width:48px;height:48px;border-radius:12px;background:#1f5fd6;color:#fff;display:grid;place-items:center;font-weight:800;margin-bottom:14px}
.signin button{width:100%;padding:11px}
@media(max-width:700px){header{flex-wrap:wrap;padding:10px 14px}.cols{grid-template-columns:1fr}}
"""


def esc(value):
    return html.escape(str(value if value is not None else "—"))


def badge(text, colour):
    return f'<span class="badge {colour}">{esc(text)}</span>'


def status_badge(status):
    return badge(*STATUS[status])


def table(headers, rows, empty="Nothing here."):
    if not rows:
        return f'<p class="sub">{empty}</p>'
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def card(title, body):
    return f'<section class="card"><h2>{title}</h2>{body}</section>'


def form(session, action, body, upload=False):
    enc = ' enctype="multipart/form-data"' if upload else ""
    return (f'<form method="post" action="{action}"{enc}>'
            f'<input type="hidden" name="csrf" value="{session["csrf"]}">{body}</form>')


def version(record):
    return hashlib.sha256(json.dumps([record["registration"], record["documents"]], sort_keys=True).encode()).hexdigest()


def page(title, content, session=None):
    nav = flash = ""
    if session:
        user = session["user"]
        if user.role == "supplier":
            items = [("/", "My onboarding")]
        else:
            items = [("/", "Dashboard"), ("/exceptions", "Exceptions"),
                     ("/new", "Register supplier") if user.role == "procurement" else ("/audit", "Audit log")]
        current = session.get("path", "/")
        links = "".join(f'<a class="{"on" if href == current else ""}" href="{href}">{label}</a>' for href, label in items)
        nav = (f'<header><strong>Vendor Onboarding</strong><nav>{links}</nav><span class="who">{esc(user.name)} · '
               f'{esc(user.role)}</span>{form(session, "/logout", "<button>Log out</button>")}</header>')
        if session.get("flash"):
            colour, message = session.pop("flash")
            flash = f'<div class="flash {colour}">{esc(message)}</div>'
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>{esc(title)}</title><style>{CSS}</style>{nav}<main>{flash}{content}</main></html>')


def login_page(error=""):
    rows = [[esc(n), esc(role), esc(sid or "all suppliers")] for n, (role, sid) in USERS.items()]
    message = f'<div class="flash red">{esc(error)}</div>' if error else ""
    return page("Sign in", f"""<div class="signin"><div class="login">{message}<div class="card"><div class="logo">VO</div><h1>Vendor Onboarding</h1>
<p class="sub">Sign in to continue</p><form method="post" action="/login">
<label>Username</label><input type="text" name="username" required autofocus><br><br>
<label>Password</label><input type="password" name="password" required><br><br>
<button>Sign in</button></form></div>
<div class="card"><h2>Demo accounts</h2>{table(["User", "Role", "Access"], rows)}
<p class="sub">Password for all: {DEMO_PASSWORD}</p></div></div></div>""")


def dashboard(session):
    records = wf.all_records(session["user"])
    chosen = session.get("query", {}).get("status", [""])[0]
    colours = {"blue": "#3b6fe0", "amber": "#e39b16", "red": "#d64545", "green": "#2e9e5b", "grey": "#8b93a5"}
    stats = "".join(
        f'<a class="stat {"on" if k == chosen else ""}" style="--c:{colours[colour]}" href="/?status={"" if k == chosen else k}">'
        f'<b>{sum(r["status"] == k for r in records)}</b><span>{label}</span></a>'
        for k, (label, colour) in STATUS.items())
    rows = []
    for r in records:
        if chosen and r["status"] != chosen:
            continue
        reg = r["registration"]
        ok = sum(v == "OK" for v in r["checklist"].values())
        total = len(rules.REQUIRED)
        rows.append([f'<a href="/supplier?id={esc(reg["supplier_id"])}">{esc(reg["supplier_id"])}</a>',
                     f'<b>{esc(reg["company_name"])}</b>',
                     f'<span class="bar"><i style="width:{100 * ok // total}%"></i></span>{ok} of {total}',
                     str(len(r["issues"])), status_badge(r["status"])])
    return page("Dashboard", f'<h1>Supplier dashboard</h1><p class="sub">Select a card to filter the list</p>'
                f'<div class="stats">{stats}</div>'
                + card("Suppliers", table(["ID", "Company", "Documents OK", "Open issues", "Status"], rows,
                                          "No suppliers with this status.")), session)


def steps(record):
    """Where the supplier is in the process."""
    status = record["status"]
    if status in ("APPROVED", "REJECTED"):
        now = 4
    elif status == "PENDING_REVIEW":
        now = 2 if record["recommended_by"] else 1
    else:
        now = 0
    names = ["Documents and checks", "Procurement review", "Approver decision",
             "Rejected" if status == "REJECTED" else "Approved"]
    return '<ol class="steps">' + "".join(
        f'<li class="{"done" if i < now or (now == 4) else "now" if i == now else ""}">{i + 1}. {n}</li>'
        for i, n in enumerate(names)) + "</ol>"


def upload_form(session, sid, registration=None):
    fields = ""
    for f in REG_FIELDS:
        if f == "supplier_id" and sid:
            continue
        hint = "leave blank to keep current" if registration else ""
        fields += f'<div><label>{FIELD_NAMES[f]}</label><input type="text" name="{f}" placeholder="{hint}"></div>'
    files = "".join(f'<div><label>{label}</label><input type="file" name="doc_{kind}" accept=".txt"></div>'
                    for kind, label in rules.REQUIRED.items())
    hidden = f'<input type="hidden" name="supplier_id" value="{esc(sid)}">' if sid else ""
    return card("Upload documents" if registration else "Registration form",
                form(session, "/submit", f'{hidden}<div class="grid">{fields}</div><br><div class="grid">{files}</div>'
                     '<p class="sub">.txt files only. A new file replaces the old one for that document.</p>'
                     '<button>Submit for checking</button>', upload=True))


def supplier_page(session, sid):
    user = session["user"]
    r = wf.view(user, sid)
    reg = r["registration"]
    initials = "".join(word[0] for word in reg["company_name"].split()[:2]).upper()
    out = (f'<div class="hero"><div class="avatar">{esc(initials)}</div><div><h1>{esc(reg["company_name"])}</h1>'
           f'<span class="sub">{esc(sid)}</span></div><div class="end">{status_badge(r["status"])}</div></div>')
    if user.role != "supplier":  # a supplier does not see internal review progress
        out += steps(r)
    rows = [[label, badge(r["checklist"].get(k, "MISSING"), RESULT[r["checklist"].get(k, "MISSING")])]
            for k, label in rules.REQUIRED.items()]
    checklist_card = card("Checklist", table(["Required document", "Result"], rows))
    issues = [[badge(i["kind"], RESULT[i["kind"]]), esc(i["detail"])] for i in r["issues"]]
    out += f'<div class="cols">{checklist_card}{card("Open issues", table(["Type", "Detail"], issues, "No open issues."))}</div>'

    if user.role != "supplier":
        compare = []
        for doc in r["documents"]:
            data = doc["data"]
            found = ", ".join(f"{k.replace('_', ' ')}: {data[k]}" for k in
                              ("company_name", "pan", "gstin", "account_number", "expiry_date") if data[k])
            compare.append([esc(doc["file"]), esc(data["document_type"]), esc(found), f'{data["confidence"]:.0%}'])
        form_values = " · ".join(f"{FIELD_NAMES[f]}: {reg[f]}" for f in REG_FIELDS[1:])
        out += card("Extracted by AI (check against the originals)",
                    f'<p class="sub">On the form: {esc(form_values)}</p>'
                    + table(["File", "Type", "Values", "Confidence"], compare))
    if user.role == "approver":
        originals = ""
        for doc in r["documents"]:
            path = DATA / "uploads" / sid / Path(doc["file"]).name
            if path.exists():
                originals += f'<details><summary>{esc(path.name)}</summary><pre>{esc(path.read_text(errors="replace"))}</pre></details>'
        out += card("Original documents", originals or '<p class="sub">Not available.</p>')

    request = wf.output(user, sid, "request_to_supplier.txt")
    out += card("Request to supplier", f"<pre>{esc(request)}</pre>")

    if user.role == "procurement":
        if r["recommended_by"]:
            body = f'<p>Recommended by {esc(r["recommended_by"])}. Waiting for an approver.</p>'
        elif r["status"] == "PENDING_REVIEW":
            body = form(session, "/recommend", f'<input type="hidden" name="supplier_id" value="{esc(sid)}">'
                        '<button>Recommend for approval</button>')
        else:
            body = '<p class="sub">Available once the checklist is clean and no decision has been made.</p>'
        out += card("Procurement review", body) + upload_form(session, sid, reg)
    elif user.role == "approver":
        if r["decision"]:
            body = f'<p>{status_badge(r["status"])} by {esc(r["decision"]["by"])}: {esc(r["decision"]["reason"])}</p>'
        else:
            recommended = esc(r["recommended_by"] or "not yet recommended")
            body = form(session, "/decide", f'<input type="hidden" name="supplier_id" value="{esc(sid)}">'
                        f'<input type="hidden" name="version" value="{version(r)}">'
                        f'<p class="sub">Procurement: {recommended}</p>'
                        '<label>Reason</label><textarea name="reason" rows="3" required minlength="10"></textarea>'
                        '<p><input type="checkbox" name="verified" value="yes" id="v"> '
                        '<label for="v" style="display:inline">I checked the original documents myself</label></p>'
                        '<div class="actions"><button name="choice" value="approve">Approve</button>'
                        '<button class="danger" name="choice" value="reject">Reject</button></div>')
        out += card("Final decision", body)
    else:
        out += upload_form(session, sid, reg)
    return page(sid, out, session)


def exceptions(session):
    rows = [[f'<a href="/supplier?id={esc(sid)}">{esc(sid)}</a>', badge(i["kind"], RESULT[i["kind"]]), esc(i["detail"])]
            for sid, i in wf.exception_queue(session["user"])]
    return page("Exceptions", '<h1>Exception queue</h1><p class="sub">Most serious first</p>'
                + card("Routed to procurement", table(["Supplier", "Type", "Detail"], rows, "No exceptions.")), session)


def audit_page(session):
    require(session["user"], "audit", wf.audit)
    rows = [[esc(e["time"]), esc(e["actor"]), esc(e["action"]), esc(e["supplier"]), esc(e["detail"])]
            for e in reversed(wf.audit.entries()[-100:])]
    state = badge("Hash chain intact", "green") if wf.audit.verify() else badge("Log has been altered", "red")
    return page("Audit log", f'<h1>Audit log</h1><p class="sub">Latest 100 events &nbsp; {state}</p>'
                + card("Events", table(["Time", "User", "Action", "Supplier", "Detail"], rows)), session)


def handle_submit(user, fields, files):
    sid = fields.get("supplier_id", "").strip().upper()
    wf._dir(sid)  # rejects anything that is not SUPnnn
    require(user, "submit", wf.audit, sid)
    folder = DATA / "uploads" / sid
    stored = folder / "registration.json"
    registration = json.loads(stored.read_text()) if stored.exists() else {}
    registration.update({f: fields[f].strip() for f in REG_FIELDS if fields.get(f, "").strip()})
    registration["supplier_id"] = sid
    missing = [FIELD_NAMES[f] for f in REG_FIELDS if not registration.get(f)]
    if missing:
        raise WorkflowError("please fill in: " + ", ".join(missing))
    for name, _ in files.values():
        if not name.lower().endswith(".txt"):
            raise WorkflowError("only .txt files are accepted")
    folder.mkdir(parents=True, exist_ok=True)
    stored.write_text(json.dumps(registration, indent=2))
    for field, (_, content) in files.items():
        kind = field.removeprefix("doc_")
        if kind in SLOTS:
            (folder / f"{SLOTS[kind]}.txt").write_bytes(content)
    return sid, wf.submit(user, folder)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def session(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return SESSIONS.get(cookie["sid"].value) if "sid" in cookie else None

    def reply(self, body, code=200):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, where, cookie=None):
        self.send_response(303)
        self.send_header("Location", where)
        if cookie:
            self.send_header("Set-Cookie", f"sid={cookie}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()

    def do_GET(self):
        session = self.session()
        url = urlparse(self.path)
        if not session:
            return self.reply(login_page())
        with LOCK:
            try:
                user = session["user"]
                session["path"], session["query"] = url.path, parse_qs(url.query)
                if url.path == "/":
                    if user.role == "supplier":
                        return self.reply(supplier_page(session, user.supplier_id))
                    return self.reply(dashboard(session))
                if url.path == "/supplier":
                    return self.reply(supplier_page(session, parse_qs(url.query).get("id", [""])[0]))
                if url.path == "/exceptions":
                    return self.reply(exceptions(session))
                if url.path == "/audit":
                    return self.reply(audit_page(session))
                if url.path == "/new":
                    require(user, "recommend", wf.audit)
                    return self.reply(page("Register", "<h1>Register a supplier</h1>"
                                           '<p class="sub">Use an ID such as SUP007</p>' + upload_form(session, ""), session))
                self.reply(page("Not found", "<h1>Page not found</h1>", session), 404)
            except AccessDenied as error:
                self.reply(page("Access denied", card("Access denied", esc(error)), session), 403)
            except WorkflowError as error:
                self.reply(page("Not found", card("Not available", esc(error)), session), 404)

    def read_form(self):
        length = int(self.headers.get("Content-Length", 0))
        if length > 1_000_000:
            raise WorkflowError("upload is larger than 1 MB")
        raw = self.rfile.read(length)
        kind = self.headers.get("Content-Type", "")
        if not kind.startswith("multipart/form-data"):
            return {k: v[0] for k, v in parse_qs(raw.decode()).items()}, {}
        message = BytesParser(policy=policy.default).parsebytes(f"Content-Type: {kind}\r\n\r\n".encode() + raw)
        fields, files = {}, {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            content = part.get_payload(decode=True) or b""
            if part.get_filename():
                files[name] = (part.get_filename(), content)
            elif part.get_filename() is None:
                fields[name] = content.decode("utf-8", errors="replace")
        return fields, files

    def do_POST(self):
        session = self.session()
        back = "/"
        try:
            fields, files = self.read_form()
            with LOCK:
                if self.path == "/login":
                    user = login(fields.get("username", "").strip(), fields.get("password", ""))
                    token = secrets.token_urlsafe(32)
                    SESSIONS[token] = {"user": user, "csrf": secrets.token_urlsafe(32)}
                    wf.audit.write(user.name, "LOGIN")
                    return self.redirect("/", token)
                if not session or not secrets.compare_digest(fields.get("csrf", "").encode(), session["csrf"].encode()):
                    return self.reply(login_page("Please sign in again."), 403)
                user, sid = session["user"], fields.get("supplier_id", "").strip().upper()
                if self.path == "/logout":
                    for token in [t for t, s in SESSIONS.items() if s is session]:
                        del SESSIONS[token]
                    return self.redirect("/")
                if sid:
                    back = f"/supplier?id={sid}" if (DATA / "records" / sid).is_dir() else "/new"
                if self.path == "/submit":
                    sid, status = handle_submit(user, fields, files)
                    session["flash"] = ("blue", f"Submitted and checked: {STATUS[status][0]}")
                    back = f"/supplier?id={sid}"
                elif self.path == "/recommend":
                    wf.recommend(user, sid)
                    session["flash"] = ("green", "Recommended. An approver must now decide.")
                elif self.path == "/decide":
                    require(user, "decide", wf.audit, sid)
                    if fields.get("version") != version(wf.view(user, sid)):
                        raise WorkflowError("the submission changed while you were reviewing it; check it again")
                    approve = fields.get("choice") == "approve"
                    wf.decide(user, sid, approve, fields.get("reason", ""), fields.get("verified") == "yes")
                    session["flash"] = ("green", "Decision recorded.")
                return self.redirect(back)
        except (AccessDenied, WorkflowError) as error:
            if not session:
                return self.reply(login_page(str(error)), 403)
            session["flash"] = ("red", str(error)[0].upper() + str(error)[1:])
            self.redirect(back)


def seed():
    generate_data.generate(DATA / "uploads")
    system = login("priya", DEMO_PASSWORD)
    for folder in sorted((DATA / "uploads").iterdir()):
        wf.submit(system, folder)


if __name__ == "__main__":
    if "--reset" in sys.argv:
        shutil.rmtree(DATA, ignore_errors=True)
    if not (DATA / "records").exists():
        seed()

    PORT = int(os.environ.get("PORT", 8000))

    print(f"Server running on port {PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()