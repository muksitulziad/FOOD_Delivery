import asyncio
import math
from collections import deque
from pathlib import Path
from time import monotonic

import rclpy
import uvicorn
from ament_index_python.packages import get_package_share_directory
from drone_navigation.navigation import config
from rclpy.node import Node
from sensor_msgs.msg import BatteryState
from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger

from drone_interfaces.msg import FlightStatus, Mission

from .api import ACTIONS, create_app


class Station(Node):
    def __init__(self):
        super().__init__("delivery_dashboard")
        self.cfg = config()
        self.records = {}
        self.logs = deque(maxlen=100)
        for name, kind, topic in (
            ("flight", FlightStatus, "/drone/flight_status"),
            ("mission", Mission, "/mission/state"),
            ("battery", BatteryState, "/drone/battery"),
            ("charge", Bool, "/charging/status"),
        ):

            def receive(msg, key=name):
                self.records[key] = (monotonic(), msg)

            self.create_subscription(kind, topic, receive, 1)
        self.create_subscription(
            String, "/mission/events", lambda m: self.logs.append(m.data), 100
        )
        self.service_clients = {
            a: self.create_client(Trigger, "/mission/" + a) for a in ACTIONS
        }

    def latest(self, key):
        stamp, msg = self.records.get(key, (-math.inf, None))
        return msg if monotonic() - stamp < self.cfg["telemetry_timeout"] else None

    def snapshot(self):
        f, m, b, c = (
            self.latest(k) for k in ("flight", "mission", "battery", "charge")
        )
        connected = bool(f and f.connected)
        return {
            "connected": connected,
            "healthy": bool(connected and f.healthy),
            "landed": f.landed if connected else None,
            "armed": f.armed if connected else None,
            "position": list(f.position) if connected else None,
            "altitude": f.position[2] if connected else None,
            "speed": math.hypot(*f.velocity) if connected else None,
            "battery": 100 * b.percentage if b else None,
            "state": m.state if m else None,
            "progress": m.progress if m else None,
            "package": m.package_state if m else None,
            "deliveries": m.deliveries if m else None,
            "charging": c.data if c else None,
            "logs": list(self.logs),
            "zones": {k: self.cfg[k] for k in ("home", "restaurant", "customer")},
            "world_size": self.cfg["world_size"],
            "notification": {"id": m.notification_id, "text": m.notification}
            if m and m.notification
            else None,
        }

    async def command(self, action):
        client = self.service_clients[action]
        if not client.service_is_ready():
            return False, "Mission service offline"
        future = client.call_async(Trigger.Request())
        deadline = monotonic() + 3
        while not future.done() and monotonic() < deadline:
            await asyncio.sleep(0.02)
        if not future.done():
            client.remove_pending_request(future)
            return (
                False,
                "Acknowledgement timed out. Check mission state before retrying.",
            )
        response = future.result()
        return response.success, response.message


async def serve(node):
    static = Path(get_package_share_directory("drone_dashboard")) / "static"
    app = create_app(node, static)
    server = uvicorn.Server(
        uvicorn.Config(
            app, host=node.cfg["dashboard_host"], port=node.cfg["dashboard_port"]
        )
    )
    task = asyncio.create_task(server.serve())
    try:
        while rclpy.ok() and not task.done():
            for _ in range(8):
                rclpy.spin_once(node, timeout_sec=0)
            await asyncio.sleep(0.01)
    finally:
        server.should_exit = True
        await task


def main():
    rclpy.init()
    node = Station()
    try:
        asyncio.run(serve(node))
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
