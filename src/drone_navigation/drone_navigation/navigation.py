import math
import os
from pathlib import Path

import yaml


def config():
    path = os.getenv("DELIVERY_CONFIG")
    if not path:
        from ament_index_python.packages import get_package_share_directory

        path = (
            Path(get_package_share_directory("drone_navigation"))
            / "config/delivery.yaml"
        )
    return yaml.safe_load(Path(path).read_text())


def swap_frame(vector):
    """ENU to NED or its inverse."""
    east, north, up = vector
    return north, east, -up


def arrived(position, target, tolerance):
    return math.dist(position, target) <= tolerance


def in_zone(position, center, radius):
    return math.dist(position[:2], center) <= radius


def step_toward(start, end, distance):
    length = math.dist(start, end)
    ratio = min(1, distance / length) if length else 0
    return tuple(a + ratio * (b - a) for a, b in zip(start, end))


def inside_fence(position, cfg):
    east, north, up = position
    limit = cfg["world_size"] / 2 - 2
    return abs(east) <= limit and abs(north) <= limit and -1.5 <= up <= cfg["ceiling"]


def attitude_enu(roll, pitch, heading):
    """PX4 FRD-in-NED Euler angles to FLU-in-ENU quaternion (x,y,z,w)."""
    r, p, y = roll / 2, -pitch / 2, (math.pi / 2 - heading) / 2
    cr, cp, cy = map(math.cos, (r, p, y))
    sr, sp, sy = map(math.sin, (r, p, y))
    return (
        sr * cp * cy - cr * sp * sy,
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
        cr * cp * cy + sr * sp * sy,
    )
