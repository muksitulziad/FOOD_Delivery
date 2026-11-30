"""Own one local Gazebo/PX4 session. A grounded reset rebuilds all processes."""

import math
import os
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Event

import yaml

stop = Event()


def offset_xy(element):
    pose = element.find("pose")
    if pose is None:
        return 0.0, 0.0
    x, y, _, roll, pitch, yaw = map(float, pose.text.split())
    if pose.attrib or any((roll, pitch, yaw)):
        raise ValueError(
            "District clearance requires unrotated, parent-relative geometry"
        )
    return x, y


def check_district_route(world, models, cfg):
    """Project the shipped district's primitive collision shapes onto the route plane."""
    triangle = [cfg[key] for key in ("home", "restaurant", "customer")]
    limit = cfg["world_size"] / 2 - 2  # same horizontal boundary as inside_fence
    if any(not math.isfinite(v) or abs(v) > limit for point in triangle for v in point):
        raise ValueError("Delivery station outside the district geofence")
    axes = [(1, 0), (0, 1)]
    for a, b in zip(triangle, triangle[1:] + triangle[:1]):
        axes.append((a[1] - b[1], b[0] - a[0]))
    objects = [
        (m, (0, 0), m.get("name"))
        for m in world.findall("model")
        if m.get("name") != "ground"
    ]
    for item in world.findall("include"):
        directory = models / item.findtext("uri").removeprefix("model://")
        filename = ET.parse(directory / "model.config").findtext("sdf")
        model = ET.parse(directory / filename).find("model")
        objects.append((model, offset_xy(item), item.findtext("name")))
    for model, (ox, oy), name in objects:
        if model.find("model") is not None or model.find("include") is not None:
            raise ValueError(
                f"Nested district obstacle requires a clearance model: {name}"
            )
        mx, my = offset_xy(model)
        for link in model.findall("link"):
            lx, ly = offset_xy(link)
            for shape in link.findall("collision"):
                sx, sy = offset_xy(shape)
                x, y = ox + mx + lx + sx, oy + my + ly + sy
                size = shape.findtext("geometry/box/size")
                radius = shape.findtext("geometry/cylinder/radius")
                if size is not None:
                    width, depth, _ = map(float, size.split())
                    rx, ry = width / 2, depth / 2
                elif radius is not None:
                    rx = ry = float(radius)
                else:
                    raise ValueError(f"Unsupported district collision shape: {name}")
                for nx, ny in axes:
                    projection = [px * nx + py * ny for px, py in triangle]
                    center = nx * x + ny * y
                    half = abs(nx) * (rx + 3) + abs(ny) * (ry + 3)
                    if (
                        max(projection) < center - half
                        or min(projection) > center + half
                    ):
                        break
                else:
                    raise ValueError(f"Delivery route violates 3 m clearance at {name}")


def prepare_world(source, dest, cfg):
    tree = ET.parse(source)
    world = tree.find("world")
    if world.get("name") != cfg["world"]:
        raise ValueError("Gazebo world name must match the configured world")
    size, rate = cfg["world_size"], cfg["update_rate"]
    if size < 100 or rate <= 0 or not 0 < cfg["flight_altitude"] < cfg["ceiling"]:
        raise ValueError("Check world footprint, physics rate and flight altitude")
    world.find("physics/max_step_size").text = str(1 / rate)
    world.find("physics/real_time_update_rate").text = str(rate)
    for box in world.findall("model[@name='ground']//box/size"):
        box.text = f"{size} {size} 0.2"
    zones = {
        "home": "home",
        "restaurant_zone": "restaurant",
        "customer_zone": "customer",
    }
    for include in world.findall("include"):
        key = zones.get(include.findtext("name"))
        if key:
            x, y = cfg[key]
            include.find("pose").text = f"{x} {y} 0 0 0 0"
    if cfg["world"] == "district":
        check_district_route(world, source.parent.parent / "models", cfg)
    tree.write(dest, encoding="utf-8", xml_declaration=True)


def terminate(children):
    for child in reversed(children):
        try:
            os.killpg(child.pid, signal.SIGINT)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 4
    for child in children:
        try:
            child.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            pass
    for child in children:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()


def wait_for_model(name, env, children):
    deadline = time.monotonic() + 60
    while not stop.is_set() and time.monotonic() < deadline:
        for child in children:
            if child.poll() is not None:
                raise RuntimeError(f"{child.args[0]} exited before {name} spawned")
        try:
            result = subprocess.run(
                ["gz", "model", "--list"],
                env=env,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except subprocess.TimeoutExpired:
            continue
        if any(line.strip() == f"- {name}" for line in result.stdout.splitlines()):
            return True
        stop.wait(0.5)
    if not stop.is_set():
        raise RuntimeError(f"Gazebo did not report the expected model {name}")
    return False


def run(config_path, gui, runtime):
    from ament_index_python.packages import (
        get_package_prefix,
        get_package_share_directory,
    )

    cfg = yaml.safe_load(config_path.read_text())
    sim = Path(get_package_share_directory("drone_simulation"))
    px4 = Path(os.environ["PX4_DIR"]).resolve()
    build = px4 / "build/px4_sitl_default"
    world = runtime / "world.sdf"
    prepare_world(sim / "worlds" / (cfg["world"] + ".sdf"), world, cfg)
    reset = runtime / "reset"
    resources = [str(sim / "models"), str(px4 / "Tools/simulation/gz/models")]
    if os.getenv("GZ_SIM_RESOURCE_PATH"):
        resources.append(os.environ["GZ_SIM_RESOURCE_PATH"])
    env = dict(
        os.environ,
        DELIVERY_CONFIG=str(config_path),
        DELIVERY_RESET_FILE=str(reset),
        GZ_SIM_RESOURCE_PATH=os.pathsep.join(resources),
        GZ_PARTITION=runtime.name,
        GZ_IP="127.0.0.1",
        PX4_GZ_STANDALONE="1",
        PX4_SIM_MODEL="gz_" + cfg["model"],
        PX4_GZ_WORLD=cfg["world"],
        PX4_SYS_AUTOSTART=str(cfg["airframe"]),
        PX4_GZ_MODEL_POSE=",".join(map(str, (*cfg["home"], 0.3))),
        ROS_LOCALHOST_ONLY="1",
        MAVLINK20="1",
    )
    commands = [
        ["gz", "sim", "-r", "-s", str(world)],
        [str(build / "bin/px4"), "-d", str(build / "etc")],
    ]
    if gui:
        commands.append(["gz", "sim", "-g"])
    for suffix in ("control", "battery", "mission", "dashboard"):
        pkg = "drone_" + suffix
        commands.append([str(Path(get_package_prefix(pkg)) / "lib" / pkg / "node")])
    children = []
    try:
        for command in commands:
            if command == ["gz", "sim", "-g"] and not wait_for_model(
                cfg["model"] + "_0", env, children
            ):
                return False
            child = subprocess.Popen(
                command, cwd=runtime, env=env, start_new_session=True
            )
            children.append(child)
            if command[0] == str(build / "bin/px4"):
                env["DELIVERY_PX4_PID"] = str(child.pid)
        while not stop.wait(0.25):
            if reset.exists():
                stop.wait(0.5)  # let the accepted service response reach the browser
                return True
            for child, cmd in zip(children, commands):
                if child.poll() is not None:
                    raise RuntimeError(
                        f"{cmd[0]} exited with status {child.returncode}"
                    )
    finally:
        terminate(children)
    return False


def main():
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    config_path = Path(sys.argv[1]).resolve(strict=True)
    while not stop.is_set():
        with tempfile.TemporaryDirectory(prefix="delivery-sitl-") as directory:
            if not run(config_path, sys.argv[2] == "true", Path(directory)):
                break


if __name__ == "__main__":
    main()
