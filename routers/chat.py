# routers/chat.py
import json
import logging
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from core.models import ChatRequest
from core.registry import registry
from core.session import get_session

log = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])

load_dotenv(dotenv_path=Path(".env"))

TRACE_PREVIEW_LIMIT = 1500


def _get_llm() -> ChatOpenAI:
    """
    Configure the LLM via environment variables so you can switch
    providers/models without touching this file.

    Supported env vars:
    - LLM_PROVIDER: "huggingface" (default) or "openai"
    - OPENAI_API_KEY: required for all providers (used as auth token)
    - HF_BASE_URL: optional, defaults to "https://router.huggingface.co/v1"
    - HF_MODEL: optional, defaults to "openai/gpt-oss-20b:groq"
    - HF_BILL_TO: optional, used for "X-HF-Bill-To" header
    - OPENAI_MODEL: optional, defaults to "gpt-4o-mini"
    """
    api_key = os.getenv("API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail=(
                "OPENAI_API_KEY is not set. Create a .env file or export the "
                "variable before starting the app."
            ),
        )

    provider = (os.getenv("LLM_PROVIDER") or "huggingface").lower()

    if provider == "openai":
        # Direct OpenAI usage (no custom base_url)
        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            api_key=api_key,
            streaming=True,
            max_tokens=4096,
        )

    # Default: Hugging Face router
    hf_base_url = os.getenv("HF_BASE_URL", "https://router.huggingface.co/v1")
    hf_model = os.getenv("HF_MODEL", "openai/gpt-oss-20b:groq")
    hf_bill_to = os.getenv("HF_BILL_TO")
    
    default_headers = {}
    if hf_bill_to:
        default_headers["X-HF-Bill-To"] = hf_bill_to

    return ChatOpenAI(
        base_url=hf_base_url,
        model=hf_model,
        default_headers=default_headers or None,
        api_key=api_key,
        streaming=True,
        max_tokens=4096,
    )
    


@router.post("/chat")
async def chat(req: ChatRequest):
    llm = _get_llm()
    session = get_session(req.session_id, req.user_id)
    session.history.append({"role": "user", "content": req.message})

    tools = await registry.get_tools(req.user_id, session.enabled_servers)
    agent = create_agent(llm, tools=tools) if tools else None

    async def event_stream():
        full_response = ""
        pending_calls: dict[str, str] = {}
        seen_trace_call_ids: set[str] = set()
        seen_trace_result_ids: set[str] = set()
        seen_ai_text_by_msg_id: dict[str, str] = {}

        try:
            if agent:
                async for chunk in agent.astream(
                    {"messages": [{"role": m["role"], "content": m["content"]} for m in session.history]},
                    stream_mode="updates",
                ):
                    for step_data in chunk.values():
                        for msg in step_data.get("messages", []):
                            msg_type = _message_type(msg)

                            if msg_type == "ai":
                                msg_id = _message_id(msg)
                                text = _extract_message_text(msg)
                                previous = seen_ai_text_by_msg_id.get(msg_id, "")
                                delta = text[len(previous):] if text.startswith(previous) else text
                                seen_ai_text_by_msg_id[msg_id] = text

                                for call in _extract_tool_calls(msg):
                                    call_id = str(call["call_id"])
                                    pending_calls[call_id] = call["tool_name"]
                                    if call_id in seen_trace_call_ids:
                                        continue
                                    seen_trace_call_ids.add(call_id)
                                    yield _sse(
                                        {
                                            "type": "trace_tool_call",
                                            "call_id": call_id,
                                            "tool_name": call["tool_name"],
                                            "args": call["args"],
                                        }
                                    )

                                if delta:
                                    full_response += delta
                                    yield _sse({"type": "assistant_text_delta", "content": delta})

                            elif msg_type == "tool":
                                call_id = _tool_call_id(msg)
                                trace_id = call_id or _message_id(msg)
                                if trace_id in seen_trace_result_ids:
                                    continue
                                seen_trace_result_ids.add(trace_id)

                                tool_name = _tool_name(msg) or pending_calls.get(call_id or "", "tool")
                                raw_result = _extract_message_text(msg)
                                preview, truncated = _preview(raw_result, TRACE_PREVIEW_LIMIT)
                                yield _sse(
                                    {
                                        "type": "trace_tool_result",
                                        "call_id": call_id,
                                        "tool_name": tool_name,
                                        "result_preview": preview,
                                        "truncated": truncated,
                                    }
                                )
            else:
                async for chunk in llm.astream(
                    [{"role": m["role"], "content": m["content"]} for m in session.history]
                ):
                    text = chunk.content or ""
                    if not text:
                        continue
                    full_response += text
                    yield _sse({"type": "assistant_text_delta", "content": text})

        except Exception as e:
            log.exception("Chat error")
            yield _sse({"type": "error", "content": str(e)})
        finally:
            session.history.append({"role": "assistant", "content": full_response})
            yield _sse({"type": "done", "content": full_response})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


def _sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"


def _message_type(msg: Any) -> str:
    name = msg.__class__.__name__.lower()
    if "tool" in name:
        return "tool"
    if "ai" in name:
        return "ai"
    if "human" in name:
        return "human"
    return "other"


def _message_id(msg: Any) -> str:
    msg_id = getattr(msg, "id", None)
    if msg_id:
        return str(msg_id)
    return f"{msg.__class__.__name__}:{id(msg)}"


def _extract_message_text(msg: Any) -> str:
    content = getattr(msg, "content", "")
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        chunks: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
                chunks.append(str(block["text"]))
        return "".join(chunks)

    return str(content) if content else ""


def _extract_tool_calls(msg: Any) -> list[dict[str, Any]]:
    tool_calls = getattr(msg, "tool_calls", None) or []
    calls: list[dict[str, Any]] = []

    for idx, call in enumerate(tool_calls):
        if not isinstance(call, dict):
            continue
        tool_name = call.get("name")
        if not tool_name:
            continue
        call_id = call.get("id") or f"{tool_name}:{idx}"
        calls.append(
            {
                "call_id": str(call_id),
                "tool_name": str(tool_name),
                "args": _json_safe(call.get("args")),
            }
        )

    return calls


def _tool_call_id(msg: Any) -> str | None:
    value = getattr(msg, "tool_call_id", None)
    return str(value) if value else None


def _tool_name(msg: Any) -> str | None:
    value = getattr(msg, "name", None)
    return str(value) if value else None


def _preview(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    return text[:limit], True


def _json_safe(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)
