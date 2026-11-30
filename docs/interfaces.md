# ROS 2 and HTTP interfaces

All ROS topics use reliable, volatile, keep-last QoS. Publishers use the depths below. Flight, charging and battery consumers use depth 1 to process current data. ROS services use the default reliable service profile. Names are absolute. All timestamps in stamped messages use the publisher's ROS clock. Deadlines and simulated energy integration use monotonic wall time at the default 1× simulation rate.

| Topic | Type | Publisher → consumers | Depth | Meaning |
|---|---|---|---:|---|
| /drone/pose | geometry_msgs/PoseStamped | bridge → ROS tools | 10 | Map ENU, metres and body orientation |
| /drone/velocity | geometry_msgs/TwistStamped | bridge → ROS tools | 10 | Map ENU linear velocity in m/s |
| /drone/flight_status | drone_interfaces/FlightStatus | bridge → mission, battery, dashboard | 10 | Freshness, health, armed, landed, offboard, ENU position and velocity, command keys |
| /simulation/guidance | drone_interfaces/Guidance | mission → bridge | 1 | Transaction key, action and target ENU metres |
| /drone/battery | sensor_msgs/BatteryState | battery → dashboard, mission | 10 | Simulated fraction from 0 to 1 |
| /charging/status | std_msgs/Bool | battery → dashboard, mission | 10 | Simulated energy added in the last update |
| /mission/state | drone_interfaces/Mission | mission → dashboard | 10 | State, package, count, progress, latest notification |
| /mission/progress | std_msgs/Float32 | mission → ROS tools | 10 | Percentage through the ordered mission states |
| /mission/events | std_msgs/String | mission → dashboard | 100 | Ordered transitions, simulated interactions and fault events |
| /diagnostics | diagnostic_msgs/DiagnosticArray | bridge → ROS tools | 10 | PX4 health and connectivity |

The mission manager serves four std_srvs/Trigger endpoints. The dashboard calls /mission/start, /mission/abort, /mission/return_home and /mission/reset. The response contains success and the resulting state or rejection reason. There are no ROS actions. Reset restarts the local plant and clears session state after grounded, disarmed confirmation. Return-home climbs before moving horizontally. Abort requests a controlled landing at the current position.

The bridge uses the PX4 onboard MAVLink stream on loopback port 14540. It checks the sending Linux process owns the source socket and is running the configured PX4 SITL binary. An active position target stream at 20 Hz supplies the offboard heartbeat. Before arming, it streams hold setpoints, requests offboard mode and waits for mode and arm confirmation. LAND uses the PX4 landing controller. Disarm is sent only after the land detector confirms touchdown. A lost guidance publisher stops the setpoint stream so the SITL offboard-loss policy takes effect.

GET / serves the dashboard. GET /api/status and WebSocket /ws return the same snapshot. The WebSocket sends at 5 Hz. POST /api/start, /api/abort, /api/return_home and /api/reset call the ROS services. Rejected requests return HTTP 409. Position and speed become null on disconnection. Static station coordinates come from the launch configuration. No authentication is included for LAN access.
