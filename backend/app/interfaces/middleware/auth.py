"""API-key authentication — trivial, defensive.

Reads the expected key from the DI container (wired in ``main.create_app``)
rather than ``get_settings()`` so the integration test suite can plug in a
different key without touching process env.
"""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    settings = request.app.state.container.settings
    if not x_api_key or not hmac.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")
