"""Authenticate requests from the trusted Discord bot runtime."""
import hashlib
import hmac
import time
from collections import OrderedDict

from fastapi import HTTPException, Request, status

from app.utils.config import settings

_REPLAY_WINDOW_SECONDS = 300
_MAX_NONCES = 10000
_seen_nonces: OrderedDict[str, float] = OrderedDict()


async def verify_bot_request(request: Request) -> None:
    secret = settings.bot_api_shared_secret.strip()
    if len(secret) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Bot API authentication is not configured")

    timestamp = request.headers.get("x-bot-timestamp", "")
    nonce = request.headers.get("x-bot-nonce", "")
    supplied = request.headers.get("x-bot-signature", "")
    if not timestamp.isdigit() or not nonce or len(nonce) > 100 or not supplied.startswith("sha256="):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bot authentication")

    now = time.time()
    ts = int(timestamp)
    if abs(now - ts) > _REPLAY_WINDOW_SECONDS:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Expired bot request")

    body = await request.body()
    message = timestamp.encode() + b"." + nonce.encode() + b"." + body
    expected = "sha256=" + hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bot authentication")

    # Bounded replay cache. The signed timestamp also limits replay exposure.
    for key, expires in list(_seen_nonces.items()):
        if expires <= now:
            _seen_nonces.pop(key, None)
        else:
            break
    if nonce in _seen_nonces:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Replayed bot request")
    _seen_nonces[nonce] = now + _REPLAY_WINDOW_SECONDS
    while len(_seen_nonces) > _MAX_NONCES:
        _seen_nonces.popitem(last=False)
