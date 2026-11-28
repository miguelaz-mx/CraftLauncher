import hashlib
import json
import re
import time
import uuid
from dataclasses import asdict, dataclass

from .constants import launcher_dir
from .http import atomic_write_text

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")

_ACCOUNTS_FILE = launcher_dir() / "accounts.json"


def offline_uuid(username: str) -> str:
    digest = hashlib.md5(f"OfflinePlayer:{username}".encode("utf-8")).digest()
    return str(uuid.UUID(bytes=digest, version=3))


def is_valid_username(username: str) -> bool:
    return bool(USERNAME_RE.match(username or ""))


@dataclass
class Account:
    username: str
    uuid: str
    created_at: float


def load_accounts() -> list[Account]:
    if not _ACCOUNTS_FILE.is_file():
        return []
    try:
        raw = json.loads(_ACCOUNTS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    accounts = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("username"):
            continue
        try:
            created = float(item.get("created_at") or time.time())
        except (TypeError, ValueError):
            created = time.time()
        accounts.append(
            Account(
                username=str(item["username"]),
                uuid=item.get("uuid") or offline_uuid(str(item["username"])),
                created_at=created,
            )
        )
    return accounts


def save_accounts(accounts: list[Account]) -> None:
    payload = [asdict(account) for account in accounts]
    atomic_write_text(_ACCOUNTS_FILE, json.dumps(payload, indent=2))


def get_account(username: str) -> Account | None:
    for account in load_accounts():
        if account.username.lower() == (username or "").lower():
            return account
    return None


def add_account(username: str) -> Account:
    username = (username or "").strip()
    if not is_valid_username(username):
        raise ValueError("El nombre debe tener 3-16 caracteres (letras, números o _)")
    accounts = load_accounts()
    for account in accounts:
        if account.username.lower() == username.lower():
            accounts.remove(account)
            accounts.insert(0, account)
            save_accounts(accounts)
            return account
    account = Account(username=username, uuid=offline_uuid(username), created_at=time.time())
    accounts.insert(0, account)
    save_accounts(accounts)
    return account


def remove_account(username: str) -> None:
    accounts = [a for a in load_accounts() if a.username.lower() != username.lower()]
    save_accounts(accounts)
