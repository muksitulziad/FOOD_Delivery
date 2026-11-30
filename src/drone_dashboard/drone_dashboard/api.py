import asyncio
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

ACTIONS = ("start", "abort", "return_home", "reset")


def create_app(backend, static):
    app = FastAPI(title="Delivery station")
    # ament's symlink install links each packaged file back to the source tree.
    # Read the three known assets once, before accepting HTTP connections.
    assets = {
        name: ((static / name).read_bytes(), media_type)
        for name, media_type in (
            ("index.html", "text/html"),
            ("station.css", "text/css"),
            ("station.js", "application/javascript"),
        )
    }

    def asset(name):
        content, media_type = assets[name]
        return Response(content=content, media_type=media_type)

    @app.get("/")
    async def index():
        return asset("index.html")

    @app.api_route("/static/{name}", methods=["GET", "HEAD"])
    async def static_asset(name: str):
        if name not in assets:
            raise HTTPException(404, "Unknown dashboard asset")
        return asset(name)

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
