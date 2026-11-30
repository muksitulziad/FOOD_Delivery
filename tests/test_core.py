import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for pkg in (ROOT / "src").iterdir():
    sys.path.insert(0, str(pkg))
os.environ["DELIVERY_CONFIG"] = str(ROOT / "src/drone_navigation/config/delivery.yaml")

from drone_battery.model import Battery
from drone_mission.engine import POPUP, STATES, Flight, Mission
from drone_navigation.navigation import (
    arrived,
    config,
    inside_fence,
    step_toward,
    swap_frame,
)


class MissionTests(unittest.TestCase):
    def setUp(self):
        self.cfg = config()
        self.m = Mission(self.cfg)
        self.f = Flight(connected=True, healthy=True, landed=True)
        self.b = Battery(self.cfg)

    def test_ack_and_telemetry_gates(self):
        self.assertTrue(self.m.request("start", self.f, 90, 0)[0])
        self.assertFalse(self.m.request("start", self.f, 90, 0)[0])
        self.m.tick(self.f, 90, False, 1)
        self.m.tick(self.f, 90, False, 2)
        self.f.armed = self.f.offboard = True
        self.m.tick(self.f, 90, False, 3)
        self.assertEqual(self.m.state, "ARMING")
        self.f.accepted = self.m.key
        self.m.tick(self.f, 90, False, 4)
        self.assertEqual(self.m.state, "TAKEOFF")

    def test_delivery_with_scripted_telemetry(self):
        m, f, b = self.m, self.f, self.b
        m.request("start", f, 100, 0)
        history = ["IDLE", m.state]
        notifications = []
        for i in range(4000):
            m.tick(f, b.percent, b.charging, i / 10)
            if m.state != history[-1]:
                history.append(m.state)
            if m.notification and m.notification not in notifications:
                notifications.append(m.notification)
            if m.action == "enable":
                f.armed = f.offboard = True
                f.accepted = m.key
            elif m.action == "move":
                f.landed = False
                f.position = step_toward(f.position, m.target, 0.3)
            elif m.action == "land":
                f.offboard = False
                f.accepted = m.key
                f.position = step_toward(f.position, (*f.position[:2], 0.0), 0.3)
                f.landed = f.position[2] == 0
            elif m.action == "ground_disarm" and f.landed:
                f.armed = False
                f.accepted = m.key
            b.update(f, 0.1)
            if m.state == "MISSION_COMPLETED":
                break
        self.assertEqual(history, STATES)
        self.assertEqual(notifications, [POPUP, "Simulated battery fully charged."])
        self.assertEqual((m.deliveries, m.package, b.percent), (1, "delivered", 100))

    def test_battery_interlocks(self):
        b, f = self.b, self.f
        f.armed = True
        b.update(f, 5)
        self.assertAlmostEqual(b.percent, 100 - self.cfg["discharge_per_second"] * 5)
        for connected, landed, armed, pos in [
            (False, True, False, (0, 0, 0)),
            (True, False, False, (0, 0, 0)),
            (True, True, True, (0, 0, 0)),
            (True, True, False, (30, 0, 0)),
        ]:
            f.connected, f.landed, f.armed, f.position = connected, landed, armed, pos
            b.update(f, 0.1)
            self.assertFalse(b.charging)
        f.position = (0, 0, 0)
        b.update(f, 10)
        self.assertTrue(b.charging)
        self.assertEqual(b.percent, 100.0)

    def test_recovery_and_stale_telemetry(self):
        m, f = self.m, self.f
        m.enter("NAVIGATE_TO_CUSTOMER", 0)
        f.armed, f.landed, f.offboard = True, False, True
        f.position = (30, 12, 12)
        m.tick(f, 24, False, 1)
        self.assertEqual(m.state, "RECOVERY_CLIMB")
        m.tick(f, 24, False, 2)
        self.assertEqual(m.state, "RETURN_TO_HOME")
        f.connected = False
        m.tick(f, 24, False, 3)
        self.assertEqual((m.state, m.action), ("SAFE_LAND", "land"))
        self.assertFalse(m.request("reset", f, 24, 4)[0])

    def test_timeout_geofence_and_critical_power(self):
        for pos, now, power in [
            ((60, 0, 5), 1, 80),
            ((0, 0, 5), 400, 80),
            ((0, 0, 5), 1, 8),
        ]:
            self.f.position = pos
            self.m.enter("TAKEOFF", 0)
            self.m.tick(self.f, power, False, now)
            self.assertEqual(self.m.state, "SAFE_LAND")
        self.assertFalse(inside_fence((0, 0, 30), self.cfg))

    def test_navigation(self):
        self.assertEqual(swap_frame((4, 9, 12)), (9, 4, -12))
        self.assertEqual(swap_frame(swap_frame((4, 9, 12))), (4, 9, 12))
        self.assertTrue(arrived((0, 0, 0), (0, 0, 0.5), 0.5))
        self.assertFalse(arrived((0, 0, 0), (0, 0, 0.51), 0.5))

    def test_home_touchdown_at_battery_thresholds(self):
        for power in (self.cfg["low_percent"], self.cfg["critical_percent"]):
            with self.subTest(power=power):
                m, f = (
                    Mission(self.cfg),
                    Flight(connected=True, healthy=True, landed=True, armed=True),
                )
                m.package = "delivered"
                m.enter("LAND_AT_CHARGING_PAD", 0)
                m.command("land")
                f.accepted = m.key
                m.tick(f, power, False, 1)
                self.assertEqual(m.state, "DISARM")
                f.armed = False
                m.tick(f, power, False, 2)
                self.assertEqual(m.deliveries, 0)
                m.tick(f, power, True, 3)
                self.assertEqual(
                    (m.state, m.deliveries, m.notification), ("CHARGING", 1, POPUP)
                )

    def test_touchdown_outside_zone(self):
        self.m.enter("LAND_AT_RESTAURANT", 1)
        self.m.tick(self.f, 80, False, 1)
        self.f.accepted = self.m.key
        self.m.tick(self.f, 80, False, 2)
        self.assertEqual(self.m.state, "SAFE_LAND")
        self.assertEqual(self.m.package, "waiting")
