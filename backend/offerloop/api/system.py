"""The window's heartbeat and the Quit button."""

from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api", tags=["system"])


class SystemStatus(BaseModel):
    can_quit: bool  # False in dev mode: there the terminal stops the backend


@router.post("/heartbeat")
def heartbeat(request: Request) -> SystemStatus:
    lifecycle = request.app.state.lifecycle
    lifecycle.beat()
    return SystemStatus(can_quit=lifecycle.can_quit)


@router.post("/system/quit")
def quit_app(request: Request) -> dict:
    lifecycle = request.app.state.lifecycle
    if not lifecycle.can_quit:
        raise HTTPException(409, "Offerloop is running in developer mode. Stop it with Ctrl+C in the terminal.")
    # Stop a moment later, so this reply still reaches the window.
    threading.Timer(0.5, lifecycle.quit).start()
    return {"ok": True}
