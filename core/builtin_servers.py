# core/builtin_servers.py
import os
from core.models import MCPServerConfig, ServerTier, AuthType

# ── Define your ecosystem's built-in servers here ─────────────────────
# Tokens come from environment variables — never hardcoded.
# Users can toggle these ON/OFF but cannot remove or edit them.

BUILTIN_SERVERS: list[MCPServerConfig] = [
    # MCPServerConfig(
    #     name="exa_search",
    #     label="Web search",
    #     description="Search the web in real-time using Exa",
    #     tier=ServerTier.BUILTIN,
    #     url="https://mcp.exa.ai/mcp",
    #     transport="http",
    #     auth_type=AuthType.BEARER,
    #     auth_header="Authorization",
    #     auth_token=os.environ.get("EXA_API_KEY"),
    #     enabled_by_default=True,
    # ),
    # MCPServerConfig(
    #     name="platform_docs",
    #     label="Platform docs",
    #     description="Search and read our platform documentation",
    #     tier=ServerTier.BUILTIN,
    #     url=os.environ.get("DOCS_MCP_URL", "https://docs.yourplatform.com/mcp"),
    #     transport="http",
    #     auth_type=AuthType.NONE,
    #     enabled_by_default=True,
    # ),
    # Add more built-ins here as your ecosystem grows
]
