# Autonomous food delivery simulation

A nine-package ROS 2 Humble workspace for a local PX4 X500 food delivery simulation. Start a delivery in the browser to visit the restaurant, pick up a simulated package, deliver it to the customer, and return to the charging pad. The station displays PX4 telemetry, mission state and simulated battery charge.

## Run on the Jetson

Start in this repository on Ubuntu 22.04 aarch64 with the ROS Humble underlay installed. Configure Ubuntu Universe and the Gazebo package source first. Harmonic ARM64 availability depends on the distribution repository or a native source installation. [Dependency manifest and installation guide](docs/dependencies.md)

```bash
bash scripts/setup_jetson.sh
bash scripts/setup_jetson.sh --install
bash scripts/check_dependencies.sh
BUILD_JOBS=2 bash scripts/build.sh
bash scripts/run_tests.sh
bash scripts/run_headless.sh
```

Open **http://127.0.0.1:8080** on the Jetson. Wait for healthy PX4 telemetry, then press **Start delivery**. Takeoff, landing, disarm and rearming at each stop follow controller feedback. The restaurant and customer interactions use configurable delays. The dashboard announces delivery when the drone is safely home and charging, then announces full charge.

For Gazebo visualization, stop the headless session and run:

```bash
source scripts/env.sh
ros2 launch drone_bringup delivery_sim.launch.py
```

The same launch file accepts `gui:=false`. Use Ctrl+C to stop all child processes. Reset simulation restarts the session once the vehicle is landed, disarmed, and the mission is idle or stopped/completed. It resets the battery and per-session delivery count. Aborting in flight requests a landing. An early return does not increment the count.

## Configuration

Edit a copy of `src/drone_navigation/config/delivery.yaml` and launch with it:

```bash
cp src/drone_navigation/config/delivery.yaml delivery.local.yaml
bash scripts/run_headless.sh config:="$PWD/delivery.local.yaml"
```

Coordinates are metres east and north of the map origin. The mission flies at 12 m by default. The 100 m district has a 3 m tested clearance margin around the full route triangle. Launch checks the configured district route and direct returns against the district collision geometry before spawning processes. Custom worlds require their own clearance validation. The world size changes the ground footprint and geofence. Physics rate changes the step size. No camera or dynamic obstacle avoidance is configured.

For another browser on the same trusted LAN, set `dashboard_host` to the Jetson LAN address in the YAML and open that address on the configured port. The backend defaults to loopback. ROS discovery and simulated flight control stay local. Application-level charging and pickup/delivery are simulated bookkeeping. The X500 dynamics do not change when the package flag changes.

## Project guide

| Component | Responsibility |
|---|---|
| drone_description | Versioned X500 model and airframe manifest |
| drone_simulation | Gazebo district, static geometry and reusable models |
| drone_interfaces | Typed flight, guidance and mission messages |
| drone_navigation | ENU/NED frames, geofence, waypoint interpolation and YAML |
| drone_control | PX4 SITL loopback bridge, telemetry freshness, acknowledgements and offboard setpoints |
| drone_mission | 17-state mission, services and fault handling |
| drone_battery | Discharge, charging interlocks and energy state |
| drone_dashboard | FastAPI, WebSocket and browser UI |
| drone_bringup | Unified launch, supervision and grounded reset |

[Architecture and plan](docs/architecture.md) · [ROS and web interfaces](docs/interfaces.md) · [Custom model guide](docs/model-replacement.md) · [World assets](src/drone_simulation/worlds/README.md) · [Troubleshooting](docs/troubleshooting.md) · [Third-party notices](THIRD_PARTY.md)

## Live acceptance

Start the headless stack with the default mission configuration and an idle vehicle. The live test clicks Start in a real browser, observes the telemetry stream, checks all three touchdown zones, asserts pickup and delivery, and waits for the charging popup and full-charge notification. It takes control of one delivery. Run the browser driver on a development computer with access to the dashboard. Playwright is only a test dependency. A local SSH tunnel can keep the Jetson binding on loopback.

```bash
python3 -m venv .acceptance
source .acceptance/bin/activate
python -m pip install playwright
python -m playwright install chromium
python tests/live_delivery.py http://127.0.0.1:8080
```

For a remote Jetson using the default binding, run `ssh -N -L 8080:127.0.0.1:8080 user@jetson` in another terminal on the browser machine. With a LAN binding, pass its HTTP URL directly.

## Verification status

On an Orin Nano 8 GB running Ubuntu 22.04, ROS 2 Humble and Gazebo Sim 8.15, the dashboard package built and all 21 tests in the target run passed. Chrome started a delivery over a loopback SSH tunnel. Live telemetry confirmed pickup at the restaurant, delivery at the customer and the return to the home pad. The last recorded state was LAND_AT_CHARGING_PAD. The final disarm, charging popup, full charge and camera visibility after the GUI startup change still need live verification.

For an existing checkout with an older dashboard environment, run the following from the repository root before restarting:

```bash
source scripts/env.sh
python -m pip install -r scripts/runtime-requirements.txt
bash scripts/check_dependencies.sh
```
