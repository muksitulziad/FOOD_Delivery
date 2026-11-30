"""ROS interface for the locally launched, socket-owner-verified PX4 SITL."""

import math
import os
from pathlib import Path
from time import monotonic

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from drone_navigation.navigation import (
    attitude_enu,
    config,
    inside_fence,
    step_toward,
    swap_frame,
)
from geometry_msgs.msg import PoseStamped, TwistStamped
from pymavlink import mavutil
from rclpy.node import Node

from drone_interfaces.msg import FlightStatus, Guidance

from .transport import LocalSITL

M = mavutil.mavlink


class Bridge(Node):
    def __init__(self):
        super().__init__("sitl_bridge")
        self.cfg = config()
        self.exe = (
            Path(os.environ["PX4_DIR"]) / "build/px4_sitl_default/bin/px4"
        ).resolve(strict=True)
        self.link = LocalSITL(self.exe, int(os.environ["DELIVERY_PX4_PID"]))
        self.status = FlightStatus()
        self.status_pub = self.create_publisher(
            FlightStatus, "/drone/flight_status", 10
        )
        self.pose_pub = self.create_publisher(PoseStamped, "/drone/pose", 10)
        self.vel_pub = self.create_publisher(TwistStamped, "/drone/velocity", 10)
        self.diag = self.create_publisher(DiagnosticArray, "/diagnostics", 10)
        self.create_subscription(Guidance, "/simulation/guidance", self.guidance, 1)
        self.goal = Guidance()
        self.seen = {}
        self.system_state = M.MAV_STATE_UNINIT
        self.prearm = self.sensors_ok = False
        self.orientation = (0.0, 0.0, 0.0, 1.0)
        self.trusted = None
        self.last_request = self.last_stream = self.last_goal = -math.inf
        self.warm = None
        self.cursor = None
        self.pending = None
        self.acks = set()
        self.last_command = -math.inf
        self.previous = monotonic()
        self.create_timer(0.05, self.update)

    def guidance(self, g):
        if g.key != self.goal.key:
            self.pending = None
            self.acks.clear()
            self.status.accepted = self.status.rejected = ""
            self.cursor = None
            self.last_command = -math.inf
        self.goal = g
        self.last_goal = monotonic()

    def receive(self, now):
        for _ in range(256):
            m = self.link.recv_match(blocking=False)
            if m is None:
                break
            self.trusted = self.link.last_address
            if not self.trusted or m.get_srcSystem() != 1 or m.get_srcComponent() != 1:
                continue
            kind = m.get_type()
            self.seen[kind] = now
            s = self.status
            if kind == "HEARTBEAT":
                s.armed = bool(m.base_mode & M.MAV_MODE_FLAG_SAFETY_ARMED)
                s.offboard = ((m.custom_mode >> 16) & 255) == 6
                self.system_state = m.system_status
            elif kind == "ATTITUDE":
                self.orientation = attitude_enu(m.roll, m.pitch, m.yaw)
            elif kind == "LOCAL_POSITION_NED":
                home = self.cfg["home"]
                e, n, u = swap_frame((m.x, m.y, m.z))
                s.position = [e + home[0], n + home[1], u]
                s.velocity = list(swap_frame((m.vx, m.vy, m.vz)))
            elif kind == "EXTENDED_SYS_STATE":
                s.landed = m.landed_state == M.MAV_LANDED_STATE_ON_GROUND
                if m.landed_state == M.MAV_LANDED_STATE_UNDEFINED:
                    self.seen.pop(kind, None)
            elif kind == "SYS_STATUS":
                sensors = (
                    M.MAV_SYS_STATUS_SENSOR_3D_GYRO
                    | M.MAV_SYS_STATUS_SENSOR_3D_ACCEL
                    | M.MAV_SYS_STATUS_AHRS
                    | M.MAV_SYS_STATUS_SENSOR_GPS
                )
                self.sensors_ok = m.onboard_control_sensors_health & sensors == sensors
                bit = M.MAV_SYS_STATUS_PREARM_CHECK
                self.prearm = bool(m.onboard_control_sensors_health & bit)
            elif kind == "COMMAND_ACK" and self.pending == (self.goal.key, m.command):
                if m.result == M.MAV_RESULT_ACCEPTED:
                    self.acks.add(m.command)
                    self.pending = None
                    if self.goal.action in ("land", "ground_disarm"):
                        s.accepted = self.goal.key
                elif m.result not in (
                    M.MAV_RESULT_IN_PROGRESS,
                    M.MAV_RESULT_TEMPORARILY_REJECTED,
                ):
                    s.rejected = self.goal.key

    def send_command(self, cmd, params, now):
        if now - self.last_command >= 1 and cmd not in self.acks:
            self.link.mav.command_long_send(
                1, 1, cmd, 0, *(params + [0.0] * (7 - len(params)))
            )
            self.pending = (self.goal.key, cmd)
            self.last_command = now

    def drive(self, now, dt):
        g, s = self.goal, self.status
        if (
            now - self.last_goal > 1
            or not s.connected
            or g.action not in ("enable", "move")
        ):
            self.warm = None
            self.cursor = None
            if s.connected and now - self.last_goal <= 1:
                if g.action == "land" and s.armed:
                    self.send_command(
                        M.MAV_CMD_NAV_LAND,
                        [0.0, 0.0, 0.0, math.nan, math.nan, math.nan, 0.0],
                        now,
                    )
                elif g.action == "ground_disarm" and s.armed and s.landed:
                    self.send_command(M.MAV_CMD_COMPONENT_ARM_DISARM, [0.0], now)
            return
        if not inside_fence(g.target, self.cfg):
            s.rejected = g.key
            return
        if self.warm is None:
            self.warm = now
        if self.cursor is None or math.dist(self.cursor, s.position) > 2:
            self.cursor = tuple(s.position)
        self.cursor = step_toward(self.cursor, g.target, self.cfg["maximum_speed"] * dt)
        home = self.cfg["home"]
        ned = swap_frame(
            (self.cursor[0] - home[0], self.cursor[1] - home[1], self.cursor[2])
        )
        self.link.mav.set_position_target_local_ned_send(
            int(now * 1000) % 2**32,
            1,
            1,
            M.MAV_FRAME_LOCAL_NED,
            0xDF8,
            *ned,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
        )
        if g.action == "enable" and now - self.warm >= 1.5:
            if not s.offboard or self.pending == (g.key, M.MAV_CMD_DO_SET_MODE):
                self.send_command(M.MAV_CMD_DO_SET_MODE, [1.0, 6.0], now)
            elif (
                not s.armed
                and s.healthy
                and self.prearm
                and self.system_state == M.MAV_STATE_STANDBY
            ) or self.pending == (
                g.key,
                M.MAV_CMD_COMPONENT_ARM_DISARM,
            ):
                self.send_command(M.MAV_CMD_COMPONENT_ARM_DISARM, [1.0], now)
            elif s.armed and self.pending is None:
                s.accepted = g.key

    def update(self):
        now = monotonic()
        self.receive(now)
        s = self.status
        required = (
            "HEARTBEAT",
            "EXTENDED_SYS_STATE",
            "LOCAL_POSITION_NED",
            "SYS_STATUS",
            "ATTITUDE",
        )
        s.connected = bool(
            self.trusted
            and all(
                now - self.seen.get(k, -math.inf) < self.cfg["telemetry_timeout"]
                for k in required
            )
            and all(map(math.isfinite, (*s.position, *s.velocity)))
        )
        admissible = (
            (M.MAV_STATE_ACTIVE,)
            if s.armed
            else (M.MAV_STATE_UNINIT, M.MAV_STATE_STANDBY)
        )
        s.healthy = s.connected and self.sensors_ok and self.system_state in admissible
        if self.trusted and now - self.seen.get("HEARTBEAT", -math.inf) < 3:
            # udpin normally broadcasts to all learned peers. Restrict outbound traffic to SITL.
            self.link.clients.intersection_update({self.trusted})
            if now - self.last_stream > 1:
                self.link.mav.heartbeat_send(
                    M.MAV_TYPE_GCS, M.MAV_AUTOPILOT_INVALID, 0, 0, M.MAV_STATE_ACTIVE
                )
            if now - self.last_request > 5:
                for msg, hz in ((32, 20), (245, 5), (1, 2), (30, 10)):
                    self.link.mav.command_long_send(
                        1,
                        1,
                        M.MAV_CMD_SET_MESSAGE_INTERVAL,
                        0,
                        msg,
                        1e6 / hz,
                        0,
                        0,
                        0,
                        0,
                        0,
                    )
                self.last_request = now
            self.drive(now, min(now - self.previous, 0.15))
        self.previous = now
        self.status_pub.publish(s)
        if s.connected:
            pose, vel = PoseStamped(), TwistStamped()
            pose.header.frame_id = vel.header.frame_id = "map"
            pose.header.stamp = vel.header.stamp = self.get_clock().now().to_msg()
            pose.pose.position.x, pose.pose.position.y, pose.pose.position.z = (
                s.position
            )
            q = pose.pose.orientation
            q.x, q.y, q.z, q.w = self.orientation
            vel.twist.linear.x, vel.twist.linear.y, vel.twist.linear.z = s.velocity
            self.pose_pub.publish(pose)
            self.vel_pub.publish(vel)
        if now - self.last_stream > 1:
            item = DiagnosticStatus(
                name="PX4 SITL",
                hardware_id="gazebo",
                level=b"\x00" if s.healthy else b"\x02",
                message="Ready"
                if s.healthy
                else "Awaiting healthy simulator telemetry",
            )
            diag = DiagnosticArray(status=[item])
            diag.header.stamp = self.get_clock().now().to_msg()
            self.diag.publish(diag)
            self.last_stream = now


def main():
    rclpy.init()
    node = Bridge()
    try:
        rclpy.spin(node)
    finally:
        node.link.close()
        node.destroy_node()
        rclpy.try_shutdown()
