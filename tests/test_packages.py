import ast
import importlib
import importlib.util
import runpy
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {p.parent.name: p.parent for p in ROOT.glob("src/*/package.xml")}


class PackagingTests(unittest.TestCase):
    @unittest.skipUnless(
        importlib.util.find_spec("rclpy"), "Requires sourced ROS 2 workspace"
    )
    def test_dashboard_registers_mission_clients(self):
        import rclpy
        from drone_dashboard.api import ACTIONS
        from drone_dashboard.node import Station

        rclpy.init()
        self.addCleanup(rclpy.try_shutdown)
        station = Station()
        self.addCleanup(station.destroy_node)
        self.assertEqual(set(station.service_clients), set(ACTIONS))
        self.assertEqual(
            {client.srv_name for client in station.clients},
            {"/mission/" + action for action in ACTIONS},
        )

    def test_manifests(self):
        self.assertEqual(len(PACKAGES), 9)
        for name, p in PACKAGES.items():
            pkg = ET.parse(p / "package.xml")
            self.assertEqual(pkg.findtext("name"), name)
            self.assertIn("ament_package()", (p / "CMakeLists.txt").read_text())
            for dep in pkg.findall("exec_depend"):
                if dep.text.startswith("drone_"):
                    self.assertIn(dep.text, PACKAGES)

    def test_python_and_launch_syntax(self):
        for p in [*ROOT.glob("src/**/*.py"), *ROOT.glob("src/*/scripts/node")]:
            ast.parse(p.read_text(), filename=str(p))
        source = (
            PACKAGES["drone_bringup"] / "launch/delivery_sim.launch.py"
        ).read_text()
        arguments = {
            n.args[0].value
            for n in ast.walk(ast.parse(source))
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == "DeclareLaunchArgument"
        }
        self.assertEqual(arguments, {"gui", "config"})

    def test_launch_world_configuration(self):
        writer = runpy.run_path(str(PACKAGES["drone_bringup"] / "launch/session.py"))[
            "prepare_world"
        ]
        cfg = yaml.safe_load(
            (PACKAGES["drone_navigation"] / "config/delivery.yaml").read_text()
        )
        source = PACKAGES["drone_simulation"] / "worlds/district.sdf"
        cfg.update(world_size=120, update_rate=200, home=[1, 2])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "world.sdf"
            writer(source, dest, cfg)
            world = ET.parse(dest).find("world")
            self.assertEqual(float(world.findtext("physics/max_step_size")), 0.005)
            self.assertEqual(
                world.findtext(
                    "model[@name='ground']/link/collision/geometry/box/size"
                ),
                "120 120 0.2",
            )
            pad = next(
                i for i in world.findall("include") if i.findtext("name") == "home"
            )
            self.assertEqual(pad.findtext("pose"), "1 2 0 0 0 0")
            cfg["restaurant"] = [39, 0]
            with self.assertRaisesRegex(ValueError, "clearance"):
                writer(source, dest, cfg)
            cfg["restaurant"] = [100, 0]
            with self.assertRaisesRegex(ValueError, "geofence"):
                writer(source, dest, cfg)

    @unittest.skipUnless(
        importlib.util.find_spec("rclpy"), "Requires sourced ROS 2 workspace"
    )
    def test_installed_nodes_and_launch_description(self):
        for pkg in ("control", "mission", "battery", "dashboard"):
            importlib.import_module(f"drone_{pkg}.node")
        import runpy

        fn = runpy.run_path(
            str(PACKAGES["drone_bringup"] / "launch/delivery_sim.launch.py")
        )["generate_launch_description"]
        self.assertGreaterEqual(len(fn().entities), 3)
