#!/usr/bin/env bash
# Source this in Bash for launch, build and ROS CLI discovery.
delivery_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
delivery_nounset=0
if [[ $- == *u* ]]; then delivery_nounset=1; set +u; fi
source /opt/ros/humble/setup.bash || return 1
if [[ -f "$delivery_root/install/local_setup.bash" && "${DELIVERY_UNDERLAY_ONLY:-0}" != 1 ]]; then
    source "$delivery_root/install/local_setup.bash" || return 1
fi
if [[ -f "$delivery_root/.venv/bin/activate" ]]; then
    source "$delivery_root/.venv/bin/activate"
    delivery_packages="$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')"
    export PYTHONPATH="$delivery_packages${PYTHONPATH:+:$PYTHONPATH}"
fi
export ROS_LOCALHOST_ONLY=1
export PX4_DIR="$delivery_root/.vendor/PX4-Autopilot"
if [[ "$delivery_nounset" == 1 ]]; then set -u; fi
unset delivery_root delivery_packages delivery_nounset
