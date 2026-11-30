#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
bash scripts/check_dependencies.sh --runtime
exec ros2 launch drone_bringup delivery_sim.launch.py "$@"
