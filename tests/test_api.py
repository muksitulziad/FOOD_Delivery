import asyncio
import json
import sys
import tempfile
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
        body_received = False

        async def receive():
            nonlocal body_received
            if body_received:
                await asyncio.Future()
            body_received = True
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(msg):
            result.append(msg)

        await self.app(
            {
                "type": "http",
                "asgi": {"version": "3.0", "spec_version": "2.4"},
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

    async def test_dashboard_files(self):
        for url, name in (
            ("/", "index.html"),
            ("/static/station.css", "station.css"),
            ("/static/station.js", "station.js"),
        ):
            with self.subTest(url=url):
                code, body = await self.request("GET", url)
                self.assertEqual(code, 200)
                self.assertEqual(body, (PACKAGE / "static" / name).read_bytes())

    async def test_dashboard_files_in_symlink_install(self):
        with tempfile.TemporaryDirectory() as directory:
            installed = Path(directory)
            for source in (PACKAGE / "static").iterdir():
                try:
                    (installed / source.name).symlink_to(source)
                except PermissionError:
                    self.skipTest("Creating file symlinks requires OS permission")
                except OSError as exc:
                    if getattr(exc, "winerror", None) == 1314:
                        self.skipTest("Creating file symlinks requires OS permission")
                    raise
            self.app = create_app(Backend(), installed)
            await self.test_dashboard_files()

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
