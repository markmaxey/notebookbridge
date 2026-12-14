# Web Routers (`adapters/web/routers/`)

[FastAPI](https://fastapi.tiangolo.com) router modules powering real-time telemetry and WebSocket progress streams.

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Routers package marker |
| [metrics.py](metrics.py) | System metrics REST/WS endpoint router |
| [ws.py](ws.py) | WebSockets event-stream router connected to `HardenedEventHub` |
