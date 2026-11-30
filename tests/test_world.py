"""Validate continuous clearance for the shipped district without a simulator."""

import math
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "drone_simulation"
WORLD = ET.parse(PACKAGE / "worlds" / "district.sdf").find("world")
MARGIN = 3.0


def numbers(text):
    return tuple(float(value) for value in text.split())


def separated(triangle, rectangle):
    """Separating-axis test for a convex triangle and an axis-aligned box."""
    axes = [(1, 0), (0, 1)]
    for first, last in zip(triangle, triangle[1:] + triangle[:1]):
        axes.append((last[1] - first[1], first[0] - last[0]))
    for nx, ny in axes:
        path = [x * nx + y * ny for x, y in triangle]
        building = [x * nx + y * ny for x, y in rectangle]
        if max(path) < min(building) or max(building) < min(path):
            return True
    return False


class DistrictTests(unittest.TestCase):
    def test_airspace_including_all_early_returns(self):
        positions = {
            include.findtext("name"): numbers(include.findtext("pose"))[:2]
            for include in WORLD.findall("include")
        }
        triangle = [
            positions[key] for key in ("home", "restaurant_zone", "customer_zone")
        ]
        self.assertEqual(triangle, [(0, 0), (30, 0), (30, 30)])
        # Any direct return from either outbound leg lies inside the triangle.
        # Project every above-ground obstacle to XY for clearance at all altitudes.
        for include in WORLD.findall("include"):
            uri = include.findtext("uri").removeprefix("model://")
            directory = PACKAGE / "models" / uri
            sdf_name = ET.parse(directory / "model.config").findtext("sdf")
            model = ET.parse(directory / sdf_name).find("model")
            ox, oy, _, roll, pitch, yaw = numbers(include.findtext("pose"))
            self.assertEqual((roll, pitch, yaw), (0, 0, 0))
            for link in model.findall("link"):
                self.assertIsNone(
                    link.find("pose"), "Clearance check expects unshifted links"
                )
                for collision in link.findall("collision"):
                    x, y, _, roll, pitch, yaw = numbers(collision.findtext("pose"))
                    self.assertEqual((roll, pitch, yaw), (0, 0, 0))
                    size = collision.findtext("geometry/box/size")
                    if size is None:
                        radius = float(collision.findtext("geometry/cylinder/radius"))
                        rx = ry = radius
                    else:
                        width, depth, _ = numbers(size)
                        rx, ry = width / 2, depth / 2
                    corners = [
                        (ox + x + dx * (rx + MARGIN), oy + y + dy * (ry + MARGIN))
                        for dx, dy in ((1, 1), (1, -1), (-1, -1), (-1, 1))
                    ]
                    with self.subTest(
                        model=include.findtext("name"), shape=collision.get("name")
                    ):
                        self.assertTrue(separated(triangle, corners))

    def test_world_systems_and_physics(self):
        names = {item.get("name").split("::")[-1] for item in WORLD.findall("plugin")}
        required = {
            "Physics",
            "SceneBroadcaster",
            "UserCommands",
            "Contact",
            "Imu",
            "AirPressure",
            "NavSat",
            "Magnetometer",
        }
        self.assertTrue(required.issubset(names))
        timestep = float(WORLD.findtext("physics/max_step_size"))
        rate = float(WORLD.findtext("physics/real_time_update_rate"))
        self.assertTrue(math.isclose(timestep * rate, 1.0))
        self.assertEqual(
            WORLD.findtext("spherical_coordinates/world_frame_orientation"), "ENU"
        )

    def test_ground_and_paint(self):
        ground = WORLD.find("model[@name='ground']/link/collision")
        self.assertEqual(numbers(ground.findtext("geometry/box/size")), (100, 100, 0.2))
        self.assertEqual(numbers(ground.findtext("pose"))[2], -0.1)
        for child in WORLD.findall("model"):
            if child.get("name") != "ground":
                self.assertFalse(child.findall(".//collision"))
        for name in ("home_pad", "pickup_pad", "delivery_pad"):
            pad = ET.parse(PACKAGE / "models" / name / "model.sdf")
            self.assertFalse(pad.findall(".//collision"))
            self.assertTrue(pad.findall(".//visual"))
