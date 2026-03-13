# MCP Chat UI

A HuggingFace Chat-style web UI with toggleable MCP server support.

## Structure

```
mcpchat/
├── main.py                  # FastAPI app entrypoint
├── requirements.txt
├── .env.example
├── core/
│   ├── models.py            # Pydantic models + request schemas
│   ├── builtin_servers.py   # Your ecosystem's hardcoded servers
│   ├── user_store.py        # Per-user server store (encrypted tokens)
│   ├── registry.py          # MCPRegistry — unified resolver
│   └── session.py           # Per-session state (enabled servers + history)
├── routers/
│   ├── servers.py           # GET /servers, POST /toggle, /add, DELETE /remove
│   └── chat.py              # POST /chat (SSE streaming)
├── frontend/
│   └── index.html           # Full HF Chat-style UI (single file)
└── servers/                 # Your custom stdio MCP servers (optional)
```

## Server tiers

| Tier | Who defines it | Auth | Removable |
|---|---|---|---|
| Built-in | You (code) | Token in .env | No (toggle only) |
| User-added | End user | Optional (Bearer / API key) | Yes |

User-added servers are **one tier** — auth is simply optional. If the server
is open, no auth header is sent. If the user provides a token, it's encrypted
with Fernet before being stored and injected server-side at request time.
The browser never receives tokens back — only a `has_auth: true/false` boolean.

## Quick start

```bash
cp .env.example .env
# Fill in OPENAI_API_KEY, optional OPENAI_PROJECT_ID, and ENCRYPTION_KEY

pip install -r requirements.txt
uvicorn main:app --reload --port 8000
# Open http://localhost:8000
```

or else 
```bash
cp .env.example .env
# Fill in OPENAI_API_KEY, optional OPENAI_PROJECT_ID, and ENCRYPTION_KEY

uv sync
uv run uvicorn main:app --reload --port 8000
```



## Key design decisions

- **Tokens never cross the auth boundary** (see diagram in architecture)
- **Filter at call time**: MultiServerMCPClient built fresh per request with only enabled servers — disabled servers are never contacted
- **One bad server can't kill a session**: registry falls back to per-server loading if batch fails
- **Pure LLM mode**: all MCP off → `tools=[]` → plain OpenAI chat, no error
- **History persists across toggles**: enabling/disabling a server mid-conversation doesn't wipe history
