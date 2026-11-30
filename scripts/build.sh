#!/usr/bin/env bash
set -eo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
export DELIVERY_UNDERLAY_ONLY=1
source scripts/env.sh
bash scripts/check_dependencies.sh
export CMAKE_BUILD_PARALLEL_LEVEL="${BUILD_JOBS:-2}"
cmake -S "$PX4_DIR" -B "$PX4_DIR/build/px4_sitl_default" -G Ninja \
    -DCONFIG=px4_sitl_default -DPYTHON_EXECUTABLE="$VIRTUAL_ENV/bin/python"
cmake --build "$PX4_DIR/build/px4_sitl_default" --target modules__simulation__gz_bridge px4
test -x "$PX4_DIR/build/px4_sitl_default/bin/px4"
chmod +x scripts/*.sh src/drone_{control,mission,battery,dashboard}/scripts/node
colcon build --base-paths src --executor sequential --symlink-install
