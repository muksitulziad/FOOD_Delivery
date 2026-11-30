import sys
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, Shutdown
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    config = (
        Path(get_package_share_directory("drone_navigation")) / "config/delivery.yaml"
    )
    supervisor = (
        Path(get_package_share_directory("drone_bringup")) / "launch/session.py"
    )
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "gui", default_value="true", choices=["true", "false"]
            ),
            DeclareLaunchArgument("config", default_value=str(config)),
            ExecuteProcess(
                cmd=[
                    sys.executable,
                    str(supervisor),
                    LaunchConfiguration("config"),
                    LaunchConfiguration("gui"),
                ],
                output="screen",
                on_exit=[Shutdown(reason="Simulation session ended")],
            ),
        ]
    )
