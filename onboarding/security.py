"""Users, roles, masking and a tamper-evident audit log."""
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime

PERMISSIONS = {
    "supplier": {"submit", "view"},
    "procurement": {"submit", "view", "view_all", "recommend"},
    "approver": {"view", "view_all", "view_sensitive", "decide", "audit"},
}
# Demo accounts only. A real system would keep these in an identity provider.
USERS = {
    "priya": ("procurement", None),
    "arjun": ("approver", None),
    "nimbus": ("supplier", "SUP001"),
    "orion": ("supplier", "SUP002"),
}
DEMO_PASSWORD = "Demo@12345"
SALT = b"demo-salt"


def _hash(password):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), SALT, 100_000)


HASHES = {name: _hash(DEMO_PASSWORD) for name in USERS}


@dataclass(frozen=True)
class User:
    name: str
    role: str
    supplier_id: str = None


class AccessDenied(Exception):
    pass


def login(name, password):
    if name not in USERS or not hmac.compare_digest(_hash(password), HASHES[name]):
        raise AccessDenied("wrong username or password")
    return User(name, *USERS[name])


def require(user, permission, audit, supplier_id=None):
    allowed = permission in PERMISSIONS[user.role]
    if supplier_id and user.role == "supplier":
        allowed = allowed and user.supplier_id == supplier_id
    if not allowed:
        audit.write(user.name, "ACCESS_DENIED", supplier_id, permission)
        raise AccessDenied(f"{user.name} ({user.role}) may not {permission} {supplier_id or ''}".strip())


def mask(value):
    return value if not value or len(value) <= 4 else "*" * (len(value) - 4) + value[-4:]


class Audit:
    """Each line stores the previous line's hash, so edits are detectable."""

    def __init__(self, path):
        self.path = path

    def entries(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines()]

    @staticmethod
    def _digest(entry):
        return hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()

    def write(self, actor, action, supplier_id=None, detail=""):
        past = self.entries()
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "actor": actor, "action": action,
                 "supplier": supplier_id, "detail": detail, "prev": past[-1]["hash"] if past else ""}
        entry["hash"] = self._digest(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(entry) + "\n")

    def verify(self):
        prev = ""
        for entry in self.entries():
            body = {k: v for k, v in entry.items() if k != "hash"}
            if body["prev"] != prev or self._digest(body) != entry["hash"]:
                return False
            prev = entry["hash"]
        return True
