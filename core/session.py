# core/session.py
"""
Per-session state: enabled servers + chat history.
In production: back with Redis (session TTL, multi-instance support).
"""
from dataclasses import dataclass, field
from core.registry import registry


@dataclass
class Session:
    session_id: str
    user_id: str
    enabled_servers: set[str] = field(default_factory=set)
    history: list[dict] = field(default_factory=list)

    def toggle(self, server_name: str, on: bool):
        if on:
            self.enabled_servers.add(server_name)
        else:
            self.enabled_servers.discard(server_name)


_store: dict[str, Session] = {}


def get_session(session_id: str, user_id: str) -> Session:
    if session_id not in _store:
        s = Session(session_id=session_id, user_id=user_id)
        # Initialize with defaults for this user
        s.enabled_servers = registry.default_enabled(user_id)
        _store[session_id] = s
    return _store[session_id]


def delete_session(session_id: str):
    _store.pop(session_id, None)
