import os
from pathlib import Path
from time import monotonic

import rclpy
from drone_navigation.navigation import config
from rclpy.node import Node
from sensor_msgs.msg import BatteryState
from std_msgs.msg import Bool, Float32, String
from std_srvs.srv import Trigger

from drone_interfaces.msg import FlightStatus, Guidance
from drone_interfaces.msg import Mission as MissionMsg

from .engine import Flight, Mission


class Manager(Node):
    def __init__(self):
        super().__init__("delivery_mission")
        self.engine = Mission(config())
        self.flight = Flight()
        self.power = -1.0
        self.charging = False
        self.flight_time = self.battery_time = self.charging_time = float("-inf")
        self.create_subscription(
            FlightStatus, "/drone/flight_status", self.on_flight, 1
        )
        self.create_subscription(BatteryState, "/drone/battery", self.on_battery, 1)
        self.create_subscription(Bool, "/charging/status", self.on_charging, 1)
        self.guide = self.create_publisher(Guidance, "/simulation/guidance", 1)
        self.states = self.create_publisher(MissionMsg, "/mission/state", 10)
        self.progress = self.create_publisher(Float32, "/mission/progress", 10)
        self.events = self.create_publisher(String, "/mission/events", 100)
        for action in ("start", "abort", "return_home", "reset"):
            self.create_service(Trigger, "/mission/" + action, self.handler(action))
        self.create_timer(0.1, self.tick)

    def on_flight(self, msg):
        self.flight = Flight(
            **{k: getattr(msg, k) for k in Flight.__dataclass_fields__}
        )
        self.flight_time = monotonic()

    def on_battery(self, msg):
        self.power = msg.percentage * 100
        self.battery_time = monotonic()

    def on_charging(self, msg):
        self.charging = msg.data
        self.charging_time = monotonic()

    def expire(self, now):
        timeout = self.engine.cfg["telemetry_timeout"]
        if now - self.flight_time > timeout:
            self.flight.connected = False
        if now - self.battery_time > timeout:
            self.power = -1.0
        if now - self.charging_time > timeout:
            self.charging = False

    def handler(self, action):
        def handle(request, response):
            now = monotonic()
            self.expire(now)
            response.success, response.message = self.engine.request(
                action, self.flight, self.power, now
            )
            if response.success and action == "reset":
                Path(os.environ["DELIVERY_RESET_FILE"]).touch()
            return response

        return handle

    def tick(self):
        now = monotonic()
        self.expire(now)
        e = self.engine
        e.tick(self.flight, self.power, self.charging, now)
        self.guide.publish(
            Guidance(key=e.key, action=e.action, target=list(map(float, e.target)))
        )
        self.states.publish(
            MissionMsg(
                state=e.state,
                package_state=e.package,
                deliveries=e.deliveries,
                progress=e.progress,
                notification=e.notification,
                notification_id=e.notification_id,
            )
        )
        self.progress.publish(Float32(data=e.progress))
        for entry in e.events:
            self.events.publish(String(data=entry))
        e.events.clear()


def main():
    rclpy.init()
    node = Manager()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
