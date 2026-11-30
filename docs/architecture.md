# Architecture and implementation plan

Gazebo Harmonic integrates the X500 motor and sensor models. The PX4 SITL process estimates position and controls thrust. A ROS 2 bridge exchanges MAVLink over loopback with that process. All application nodes share one local ROS domain. HTTP and WebSocket are the only dashboard transports.

1. Package the world, model provenance and configuration independently.
2. Translate PX4 local NED into map ENU at the simulator boundary. Limit commanded waypoint advance and monitor each telemetry stream.
3. Drive a finite state machine from flight status and command acknowledgements. Use a timed interaction only after confirmed touchdown.
4. Integrate a separate simulated battery model against elapsed time and publish charge eligibility.
5. Expose mission services and telemetry to the local dashboard.
6. Exercise pure logic and asset tests first, then validate the full stack with the live acceptance driver on the Jetson.

The navigation module owns frame conversion, arrival, geofence and path interpolation. The default map reserves the triangle between stations as clear airspace. A future planner can supply waypoints before the guidance adapter. There is no dynamic obstacle sensor or planner in this version.
