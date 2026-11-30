# District world

The district occupies a 100 m square centered on the home pad. Gazebo local X points east and Y points north. The green H marks the charging pad at (0, 0), the yellow cross marks pickup at (30, 0), and the blue ring marks delivery at (30, 30). The pads and street markings share the ground collision surface. The default route and direct returns from either outbound leg have at least 3 m of modeled horizontal obstacle clearance. The clearance test checks the full triangle against the building, tree, and planter collision geometry.

Gazebo discovers the included assets through `GZ_SIM_RESOURCE_PATH`. Add the installed `drone_simulation/models` directory when starting Gazebo independently. All local assets use SDF primitives. The default X500 requires IMU, air pressure, and NavSat systems and its model supplies the motor plugins. The district also loads the magnetometer, physics, contact, entity creation, and scene broadcaster systems. Headless operation requires no camera depth buffer.

For a larger district, change the X and Y dimensions of both ground boxes in the selected world, retain their thickness and pose, then extend streets and place more buildings. Changing the ground alone keeps existing routes and landmarks at their original coordinates. For a smaller district, move scenery and route coordinates inside the new bounds and rerun the clearance tests. Update the launch configuration's geofence with the desired operating boundary.

The default physics step is 0.004 s at 250 Hz with a requested real-time factor of 1. When tuning the world, set `max_step_size` to the reciprocal of `real_time_update_rate`. Lower physics rates affect sensor timing and controller behavior. Repeat the full flight acceptance run after rate changes. Actual throughput depends on CPU and memory pressure.

From the workspace root, run `python3 -m unittest discover -s tests -p test_world.py -v` after editing collision geometry or moving obstacles.

[PX4 pinned Gazebo reference world](https://github.com/PX4/PX4-gazebo-models/blob/d754381/worlds/default.sdf)
