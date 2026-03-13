# core/models.py
from pydantic import BaseModel, field_validator
from enum import Enum
from typing import Optional


class ServerTier(str, Enum):
    BUILTIN = "builtin"
    USER = "user"           # open + auth unified — auth is just optional


class AuthType(str, Enum):
    NONE = "none"
    BEARER = "bearer"       # Authorization: Bearer <token>
    API_KEY = "api_key"     # custom header name + value


class MCPServerConfig(BaseModel):
    name: str
    label: str
    description: str = ""
    tier: ServerTier
    url: str                         # always HTTP for user servers
    transport: str = "http"
    auth_type: AuthType = AuthType.NONE
    auth_header: str = "Authorization"
    auth_token: Optional[str] = None  # plaintext only server-side; never serialized out
    enabled_by_default: bool = True

    model_config = {"use_enum_values": True}

    def build_headers(self) -> dict:
        """Produce the headers dict to inject into MCP client config."""
        if self.auth_type == AuthType.BEARER and self.auth_token:
            return {self.auth_header: f"Bearer {self.auth_token}"}
        if self.auth_type == AuthType.API_KEY and self.auth_token:
            return {self.auth_header: self.auth_token}
        return {}

    def safe_dict(self) -> dict:
        """Safe representation for the browser — no tokens."""
        return {
            "name": self.name,
            "label": self.label,
            "description": self.description,
            "tier": self.tier,
            "url": self.url,
            "auth_type": self.auth_type,
            "has_auth": self.auth_token is not None,
            "enabled_by_default": self.enabled_by_default,
        }


# ── Request / Response schemas ─────────────────────────────────────────

class ChatRequest(BaseModel):
    session_id: str
    user_id: str
    message: str

class ToggleRequest(BaseModel):
    session_id: str
    user_id: str
    server_name: str
    enabled: bool

class AddServerRequest(BaseModel):
    user_id: str
    session_id: str
    name: str
    label: str
    url: str
    description: str = ""
    auth_type: AuthType = AuthType.NONE
    auth_header: str = "Authorization"
    auth_token: Optional[str] = None

    @field_validator("url")
    @classmethod
    def must_be_http(cls, v):
        if not v.startswith(("http://", "https://")):
            raise ValueError("url must be http or https")
        return v

    @field_validator("name")
    @classmethod
    def slugify(cls, v):
        import re
        v = re.sub(r"[^a-z0-9_]", "_", v.lower())
        if not v:
            raise ValueError("name must contain alphanumeric characters")
        return v

class RemoveServerRequest(BaseModel):
    user_id: str
    session_id: str
    server_name: str
