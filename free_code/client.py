"""API client — connects to Free.ai or BYOK providers."""

from __future__ import annotations

import json
import re
import sys
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from free_code import __version__
from free_code.config import (
    get_api_url,
    get_auth_header,
    load_config,
    PROVIDER_ENDPOINTS,
)
from free_code.models import get_model

DEFAULT_TIMEOUT = 120.0

KEY_URL = "https://free.ai/account/#api-keys"
PRICING_URL = "https://free.ai/pricing/"

# Words in a refusal that mean the account's tokens (not the request rate)
# ran out: "No tokens remaining", "Daily limit reached", a per-tool cap.
_TOKEN_WORDS = re.compile(r"token|credit|limit|cap|pool", re.I)
_TOKEN_CODES = {"insufficient_credits", "cap_hit", "pool_empty", "tokens_reserved"}


def _free_ai_url(url: Any) -> str:
    """`url` if it is a free.ai https link, else ''. Never send a person
    somewhere a response body named unless it is our own site."""
    if not isinstance(url, str):
        return ""
    if re.match(r"^https://(www\.)?free\.ai(/[^\s]*)?$", url.strip()):
        return url.strip()
    return ""


def classify_refusal(status: int, body: str, signed_in: bool) -> Dict[str, str]:
    """What a free.ai refusal means for the person.

    kind: 'signin' (signed out, or the server asks for an account),
    'tokens' (signed in, tokens used up), 'monthly' (API key's monthly
    request limit), 'key' (signed in, key refused), 'rate' (too many
    requests), '' (not a refusal we explain). url: where to get more, the
    server's own upgrade link when the body carries one."""
    data: Any = None
    try:
        data = json.loads(body)
    except Exception:
        data = None
    text, code, upgrade, signup = body or "", "", "", False
    if isinstance(data, dict):
        err = data.get("error")
        parts = [data]
        if isinstance(err, dict):
            parts.insert(0, err)
            text = str(err.get("error") or err.get("message") or "")
        elif isinstance(err, str):
            text = err
        for part in parts:
            code = code or str(part.get("code") or part.get("refusal_code") or "")
            signup = signup or bool(part.get("requires_signup"))
            upgrade = upgrade or _free_ai_url(part.get("upgrade_url"))
            wall = part.get("reserve_wall")
            if isinstance(wall, dict):
                upgrade = upgrade or _free_ai_url(wall.get("upgrade_url"))
    url = upgrade or PRICING_URL
    kind = ""
    if status == 401 or signup:
        kind = "signin"
    elif status in (402, 429):
        if not signed_in:
            kind = "signin"
        elif re.search(r"month", text, re.I):
            kind = "monthly"
        elif status == 429 and code not in _TOKEN_CODES and re.search(r"rate limit|too many", text, re.I):
            kind = "rate"
        elif status == 402 or code in _TOKEN_CODES or _TOKEN_WORDS.search(text):
            kind = "tokens"
        else:
            kind = "rate"
    elif status == 403:
        kind = "key" if signed_in else "signin"
    return {"kind": kind, "url": url}


def api_error_message(provider: str, status: int, body: str, signed_in: bool = False) -> str:
    """Turn an API error into a message that says what to do next."""
    msg = f"API error {status}: {body}"
    if provider != "free.ai":
        return msg
    r = classify_refusal(status, body, signed_in)
    kind, url = r["kind"], r["url"]
    if kind == "signin":
        what = ("The free anonymous limit for today is used up." if status == 429
                else "Free.ai needs a key for this request.")
        msg += f"\n{what} Get a free key (no card) at {KEY_URL}, then run: free-code login"
    elif kind == "tokens":
        msg += (f"\nYour free daily tokens are used up. They refill at 00:00 UTC,"
                f" or get more tokens at {url}")
    elif kind == "monthly":
        msg += f"\nYour API key's monthly request limit is used up. Get a higher limit at {url}"
    elif kind == "key":
        msg += f"\nFree.ai did not accept your key. Run free-code login, or make a new key at {KEY_URL}"
    elif kind == "rate":
        msg += "\nToo many requests at once. Wait a moment and try again."
    return msg


class CoderClient:
    """API client for the Free.ai Coder agent or direct LLM calls."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config = config or load_config()
        self.provider = self.config.get("provider", "free.ai")
        self.model = get_model(self.config)
        self.api_url = get_api_url(self.config)
        self.headers = get_auth_header(self.config)
        self.headers["Content-Type"] = "application/json"
        self.headers["User-Agent"] = f"free-code/{__version__}"

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        system: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Stream a chat completion, yielding parsed events."""
        if self.provider == "anthropic":
            async for event in self._stream_anthropic(messages, system, tools):
                yield event
        else:
            # OpenAI-compatible (Free.ai /v1/chat/completions, OpenAI,
            # OpenRouter, Google via compat)
            async for event in self._stream_openai_compat(messages, system, tools):
                yield event

    def fetch_sponsor_ad(self, install_id: str) -> Optional[Dict[str, str]]:
        """Fetch one first-party sponsor for interactive free.ai sessions.

        This sends only a random install id and the account key needed to
        exclude paying accounts. It never sends prompts, project paths, or
        model output. Every network and response error is treated as no ad.
        """
        if self.provider != "free.ai":
            return None
        try:
            response = httpx.get(
                "https://free.ai/api/v1/code/advertising/slot/",
                params={"install_id": install_id},
                headers=self.headers,
                timeout=2.0,
                follow_redirects=False,
            )
            if response.status_code != 200:
                return None
            payload = response.json()
            ad = payload.get("ad") if isinstance(payload, dict) else None
            if not isinstance(ad, dict):
                return None
            brand = ad.get("brand")
            line = ad.get("line")
            button = ad.get("button_text")
            url = ad.get("click_url")
            if not all(isinstance(x, str) and x.strip() and x.isprintable() for x in (brand, line, button, url)):
                return None
            if not re.fullmatch(r"https://free\.ai/advertise/click/[A-Za-z0-9_.:-]{1,500}/", url):
                return None
            return {"brand": brand[:40], "line": line[:110],
                    "button_text": button[:24], "click_url": url[:700]}
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return None

    async def _stream_openai_compat(
        self,
        messages: List[Dict[str, str]],
        system: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Stream from OpenAI-compatible API (OpenAI, OpenRouter)."""
        all_messages = []
        if system:
            all_messages.append({"role": "system", "content": system})
        all_messages.extend(messages)

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": all_messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools

        try:
            async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
                async with client.stream(
                    "POST",
                    self.api_url,
                    json=payload,
                    headers=self.headers,
                ) as response:
                    if response.status_code != 200:
                        body = await response.aread()
                        yield {
                            "type": "error",
                            "content": api_error_message(self.provider, response.status_code, body.decode(errors="replace"), signed_in=bool(self.headers.get("Authorization"))),
                        }
                        return

                    buffer = ""
                    async for chunk in response.aiter_text():
                        buffer += chunk
                        while "\n" in buffer:
                            line, buffer = buffer.split("\n", 1)
                            line = line.strip()
                            if not line or not line.startswith("data: "):
                                continue
                            data_str = line[6:]
                            if data_str == "[DONE]":
                                yield {"type": "done"}
                                return
                            try:
                                data = json.loads(data_str)
                                if data.get("error"):
                                    yield {"type": "error", "content": str(data["error"])}
                                    return
                                delta = data.get("choices", [{}])[0].get("delta", {})
                                if content := delta.get("content"):
                                    yield {"type": "text", "content": content}
                                if tool_calls := delta.get("tool_calls"):
                                    yield {"type": "tool_calls", "tool_calls": tool_calls}
                            except (json.JSONDecodeError, IndexError, KeyError):
                                pass
                    yield {"type": "error", "content": "Stream ended before completion. Retry the request."}
        except httpx.ConnectError:
            yield {"type": "error", "content": f"Cannot connect to {self.provider} API."}
        except httpx.TimeoutException:
            yield {"type": "error", "content": "Request timed out."}
        except httpx.HTTPError as exc:
            yield {"type": "error", "content": f"Network error talking to {self.provider} API: {exc.__class__.__name__}."}

    async def _stream_anthropic(
        self,
        messages: List[Dict[str, str]],
        system: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Stream from Anthropic Messages API."""
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 8192,
            "stream": True,
        }
        if system:
            payload["system"] = system

        try:
            async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
                async with client.stream(
                    "POST",
                    self.api_url,
                    json=payload,
                    headers=self.headers,
                ) as response:
                    if response.status_code != 200:
                        body = await response.aread()
                        yield {
                            "type": "error",
                            "content": api_error_message(self.provider, response.status_code, body.decode(errors="replace"), signed_in=bool(self.headers.get("Authorization"))),
                        }
                        return

                    buffer = ""
                    async for chunk in response.aiter_text():
                        buffer += chunk
                        while "\n" in buffer:
                            line, buffer = buffer.split("\n", 1)
                            line = line.strip()
                            if not line or not line.startswith("data: "):
                                continue
                            data_str = line[6:]
                            try:
                                data = json.loads(data_str)
                                event_type = data.get("type", "")
                                if event_type == "content_block_delta":
                                    delta = data.get("delta", {})
                                    if text := delta.get("text"):
                                        yield {"type": "text", "content": text}
                                elif event_type == "message_stop":
                                    yield {"type": "done"}
                                    return
                                elif event_type == "error":
                                    yield {"type": "error", "content": str(data)}
                            except json.JSONDecodeError:
                                pass
                    yield {"type": "error", "content": "Stream ended before completion. Retry the request."}
        except httpx.ConnectError:
            yield {"type": "error", "content": "Cannot connect to Anthropic API."}
        except httpx.TimeoutException:
            yield {"type": "error", "content": "Request timed out."}
        except httpx.HTTPError as exc:
            yield {"type": "error", "content": f"Network error talking to Anthropic API: {exc.__class__.__name__}."}

    async def chat_sync(
        self,
        messages: List[Dict[str, str]],
        system: Optional[str] = None,
    ) -> str:
        """Non-streaming chat completion. Returns full text."""
        chunks = []
        async for event in self.chat_stream(messages, system):
            if event.get("type") == "text":
                chunks.append(event.get("content", ""))
            elif event.get("type") == "error":
                return f"Error: {event.get('content', 'Unknown error')}"
        return "".join(chunks)

    # ==========================================================
    # Chat Sync — shared sessions between CLI, web, and mobile
    # ==========================================================

    async def list_sessions(self, limit: int = 20, coder: bool = True) -> List[Dict]:
        """List synced chat sessions from the server."""
        base = self.config.get("sync_url", "https://free.ai/api")
        params = {"limit": limit}
        if coder:
            params["coder"] = "1"
        params["client"] = "cli"
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            resp = await client.get(
                f"{base}/v1/chat/sessions/",
                headers=self.headers,
                params=params,
            )
            if resp.status_code == 200:
                return resp.json().get("sessions", [])
            return []

    async def create_session(self, title: str = "", model: str = "") -> Optional[str]:
        """Create a new synced session. Returns session_id."""
        import os
        base = self.config.get("sync_url", "https://free.ai/api")
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            resp = await client.post(
                f"{base}/v1/chat/sessions/",
                headers=self.headers,
                json={
                    "title": title,
                    "model": model or self.model,
                    "client": "cli",
                    "is_coder": True,
                    "project_path": os.getcwd(),
                },
            )
            if resp.status_code == 200:
                return resp.json().get("session_id")
            return None

    async def get_messages(self, session_id: str, after: str = "") -> List[Dict]:
        """Get messages from a synced session (for loading history)."""
        base = self.config.get("sync_url", "https://free.ai/api")
        params = {}
        if after:
            params["after"] = after
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            resp = await client.get(
                f"{base}/v1/chat/sessions/{session_id}/messages/",
                headers=self.headers,
                params=params,
            )
            if resp.status_code == 200:
                return resp.json().get("messages", [])
            return []

    async def sync_messages(self, session_id: str, messages: List[Dict]) -> bool:
        """Push messages to server for sync. Call after each turn."""
        base = self.config.get("sync_url", "https://free.ai/api")
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            resp = await client.post(
                f"{base}/v1/chat/sessions/{session_id}/messages/",
                headers=self.headers,
                json={"messages": messages},
            )
            return resp.status_code == 200
