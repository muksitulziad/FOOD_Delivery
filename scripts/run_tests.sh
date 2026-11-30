#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
python -c 'import rclpy, drone_interfaces.msg'
python -m unittest discover -s tests -v
ros2 launch drone_bringup delivery_sim.launch.py --show-args
