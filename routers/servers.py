from fastapi import APIRouter, HTTPException

import core.user_store as user_store
from core.models import AddServerRequest, RemoveServerRequest, ToggleRequest
from core.registry import registry
from core.session import get_session

router = APIRouter(prefix="/servers", tags=["servers"])


async def _serialize_server(user_id: str, session_id: str, server) -> dict:
    session = get_session(session_id, user_id)
    inspection = await registry.inspect_server(user_id, server.name)
    return {
        **server.safe_dict(),
        "enabled": server.name in session.enabled_servers,
        "connected": inspection["connected"],
        "tools": inspection["tools"],
        "error": inspection["error"],
    }


@router.get("")
async def list_servers(session_id: str, user_id: str):
    """
    Return all servers for this user with their current toggle state.
    Safe for browser: no tokens, only has_auth boolean.
    """
    servers = []
    for server in registry.all_servers(user_id):
        servers.append(await _serialize_server(user_id, session_id, server))
    return servers


@router.post("/add")
async def add_server(req: AddServerRequest):
    """
    Add a user-configured server.
    Auth is optional; if the url works without auth, token can be omitted.
    Token is encrypted immediately on receipt and never returned.
    """
    server = user_store.add_server(
        user_id=req.user_id,
        name=req.name,
        label=req.label,
        url=req.url,
        description=req.description,
        auth_type=req.auth_type,
        auth_header=req.auth_header,
        auth_token=req.auth_token,
    )

    session = get_session(req.session_id, req.user_id)
    session.enabled_servers.add(server.name)
    return await _serialize_server(req.user_id, req.session_id, server)


@router.delete("/remove")
async def remove_server(req: RemoveServerRequest):
    """Remove a user-added server. Built-ins cannot be removed."""
    builtin_names = {s.name for s in registry.all_servers(req.user_id) if s.tier == "builtin"}
    if req.server_name in builtin_names:
        raise HTTPException(400, "Cannot remove built-in servers")

    removed = user_store.remove_server(req.user_id, req.server_name)
    if not removed:
        raise HTTPException(404, f"Server {req.server_name!r} not found")

    session = get_session(req.session_id, req.user_id)
    session.enabled_servers.discard(req.server_name)
    return {"removed": req.server_name}


@router.post("/toggle")
async def toggle_server(req: ToggleRequest):
    """Toggle a single server on/off for this session."""
    server = next((s for s in registry.all_servers(req.user_id) if s.name == req.server_name), None)
    if not server:
        raise HTTPException(404, f"Unknown server: {req.server_name!r}")

    session = get_session(req.session_id, req.user_id)
    session.toggle(req.server_name, req.enabled)
    return await _serialize_server(req.user_id, req.session_id, server)
