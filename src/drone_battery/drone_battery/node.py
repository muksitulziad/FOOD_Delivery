from time import monotonic

import rclpy
from drone_navigation.navigation import config
from rclpy.node import Node
from sensor_msgs.msg import BatteryState
from std_msgs.msg import Bool

from drone_interfaces.msg import FlightStatus

from .model import Battery


class Monitor(Node):
    def __init__(self):
        super().__init__("simulated_battery")
        self.model = Battery(config())
        self.flight = None
        self.last = self.received = monotonic()
        self.create_subscription(
            FlightStatus, "/drone/flight_status", self.on_flight, 1
        )
        self.power = self.create_publisher(BatteryState, "/drone/battery", 10)
        self.status = self.create_publisher(Bool, "/charging/status", 10)
        self.create_timer(0.2, self.update)

    def on_flight(self, msg):
        self.received = monotonic()
        self.flight = msg

    def update(self):
        now = monotonic()
        flight = (
            self.flight
            if now - self.received < self.model.cfg["telemetry_timeout"]
            else None
        )
        self.model.update(flight, min(now - self.last, 1.0))
        self.last = now
        msg = BatteryState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.percentage = self.model.percent / 100
        msg.present = True
        msg.location = "Simulated pack"
        msg.power_supply_status = (
            msg.POWER_SUPPLY_STATUS_CHARGING
            if self.model.charging
            else msg.POWER_SUPPLY_STATUS_DISCHARGING
            if flight and flight.armed
            else msg.POWER_SUPPLY_STATUS_FULL
            if self.model.percent == 100
            else msg.POWER_SUPPLY_STATUS_NOT_CHARGING
        )
        for field in (
            "voltage",
            "temperature",
            "current",
            "charge",
            "capacity",
            "design_capacity",
        ):
            setattr(msg, field, float("nan"))
        self.power.publish(msg)
        self.status.publish(Bool(data=self.model.charging))


def main():
    rclpy.init()
    node = Monitor()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
