from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import websockets
import websockets.exceptions
from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

from api.config import Settings

logger = logging.getLogger(__name__)


def _origin_allowed(origin: str | None, settings: Settings) -> bool:
    if not origin:
        return False

    explicit = [o.rstrip("/") for o in settings.allowed_websocket_origins]
    if explicit:
        return origin.rstrip("/") in set(explicit)

    # If not explicitly configured, allow the app's own public URL (typical Azure setup).
    if settings.public_web_url:
        return origin.rstrip("/") == settings.public_web_url.rstrip("/")

    # Local/dev convenience: common localhost origins.
    if settings.environment.lower() in {"local", "dev", "development"}:
        return origin.rstrip("/") in {
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        }

    return False


def build_voice_live_http_url(settings: Settings) -> str:
    """
    Build the upstream Voice Live URL without embedding secrets in the query string.

    Authentication should be provided via the `api-key` WebSocket handshake header.
    """

    base = settings.voice_live_ws_endpoint or ""
    parts = urlsplit(base)
    if parts.scheme not in {"ws", "wss"}:
        raise ValueError(f"Unsupported Voice Live URL scheme: {parts.scheme!r}")
    if not parts.netloc:
        raise ValueError("Voice Live URL is missing a host/netloc")

    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.pop("api-key", None)
    query["model"] = settings.voice_live_model
    new_query = urlencode(query)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


async def _client_status(client: WebSocket, detail: str) -> None:
    await client.send_text(json.dumps({"type": "client.status", "detail": detail}))


def build_voice_live_session_update(settings: Settings) -> dict[str, Any]:
    """Build the Voice Live `session.update` payload.

    `instructions` come from settings (env: VOICE_LIVE_INSTRUCTIONS).
    """
    return {
        "type": "session.update",
        "session": {
            "modalities": ["text", "audio"],
            "instructions": settings.voice_live_instructions,
            "input_audio_format": "pcm16",
            "output_audio_format": "pcm16",
            "input_audio_sampling_rate": 24000,
            "turn_detection": {"type": "server_vad"},
            # Azure Voice Live: neural voice for audio output (standard tier works in most regions).
            "voice": {"name": "en-US-AvaNeural", "type": "azure-standard"},
        },
    }


async def relay_browser_to_voice_live(client: WebSocket, settings: Settings) -> None:
    await client.accept()
    await _client_status(client, "Browser WebSocket accepted; checking configuration…")
    if not settings.voice_live_ws_endpoint or not settings.foundry_api_key:
        await client.send_text(
            json.dumps(
                {
                    "type": "client.error",
                    "message": "Voice Live not configured (endpoint and API key required).",
                }
            )
        )
        await client.close(code=1011)
        return

    endpoint = settings.voice_live_ws_endpoint
    if "YOUR-FOUNDRY-NAME" in endpoint:
        await client.send_text(
            json.dumps(
                {
                    "type": "client.error",
                    "message": (
                        "VOICE_LIVE_WS_ENDPOINT still contains the placeholder host "
                        "'YOUR-FOUNDRY-NAME'. Replace it with the value from "
                        "`terraform output voice_live_ws_endpoint` (or your account's "
                        "Voice Live base URL)."
                    ),
                }
            )
        )
        await client.close(code=1011)
        return

    origin = client.headers.get("origin")
    if not _origin_allowed(origin, settings):
        await client.send_text(
            json.dumps(
                {
                    "type": "client.error",
                    "message": (
                        "WebSocket Origin not allowed. Configure ALLOWED_WEBSOCKET_ORIGINS "
                        "(comma-separated) or PUBLIC_WEB_URL to match your deployed site URL."
                    ),
                }
            )
        )
        await client.close(code=1008)
        return

    try:
        url = build_voice_live_http_url(settings)
    except ValueError as exc:
        await client.send_text(json.dumps({"type": "client.error", "message": str(exc)}))
        await client.close(code=1007)
        return

    connect_kwargs: dict[str, Any] = {
        "max_size": None,
        "open_timeout": 20,
        "ping_interval": 20,
        "ping_timeout": 20,
        "additional_headers": {
            "api-key": settings.foundry_api_key or "",
            "User-Agent": "speech-to-speech/0.1.0 (voice-live-relay)",
        },
    }

    try:
        await _client_status(client, "Connecting to Voice Live upstream…")
        async with websockets.connect(url, **connect_kwargs) as vl:
            parts = urlsplit(url)
            logger.info("Voice Live upstream WebSocket connected (host=%s)", parts.hostname)
            await _client_status(client, "Upstream connected; sending session.update…")
            await vl.send(json.dumps(build_voice_live_session_update(settings)))
            await _client_status(client, "session.update sent — speak; log shows VAD events.")

            async def pump_voice_live_to_browser() -> None:
                async for raw in vl:
                    if isinstance(raw, str):
                        await client.send_text(raw)
                    elif isinstance(raw, (bytes, bytearray)):
                        await client.send_bytes(raw)

            async def pump_browser_to_voice_live() -> None:
                while True:
                    msg = await client.receive()
                    if msg["type"] == "websocket.disconnect":
                        return
                    data = msg.get("bytes")
                    if data:
                        payload = json.dumps(
                            {
                                "type": "input_audio_buffer.append",
                                "audio": base64.b64encode(data).decode("ascii"),
                            }
                        )
                        await vl.send(payload)

            up = asyncio.create_task(pump_voice_live_to_browser())
            down = asyncio.create_task(pump_browser_to_voice_live())
            done, pending = await asyncio.wait(
                {up, down},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
            for t in done:
                if t.cancelled():
                    continue
                exc = t.exception()
                if exc:
                    if isinstance(exc, websockets.exceptions.ConnectionClosed):
                        logger.warning(
                            "Voice Live relay ended: code=%s reason=%s",
                            exc.code,
                            exc.reason,
                        )
                    else:
                        logger.error("Voice Live relay task failed", exc_info=exc)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.exception("Voice Live relay error")
        try:
            await client.send_text(json.dumps({"type": "client.error", "message": str(exc)}))
        except Exception:
            pass
    finally:
        try:
            await client.close()
        except Exception:
            pass
