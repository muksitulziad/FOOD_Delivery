# Jetson installation and version manifest

Use a JetPack installation with an Ubuntu 22.04 ARM64 userland, the ROS Humble underlay in `/opt/ros/humble`, and Ubuntu Universe enabled. An Orin Nano with 8 GB shared memory should use the headless launch and one or two compiler jobs. Allow space for the SITL checkout, its submodules and native build. Network access is needed for installation and the first build. Launch subsequently uses resources on disk.

| Component | Selected version | Compatibility basis |
| --- | --- | --- |
| ROS 2 | Humble, Jammy ARM64 debs | Ubuntu Jammy ARM64 is a Tier 1 platform in [REP 2000](https://www.ros.org/reps/rep-2000.html#humble-hawksbill-may-2022-may-2027). |
| Python | Jammy system Python 3.10 | The workspace venv inherits ROS binary modules compiled for the system interpreter. |
| Gazebo | Harmonic, Sim 8, Transport 13 | Jammy is supported. ARM is best effort upstream. Check the actual Jetson repository candidates or build for ARM64 locally. [Gazebo supported platforms](https://gazebosim.org/docs/harmonic/install/) |
| PX4 SITL | v1.15.4, commit `99c40407ffd7ac184e2d7b4b293f36f10fe561ef` | Native build for the host CPU. The pinned bridge searches for Transport 13 first. [PX4 CMake integration](https://github.com/PX4/PX4-Autopilot/blob/v1.15.4/src/modules/simulation/gz_bridge/CMakeLists.txt) |
| X500 plant | `d754381a1cecdd7f17050acd72bf5bf1327bced6` | Firmware gitlink selects compatible meshes, dynamics and sensor definitions. [PX4 simulation source tree](https://github.com/PX4/PX4-Autopilot/tree/v1.15.4/Tools/simulation) |
| MAVLink client | pymavlink 2.4.49 | CPython 3.10 manylinux ARM64 wheel is published. [PyPI distribution files](https://pypi.org/project/pymavlink/2.4.49/#files) |
| HTTP server | Venv FastAPI 0.115.14, Starlette 0.46.2, Pydantic 1.10.27. Uvicorn 0.34.3 and websockets 13.1 in the same venv. | On the Jetson, Jammy FastAPI 0.63.0 passed a null status code to Starlette 0.18.0 and returned HTTP 500 during dependency resolution. Jammy websockets 9.1 also used the removed asyncio lock loop argument on Python 3.10. |
| PX4 generators | EmPy 3.3.4, kconfiglib 14.1.0, pyros-genmsg 0.5.8, Nunavut 2.3.1, pyulog 1.1.0 | Installed inside the project venv alongside Jammy build helpers. [Firmware Python requirements](https://github.com/PX4/PX4-Autopilot/blob/v1.15.4/Tools/setup/requirements.txt) |

PX4 talks directly to Gazebo over Gazebo Transport. The ROS control node bridges PX4's local MAVLink telemetry. This permits Humble's standard message packages and Harmonic to run together without a `ros_gz` binary compiled for another Gazebo major.

## Prepare repositories

Install the official Humble ros-base underlay. Configure the upstream OSRF Jammy signing key and APT source following the Gazebo instructions, then update your apt index. If a Harmonic package has no candidate on your Jetson, follow Gazebo's source installation for the Harmonic collection in a separate prefix. Source that prefix before running setup, and make its pkg-config and CMake directories visible. Check both `gz sim --versions` for 8.x and `pkg-config --modversion gz-transport13` for 13.x. [ROS Humble debs](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html) · [OSRF binary installation](https://gazebosim.org/docs/harmonic/install_ubuntu/) · [Harmonic from source](https://gazebosim.org/docs/harmonic/install_ubuntu_src/)

Run from the workspace root in Bash.

```bash
bash scripts/setup_jetson.sh            # inspect target and preview apt changes
bash scripts/setup_jetson.sh --install
bash scripts/check_dependencies.sh
BUILD_JOBS=2 bash scripts/build.sh
source scripts/env.sh
ros2 launch drone_bringup delivery_sim.launch.py
```

Setup uses the configured repositories, retains apt's prompt and refuses a plan containing removals or NVIDIA platform changes. It creates `.venv` and `.vendor/PX4-Autopilot` in this repository. Building configures native PX4 SITL, verifies the Gazebo bridge build target and limits colcon package discovery to `src`. On an allocation failure, retry with `BUILD_JOBS=1`. Record actual platform package revisions with `dpkg-query -W 'ros-humble-*' 'gz-*' 'libgz-*' 'python3-fastapi' 'python3-uvicorn'` and venv versions with `python -m pip freeze`.

To populate only the version-matched model and firmware source, run `bash scripts/download_model.sh`. It verifies both commit IDs against the manifest under `src/drone_description/config`. Repeating it retains the checkout. A version mismatch or a conflicting local change requires inspection before continuing.
