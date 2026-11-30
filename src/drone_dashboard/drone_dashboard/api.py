import asyncio
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ACTIONS = ("start", "abort", "return_home", "reset")


def create_app(backend, static):
    app = FastAPI(title="Delivery station")
    app.mount("/static", StaticFiles(directory=str(static)), name="static")

    @app.get("/")
    async def index():
        return FileResponse(str(static / "index.html"))

    @app.get("/api/status")
    async def status():
        return backend.snapshot()

    @app.post("/api/{action}")
    async def command(action: str, request: Request):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(403, "Cross-origin commands are disabled")
        if action not in ACTIONS:
            raise HTTPException(404, "Unknown mission command")
        ok, message = await backend.command(action)
        if not ok:
            raise HTTPException(409, message)
        return {"message": message}

    @app.websocket("/ws")
    async def telemetry(ws: WebSocket):
        await ws.accept()
        try:
            while True:
                await ws.send_json(backend.snapshot())
                await asyncio.sleep(0.2)
        except WebSocketDisconnect:
            pass

    return app
