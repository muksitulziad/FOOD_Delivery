#!/usr/bin/env bash
set -eo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
px4="$root/.vendor/PX4-Autopilot"
manifest="$root/src/drone_description/config/x500.json"
readarray -t pins < <(python3 - "$manifest" <<'PY'
import json, sys
with open(sys.argv[1]) as file:
    pins = json.load(file)
for key in ("px4_tag", "px4_commit", "models_commit"):
    print(pins[key])
PY
)
[[ ${#pins[@]} == 3 ]] || exit 1
if [[ ! -e "$px4" ]]; then
    mkdir -p "$root/.vendor"
    git clone --single-branch --branch "${pins[0]}" --depth 1 https://github.com/PX4/PX4-Autopilot.git "$px4"
fi
cd "$px4"
[[ "$(git rev-parse HEAD)" == "${pins[1]}" ]] || { echo "Existing PX4 checkout differs from the pin in $manifest." >&2; exit 1; }
[[ "$(git rev-parse HEAD:Tools/simulation/gz)" == "${pins[2]}" ]] || exit 1
git submodule update --init --depth 1 -- Tools/simulation/gz
[[ "$(git -C Tools/simulation/gz rev-parse HEAD)" == "${pins[2]}" ]] || exit 1
for model in x500 x500_base; do
    test -s "Tools/simulation/gz/models/$model/model.sdf"
done
echo "PX4 X500 verified at ${pins[2]} in $px4/Tools/simulation/gz/models"
