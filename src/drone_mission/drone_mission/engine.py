"""Telemetry-driven mission sequencer. Times are monotonic seconds."""

from dataclasses import dataclass
from uuid import uuid4

from drone_navigation.navigation import arrived, in_zone, inside_fence

STATES = [
    "IDLE",
    "PRE_FLIGHT_CHECK",
    "ARMING",
    "TAKEOFF",
    "NAVIGATE_TO_RESTAURANT",
    "LAND_AT_RESTAURANT",
    "FOOD_PICKUP",
    "TAKEOFF_WITH_PACKAGE",
    "NAVIGATE_TO_CUSTOMER",
    "LAND_AT_DELIVERY_LOCATION",
    "FOOD_DELIVERY",
    "TAKEOFF_FOR_RETURN",
    "RETURN_TO_HOME",
    "LAND_AT_CHARGING_PAD",
    "DISARM",
    "CHARGING",
    "MISSION_COMPLETED",
]
DONE = {"IDLE", "MISSION_COMPLETED", "STOPPED"}
POPUP = "Delivery Completed Successfully. Drone Landed. Charging Started."


@dataclass
class Flight:
    connected: bool = False
    healthy: bool = False
    armed: bool = False
    landed: bool = False
    offboard: bool = False
    position: tuple = (0.0, 0.0, 0.0)
    velocity: tuple = (0.0, 0.0, 0.0)
    accepted: str = ""
    rejected: str = ""


class Mission:
    def __init__(self, cfg):
        self.cfg = cfg
        self.state = "IDLE"
        self.package = "waiting"
        self.deliveries = 0
        self.notification = ""
        self.notification_id = 0
        self.events = []
        self.key = ""
        self.action = "idle"
        self.target = (0.0, 0.0, 0.0)
        self.started = self.entered = 0.0
        self.recovery = False
        self.lift_xy = cfg["home"]

    def enter(self, state, now):
        self.state = state
        self.entered = now
        self.key = uuid4().hex
        self.action = "idle"
        self.events.append(state)

    def notify(self, message):
        self.notification_id += 1
        self.notification = message
        self.events.append(message)

    def home(self, f):
        return in_zone(f.position, self.cfg["home"], self.cfg["charging_radius"])

    def request(self, command, f, battery, now):
        grounded = f.connected and f.landed and not f.armed
        if (
            command == "start"
            and self.state in DONE
            and grounded
            and self.home(f)
            and f.healthy
            and battery > self.cfg["low_percent"]
        ):
            self.package = "waiting"
            self.started = now
            self.recovery = False
            self.notification = ""
            self.enter("PRE_FLIGHT_CHECK", now)
        elif command == "reset" and self.state in DONE and grounded:
            self.package = "waiting"
            self.notification = ""
            self.enter("IDLE", now)
        elif command in ("abort", "return_home") and self.state not in DONE | {
            "SAFE_LAND",
            "CHARGING",
        }:
            self.recover(
                command == "return_home"
                and f.connected
                and (not self.home(f) or not f.landed),
                f,
                now,
            )
        else:
            return False, "Request unavailable in the current mission or flight state"
        return True, self.state

    def recover(self, return_home, f, now):
        self.recovery = True
        self.lift_xy = tuple(f.position[:2])
        self.enter("RECOVERY_CLIMB" if return_home else "SAFE_LAND", now)

    def command(self, action, target=None):
        # Each phase change starts a distinct acknowledgement transaction.
        if action != self.action:
            self.key = uuid4().hex
        self.action = action
        if target is not None:
            self.target = tuple(target)

    def tick(self, f, battery, charging, now):
        s, c = self.state, self.cfg
        if s in DONE:
            return
        if not f.connected or battery < 0:
            if s != "SAFE_LAND":
                self.events.append("Telemetry timeout")
                self.recover(False, f, now)
            self.command("land")
            return
        if s not in {"SAFE_LAND", "CHARGING"}:
            home_touchdown = (
                s in {"LAND_AT_CHARGING_PAD", "DISARM"} and f.landed and self.home(f)
            )
            fault = next(
                (
                    reason
                    for condition, reason in [
                        (
                            battery <= c["critical_percent"] and not home_touchdown,
                            "Critical simulated battery",
                        ),
                        (not inside_fence(f.position, c), "Geofence exceeded"),
                        (now - self.started > c["mission_timeout"], "Mission timeout"),
                        (f.rejected == self.key, "PX4 rejected command " + self.action),
                        (f.armed and not f.healthy, "PX4 health check failed"),
                    ]
                    if condition
                ),
                None,
            )
            if fault:
                self.events.append(fault)
                self.recover(False, f, now)
                return
            if battery <= c["low_percent"] and not self.recovery and not home_touchdown:
                self.events.append("Low simulated battery")
                self.recover(not self.home(f) or (f.armed and not f.landed), f, now)
                return
        accepted = f.accepted == self.key
        if s == "PRE_FLIGHT_CHECK":
            if f.healthy and f.landed and self.home(f):
                self.enter("ARMING", now)
        elif s == "ARMING":
            self.command("enable", (*c["home"], 0.0))
            if f.armed and f.offboard and f.accepted == self.key:
                self.enter("TAKEOFF", now)
        elif s in (
            "TAKEOFF",
            "TAKEOFF_WITH_PACKAGE",
            "TAKEOFF_FOR_RETURN",
            "RECOVERY_CLIMB",
        ):
            center = {
                "TAKEOFF": c["home"],
                "TAKEOFF_WITH_PACKAGE": c["restaurant"],
                "TAKEOFF_FOR_RETURN": c["customer"],
                "RECOVERY_CLIMB": self.lift_xy,
            }[s]
            target = (*center, c["flight_altitude"])
            if not f.offboard or not f.armed:
                self.command("enable", f.position)
            else:
                # A takeoff after landing must finish its enable transaction first.
                if self.action == "enable" and not accepted:
                    return
                self.command("move", target)
                if not f.landed and arrived(
                    f.position, target, c["position_tolerance"]
                ):
                    dest = {
                        "TAKEOFF": "NAVIGATE_TO_RESTAURANT",
                        "TAKEOFF_WITH_PACKAGE": "NAVIGATE_TO_CUSTOMER",
                    }
                    self.enter(dest.get(s, "RETURN_TO_HOME"), now)
        elif s in ("NAVIGATE_TO_RESTAURANT", "NAVIGATE_TO_CUSTOMER", "RETURN_TO_HOME"):
            dest, following = {
                "NAVIGATE_TO_RESTAURANT": ("restaurant", "LAND_AT_RESTAURANT"),
                "NAVIGATE_TO_CUSTOMER": ("customer", "LAND_AT_DELIVERY_LOCATION"),
                "RETURN_TO_HOME": ("home", "LAND_AT_CHARGING_PAD"),
            }[s]
            target = (*c[dest], c["flight_altitude"])
            self.command("move", target)
            if not f.offboard or not f.armed:
                self.recover(False, f, now)
            elif (
                arrived(f.position, target, c["position_tolerance"])
                and sum(v * v for v in f.velocity) < 1
            ):
                self.enter(following, now)
        elif s.startswith("LAND_AT") or s == "SAFE_LAND":
            self.command("ground_disarm" if s == "SAFE_LAND" and f.landed else "land")
            if f.landed and (s == "SAFE_LAND" or f.accepted == self.key):
                # PX4 may disarm automatically after touchdown.
                if s == "SAFE_LAND":
                    if f.armed:
                        self.command("ground_disarm")
                    else:
                        self.enter("STOPPED", now)
                else:
                    zone, following = {
                        "LAND_AT_RESTAURANT": ("restaurant", "FOOD_PICKUP"),
                        "LAND_AT_DELIVERY_LOCATION": ("customer", "FOOD_DELIVERY"),
                        "LAND_AT_CHARGING_PAD": ("home", "DISARM"),
                    }[s]
                    if in_zone(f.position, c[zone], c["charging_radius"]):
                        self.enter(following, now)
                    else:
                        self.recover(False, f, now)
        elif s in ("FOOD_PICKUP", "FOOD_DELIVERY", "DISARM"):
            self.command("ground_disarm")
            zone = {
                "FOOD_PICKUP": "restaurant",
                "FOOD_DELIVERY": "customer",
                "DISARM": "home",
            }[s]
            if not f.landed or not in_zone(f.position, c[zone], c["charging_radius"]):
                self.recover(False, f, now)
            elif not f.armed:
                if s == "DISARM":
                    if self.recovery:
                        self.enter("STOPPED", now)
                    elif charging:
                        self.deliveries += 1
                        self.notify(POPUP)
                        self.enter("CHARGING", now)
                elif now - self.entered >= c["interaction_delay"]:
                    self.package = "onboard" if s == "FOOD_PICKUP" else "delivered"
                    self.events.append(
                        "Simulated food "
                        + ("pickup" if s == "FOOD_PICKUP" else "delivery")
                    )
                    self.enter(
                        "TAKEOFF_WITH_PACKAGE"
                        if s == "FOOD_PICKUP"
                        else "TAKEOFF_FOR_RETURN",
                        now,
                    )
        elif (
            s == "CHARGING"
            and battery >= 100
            and f.landed
            and not f.armed
            and self.home(f)
        ):
            self.notify("Simulated battery fully charged.")
            self.enter("MISSION_COMPLETED", now)

    @property
    def progress(self):
        return (
            100 * STATES.index(self.state) / (len(STATES) - 1)
            if self.state in STATES
            else 0.0
        )
