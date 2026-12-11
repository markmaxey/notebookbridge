"""Web routers package."""

from notebookbridge.adapters.web.routers.ws import router as ws_router
from notebookbridge.adapters.web.routers.ws import websocket_status

__all__ = ["websocket_status", "ws_router"]
