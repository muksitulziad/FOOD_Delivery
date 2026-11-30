# Troubleshooting

| Symptom | Check |
|---|---|
| Setup stops before installing packages | Check the OS, CPU, ROS underlay and apt simulation output. See dependencies.md for native ARM64 Gazebo alternatives. |
| Build stops during compilation | Run `tegrastats` and `free -h`. Retry with `BUILD_JOBS=1 bash scripts/build.sh`. Keep the build directory to resume compilation. |
| X500 fails to spawn | Check the model gitlink with `bash scripts/download_model.sh`, the Gazebo terminal for sensor or plugin errors, and Gazebo Sim major version 8. |
| Dashboard stays disconnected | Source scripts/env.sh, run `ROS_LOCALHOST_ONLY=1 ros2 topic echo /diagnostics` and inspect the supervisor terminal. PX4 must own its loopback UDP socket in the same Linux process namespace and user account as the bridge. |
| Start is rejected | Wait for PX4 estimator health, landed state, a fresh battery sample above the low threshold, and a disarmed vehicle inside the home pad. Check `ros2 topic echo /drone/flight_status`. |
| Mission stops in flight | Read /mission/events for low battery, critical battery, command rejection or timeout. Observe LAND and disarm confirmation. A grounded reset reloads Gazebo, PX4, and the application. |
| Browser cannot connect from the LAN | Set dashboard_host to the Jetson's LAN address in the launch YAML. Connect to that address and dashboard_port. Allow the TCP port on the trusted network if required. |
| Simulation runs slowly | Use headless mode, close the Gazebo client, and monitor `tegrastats --interval 1000`. Compare timestamps and topic rates with `ros2 topic hz /drone/pose`. Lower real-time factor can exhaust wall-time mission deadlines. Retest changes to physics rate. |
| No ROS topics in a second shell | Source scripts/env.sh there too. Use the same ROS_DOMAIN_ID and ROS_LOCALHOST_ONLY=1 as the session. |

Use Ctrl+C in the launch terminal to stop the session. One instance uses PX4 instance 0 and UDP port 14540. Avoid launching two copies at once. Temporary PX4 parameters and logs are removed when a session exits. The dashboard event log retains the last 100 messages until reset.
