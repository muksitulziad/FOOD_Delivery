#!/usr/bin/env bash
set -eo pipefail
export LC_ALL=C
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bash "$root/scripts/check_dependencies.sh" --host
case "${1:-}" in ''|--install) ;; *) echo "Usage: bash scripts/setup_jetson.sh [--install]" >&2; exit 2;; esac
packages=(build-essential cmake ninja-build git bc file rsync zip unzip libssl-dev libeigen3-dev libxml2-dev
  libxml2-utils libxslt1-dev pkg-config protobuf-compiler libprotobuf-dev
  python3-dev python3-venv python3-pip python3-colcon-common-extensions
  python3-fastapi python3-uvicorn python3-websockets python3-requests python3-yaml
  python3-numpy python3-sympy python3-lxml python3-jinja2 python3-jsonschema python3-empy
  python3-setuptools python3-wheel python3-packaging ros-humble-rosidl-default-generators
  ros-humble-diagnostic-msgs ros-humble-geometry-msgs ros-humble-std-srvs ros-humble-sensor-msgs)
# A native source installation can provide Harmonic on ARM systems without binary candidates.
if ! command -v gz >/dev/null || ! gz sim --versions 2>/dev/null | grep -Eq '(^|[^0-9])8\.[0-9]'; then
    packages+=(gz-harmonic)
fi
if ! pkg-config --exists gz-transport13 2>/dev/null; then packages+=(libgz-transport13-dev); fi
echo "Review the apt transaction below. Gazebo versions can conflict on Jammy."
if ! plan="$(apt-get -s --no-install-recommends install "${packages[@]}")"; then
    echo "Check the ROS, Ubuntu Universe and OSRF Jammy repositories. See docs/dependencies.md for ARM source builds." >&2
    exit 1
fi
echo "$plan"
if grep -Eiq '^(Remv |Inst (nvidia-|libnvidia-|cuda-|linux-image|linux-headers-tegra))' <<<"$plan"; then
    echo "This transaction would affect installed platform packages or remove software. Resolve the conflict first." >&2
    exit 1
fi
if [[ "${1:-}" != --install ]]; then
    echo "Preview complete. Run bash scripts/setup_jetson.sh --install to install and download dependencies."
    exit 0
fi
sudo apt-get --no-remove --no-install-recommends install "${packages[@]}"
cd "$root"
if [[ ! -e .venv ]]; then /usr/bin/python3 -m venv --system-site-packages .venv; fi
grep -Eq '^include-system-site-packages = true$' .venv/pyvenv.cfg || { echo "Existing .venv needs system site packages for ROS Humble." >&2; exit 1; }
bash scripts/download_model.sh
source scripts/env.sh
python -m pip install -r scripts/dashboard-requirements.txt
# PX4's SITL generators and ULog tooling. Keep builds within Jammy's Python and NumPy ABI.
python -m pip install 'pymavlink==2.4.49' 'empy==3.3.4' 'kconfiglib==14.1.0' 'pyros-genmsg==0.5.8' \
  'nunavut==2.3.1' 'pyulog==1.1.0' 'numpy<2' cerberus future pkgconfig pyserial toml
bash scripts/check_dependencies.sh
