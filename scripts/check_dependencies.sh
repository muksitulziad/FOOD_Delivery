#!/usr/bin/env bash
set -eo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ -r /etc/os-release ]] || { echo "Ubuntu 22.04 is required." >&2; exit 1; }
source /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 22.04 && "$(uname -m)" == aarch64 ]] || {
    echo "Jetson target requires Ubuntu 22.04 aarch64. Found $ID $VERSION_ID $(uname -m)." >&2
    exit 1
}
[[ -r /opt/ros/humble/setup.bash ]] || { echo "Install ROS 2 Humble ros-base first (see docs/dependencies.md)." >&2; exit 1; }
source "$root/scripts/env.sh"
command -v ros2 >/dev/null
[[ "$ROS_DISTRO" == humble ]]
if [[ "${1:-}" == --host ]]; then exit 0; fi
for program in git cmake ninja colcon gz; do command -v "$program" || exit 1; done
gz sim --versions | grep -E '(^|[^0-9])8\.[0-9]' || { echo "Gazebo Sim 8 (Harmonic) is required." >&2; exit 1; }
python3 - "$root/scripts/dashboard-requirements.txt" <<'PY'
from importlib.metadata import version
from pathlib import Path
import sys
import fastapi, rclpy, uvicorn, websockets, yaml
from pymavlink import mavutil
assert version("pymavlink") == "2.4.49"
for pin in Path(sys.argv[1]).read_text().splitlines():
    package, expected = pin.split("==")
    actual = version(package)
    if actual != expected:
        sys.exit(f"{package} is {actual}, expected {expected}. Source scripts/env.sh and run python -m pip install -r scripts/dashboard-requirements.txt")
print("ROS, dashboard and MAVLink imports passed")
PY
for asset in x500 x500_base; do
    test -s "$PX4_DIR/Tools/simulation/gz/models/$asset/model.sdf"
done
