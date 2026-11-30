from drone_navigation.navigation import in_zone


class Battery:
    def __init__(self, cfg):
        self.cfg = cfg
        self.percent = 100.0
        self.charging = False

    def update(self, flight, seconds):
        c = self.cfg
        on_pad = (
            flight
            and flight.connected
            and flight.landed
            and not flight.armed
            and in_zone(flight.position, c["home"], c["charging_radius"])
            and abs(flight.position[2]) <= c["charging_radius"]
        )
        self.charging = bool(on_pad and self.percent < 100)
        if self.charging:
            self.percent = min(100.0, self.percent + seconds * c["charge_per_second"])
        elif flight and flight.connected and flight.armed:
            self.percent = max(0.0, self.percent - seconds * c["discharge_per_second"])
