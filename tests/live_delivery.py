"""Live browser + SITL acceptance. Run against an idle running instance."""

import argparse
import json
import math
from time import monotonic

from playwright.sync_api import expect, sync_playwright


def verify(url, timeout, channel=None):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel)
        page = browser.new_page()
        samples = []

        def frame(payload):
            if isinstance(payload, str):
                samples.append(json.loads(payload))

        page.on("websocket", lambda ws: ws.on("framereceived", frame))
        page.goto(url)
        deadline = monotonic() + timeout
        while not samples or not samples[-1]["healthy"]:
            if monotonic() >= deadline:
                raise TimeoutError("PX4 never reported healthy telemetry")
            page.wait_for_timeout(200)
        before = samples[-1]
        assert before["state"] == "IDLE" and before["landed"] and not before["armed"], (
            before
        )
        expect(page.locator('[data-command="start"]')).to_be_enabled()
        page.locator('[data-command="start"]').click()
        popup = "Delivery Completed Successfully. Drone Landed. Charging Started."
        expect(page.locator("#notification")).to_be_visible(timeout=int(timeout * 1000))
        expect(page.locator("#notice-text")).to_have_text(popup)
        charge = samples[-1]
        assert charge["landed"] and not charge["armed"] and charge["charging"], charge
        assert (
            charge["deliveries"] == before["deliveries"] + 1
            and charge["package"] == "delivered"
        )
        for state, zone in (
            ("FOOD_PICKUP", "restaurant"),
            ("FOOD_DELIVERY", "customer"),
            ("CHARGING", "home"),
        ):
            assert any(
                s["state"] == state
                and s["landed"]
                and math.dist(s["position"][:2], s["zones"][zone]) < 1.5
                for s in samples
            ), state
        assert any(
            s["package"] == "onboard" and s["state"] == "NAVIGATE_TO_CUSTOMER"
            for s in samples
        )
        ordered = [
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
        ]
        recorded = iter(charge["logs"])
        assert all(state in recorded for state in ordered), charge["logs"]
        expect(page.locator("#notice-text")).to_have_text(
            "Simulated battery fully charged.", timeout=int(timeout * 1000)
        )
        assert (
            samples[-1]["state"] == "MISSION_COMPLETED"
            and samples[-1]["battery"] == 100
        )
        browser.close()
        print("Live delivery, three touchdowns, popup and full charge verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8080")
    parser.add_argument("--timeout", type=int, default=420)
    parser.add_argument(
        "--channel", help="Installed browser channel, for example chrome"
    )
    args = parser.parse_args()
    verify(args.url, args.timeout, args.channel)
