import asyncio
import json
import sys
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src/drone_dashboard"
sys.path.insert(0, str(PACKAGE))
from drone_dashboard.api import create_app


class Backend:
    def snapshot(self):
        return {"connected": False, "battery": None}

    async def command(self, action):
        return (
            (True, "PRE_FLIGHT_CHECK") if action == "start" else (False, "Unavailable")
        )


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = create_app(Backend(), PACKAGE / "static")

    async def request(self, method, path, headers=()):
        result = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(msg):
            result.append(msg)

        await self.app(
            {
                "type": "http",
                "method": method,
                "path": path,
                "scheme": "http",
                "http_version": "1.1",
                "query_string": b"",
                "headers": list(headers),
                "root_path": "",
            },
            receive,
            send,
        )
        return result[0]["status"], b"".join(m.get("body", b"") for m in result[1:])

    async def test_status_and_commands(self):
        code, body = await self.request("GET", "/api/status")
        self.assertEqual(
            (code, json.loads(body)), (200, {"connected": False, "battery": None})
        )
        for action, expected in (("start", 200), ("abort", 409), ("unknown", 404)):
            self.assertEqual(
                (await self.request("POST", "/api/" + action))[0], expected
            )
        self.assertEqual(
            (
                await self.request(
                    "POST", "/api/start", [(b"origin", b"http://elsewhere")]
                )
            )[0],
            403,
        )

    async def test_websocket_snapshot(self):
        messages = []

        async def receive():
            return {"type": "websocket.connect"}

        async def send(msg):
            messages.append(msg)
            if msg["type"] == "websocket.send":
                raise asyncio.CancelledError()

        with self.assertRaises(asyncio.CancelledError):
            await self.app(
                {
                    "type": "websocket",
                    "path": "/ws",
                    "headers": [],
                    "query_string": b"",
                },
                receive,
                send,
            )
        self.assertEqual(messages[0]["type"], "websocket.accept")
        self.assertEqual(json.loads(messages[1]["text"]), Backend().snapshot())
