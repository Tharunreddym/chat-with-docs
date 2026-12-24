"""What the endpoints share: services, the visitor's workspace and limits."""

import re
import secrets
import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

from app.services.documents import DocumentService

COOKIE = "workspace"
ONE_YEAR = 365 * 24 * 3600


def get_documents(request: Request) -> DocumentService:
    return request.app.state.documents


def get_workspace(request: Request, response: Response) -> str:
    """Every browser gets its own private set of documents. The random cookie is the only key to it."""
    workspace = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[0-9a-f]{32}", workspace):
        workspace = secrets.token_hex(16)
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(COOKIE, workspace, max_age=ONE_YEAR, httponly=True, samesite="lax", secure=secure)
    return workspace


class RateLimit:
    def __init__(self, count: int, seconds: int):
        self.count, self.seconds = count, seconds
        self.seen: dict[str, deque[float]] = defaultdict(deque)

    def check(self, request: Request) -> None:
        # Counted per address, because a new cookie is free.
        address = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        now, times = time.monotonic(), self.seen[address or (request.client.host if request.client else "")]
        while times and times[0] <= now - self.seconds:
            times.popleft()
        if len(times) >= self.count:
            wait = int(self.seconds - (now - times[0])) + 1
            raise HTTPException(429, f"Too many requests. Try again in {wait} seconds.", {"Retry-After": str(wait)})
        times.append(now)
        if len(self.seen) > 10_000:
            self.seen = defaultdict(deque, {k: v for k, v in self.seen.items() if v and v[-1] > now - self.seconds})


Documents = Annotated[DocumentService, Depends(get_documents)]
Workspace = Annotated[str, Depends(get_workspace)]
