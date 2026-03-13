# core/user_store.py
"""
Per-user server store. Tokens encrypted at rest with Fernet.
In production: swap _db dict for SQLite/Postgres rows.
"""
import os, json
from typing import Optional
from cryptography.fernet import Fernet
from core.models import MCPServerConfig, ServerTier, AuthType

# Key must be 32 url-safe base64 bytes. Generate once:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
_RAW_KEY = os.environ.get("ENCRYPTION_KEY", "")
_fernet: Optional[Fernet] = None

def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        if not _RAW_KEY:
            raise RuntimeError("ENCRYPTION_KEY env var not set")
        _fernet = Fernet(_RAW_KEY.encode())
    return _fernet

def _enc(token: str) -> str:
    return _get_fernet().encrypt(token.encode()).decode()

def _dec(token: str) -> str:
    return _get_fernet().decrypt(token.encode()).decode()


# ── In-memory DB (replace with real DB in prod) ───────────────────────
# Structure: { user_id: [ {record_dict}, ... ] }
_db: dict[str, list[dict]] = {}


def add_server(
    user_id: str,
    name: str,
    label: str,
    url: str,
    description: str = "",
    auth_type: AuthType = AuthType.NONE,
    auth_header: str = "Authorization",
    auth_token: Optional[str] = None,
) -> MCPServerConfig:
    """
    Add a user-configured server. auth_token encrypted immediately.
    Returns config (with decrypted token) for immediate use.
    """
    # Namespace name to avoid collision with builtins or other users
    full_name = f"user_{user_id}_{name}"

    # Remove existing entry with same name if present (update flow)
    _db.setdefault(user_id, [])
    _db[user_id] = [r for r in _db[user_id] if r["name"] != full_name]

    record = {
        "name": full_name,
        "label": label,
        "description": description,
        "url": url,
        "auth_type": auth_type,
        "auth_header": auth_header,
        "auth_token_enc": _enc(auth_token) if auth_token else None,
        "enabled_by_default": True,
    }
    _db[user_id].append(record)
    return _record_to_config(record)


def get_servers(user_id: str) -> list[MCPServerConfig]:
    """Return all user-added servers with decrypted tokens (server-side only)."""
    return [_record_to_config(r) for r in _db.get(user_id, [])]


def remove_server(user_id: str, server_name: str) -> bool:
    before = len(_db.get(user_id, []))
    _db[user_id] = [r for r in _db.get(user_id, []) if r["name"] != server_name]
    return len(_db[user_id]) < before


def _record_to_config(record: dict) -> MCPServerConfig:
    token = None
    if record.get("auth_token_enc"):
        token = _dec(record["auth_token_enc"])
    return MCPServerConfig(
        name=record["name"],
        label=record["label"],
        description=record.get("description", ""),
        tier=ServerTier.USER,
        url=record["url"],
        transport="http",
        auth_type=record.get("auth_type", AuthType.NONE),
        auth_header=record.get("auth_header", "Authorization"),
        auth_token=token,
        enabled_by_default=record.get("enabled_by_default", True),
    )
