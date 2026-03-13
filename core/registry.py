"""
MCPRegistry: single source of truth for all MCP servers.
Merges built-ins + user servers, filters by session toggle state,
and builds MultiServerMCPClient configs with auth headers injected.
"""

import logging

import core.user_store as user_store
from core.builtin_servers import BUILTIN_SERVERS
from core.models import MCPServerConfig

log = logging.getLogger(__name__)


class MCPRegistry:
    def all_servers(self, user_id: str) -> list[MCPServerConfig]:
        """All servers available to this user (built-in + their own)."""
        return BUILTIN_SERVERS + user_store.get_servers(user_id)

    def default_enabled(self, user_id: str) -> set[str]:
        return {s.name for s in self.all_servers(user_id) if s.enabled_by_default}

    def _to_mcp_cfg(self, server: MCPServerConfig) -> dict:
        """Convert MCPServerConfig to a MultiServerMCPClient config entry."""
        cfg: dict = {"transport": server.transport, "url": server.url}
        headers = server.build_headers()
        if headers:
            cfg["headers"] = headers
        return cfg

    async def inspect_server(self, user_id: str, server_name: str) -> dict:
        """Probe one server and return a browser-safe connection summary."""
        from langchain_mcp_adapters.client import MultiServerMCPClient

        server = next((s for s in self.all_servers(user_id) if s.name == server_name), None)
        if not server:
            return {"connected": False, "tools": [], "error": "Server not found"}

        try:
            client = MultiServerMCPClient({server.name: self._to_mcp_cfg(server)})
            tools = await client.get_tools()
            tool_names = sorted(
                {
                    getattr(tool, "name", None)
                    for tool in tools
                    if getattr(tool, "name", None)
                }
            )
            return {"connected": True, "tools": tool_names, "error": None}
        except Exception as ex:
            log.error(f"Failed to inspect server {server_name}: {ex}")
            return {"connected": False, "tools": [], "error": str(ex)}

    async def get_tools(self, user_id: str, enabled: set[str]) -> list:
        """
        Build a fresh MultiServerMCPClient with only enabled servers,
        fetch and return merged tool list. Gracefully skips failing servers.
        """
        from langchain_mcp_adapters.client import MultiServerMCPClient

        active = {
            s.name: self._to_mcp_cfg(s)
            for s in self.all_servers(user_id)
            if s.name in enabled
        }

        if not active:
            return []

        try:
            client = MultiServerMCPClient(active)
            return await client.get_tools()
        except Exception as e:
            log.warning(f"Batch tool fetch failed ({e}), falling back to per-server")

        tools = []
        for name, cfg in active.items():
            try:
                client = MultiServerMCPClient({name: cfg})
                server_tools = await client.get_tools()
                tools.extend(server_tools)
                log.debug(f"Loaded {len(server_tools)} tools from {name}")
            except Exception as ex:
                log.error(f"Failed to load tools from {name}: {ex}")
        return tools


registry = MCPRegistry()
