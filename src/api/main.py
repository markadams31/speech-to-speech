import logging
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette import status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import Response

from api.config import Settings, get_settings
from api.voice_live_relay import relay_browser_to_voice_live

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

WEB_DIR = Path(__file__).resolve().parent / "web"

limiter = Limiter(key_func=get_remote_address, default_limits=[])
app = FastAPI(title="speech-to-speech", version="0.1.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


def _http_rate_limit() -> str:
    return get_settings().http_rate_limit


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "microphone=(self)")
        return response


app.add_middleware(SecurityHeadersMiddleware)

_cors_origins = [
    o.strip() for o in (get_settings().cors_allow_origins or "").split(",") if o.strip()
]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "HEAD", "OPTIONS"],
        allow_headers=["*"],
    )

app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def ready(settings: Settings = Depends(get_settings)) -> JSONResponse:
    missing: list[str] = []
    if not settings.voice_live_ws_endpoint:
        missing.append("VOICE_LIVE_WS_ENDPOINT")
    if not settings.foundry_api_key:
        missing.append("FOUNDRY_API_KEY")

    if missing:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "missing": missing},
        )

    return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready"})


@app.get("/config")
@limiter.limit(_http_rate_limit)
def public_config(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    return JSONResponse(
        content={
            "voiceLiveModel": settings.voice_live_model,
            "voiceLiveConfigured": bool(
                settings.voice_live_ws_endpoint and settings.foundry_api_key
            ),
        }
    )


@app.get("/")
@limiter.limit(_http_rate_limit)
async def index(request: Request) -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    # Browsers request this automatically; returning 204 avoids noisy 404s in logs.
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.websocket("/ws/voice-live")
async def voice_live_ws(
    websocket: WebSocket,
    settings: Settings = Depends(get_settings),
) -> None:
    await relay_browser_to_voice_live(websocket, settings)


def main() -> None:
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("api.main:app", host="0.0.0.0", port=port, reload=False)


if __name__ == "__main__":
    main()
