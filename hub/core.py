"""The brain of the room: state, scenes, automation rules and focus mode.

This file knows nothing about networks, files or clocks. Time comes in as `now`
and commands go out through `send`, so every rule can be tested without a board.
"""
import math

DEFAULT_RULES = {
    "fan_on_c": 27.0,             # the fan turns on at this temperature
    "fan_off_c": 25.5,            # and off below this one (prevents on/off flicker)
    "fan_max_c": 31.0,            # full fan speed at this temperature
    "dark_lux_pct": 30,           # the room is dark below this light percentage
    "motion_off_s": 300,          # light turns off after this long without motion
    "night_from": 23,
    "night_to": 7,
    "night_max_brightness": 25,   # upper limit for the automatic light at night
    "override_s": 900,            # automation waits this long after a manual change
}

SCENES = {
    "work": {"name": "Work", "light": {"on": True, "color": "#fff1d6", "brightness": 100, "effect": "solid"}},
    "movie": {"name": "Movie", "light": {"on": True, "color": "#5b3dff", "brightness": 22, "effect": "solid"}},
    "sunset": {"name": "Sunset", "light": {"on": True, "color": "#ff6a2b", "brightness": 60, "effect": "breathe"}},
    "party": {"name": "Party", "light": {"on": True, "color": "#ff2bd6", "brightness": 90, "effect": "rainbow"}},
    "night": {"name": "Night", "light": {"on": True, "color": "#ff7a30", "brightness": 8, "effect": "solid"}, "fan": 0},
    "off": {"name": "All off", "light": {"on": False}, "fan": 0},
}

FOCUS_LIGHT = {"on": True, "color": "#7fe8d2", "brightness": 80, "effect": "solid"}
FOCUS_DONE_LIGHT = {"on": True, "color": "#2bff88", "brightness": 100, "effect": "breathe"}
FOCUS_DONE_S = 10
EFFECTS = ("solid", "breathe", "rainbow")
AUTOMATIONS = ("fan", "motion", "night")


class CommandError(ValueError):
    """Invalid command from the dashboard."""


def number(value, low, high, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise CommandError(f"{what} must be a number")
    if not low <= value <= high:
        raise CommandError(f"{what} must be between {low} and {high}")
    return int(value)


def clean_light(raw):
    """Rejects unknown fields and bad values before they reach the board."""
    if not isinstance(raw, dict) or not raw:
        raise CommandError("the light command is empty")
    out = {}
    for key, value in raw.items():
        if key == "on":
            if not isinstance(value, bool):
                raise CommandError("on must be true/false")
            out[key] = value
        elif key == "color":
            digits = value[1:] if isinstance(value, str) else ""
            if len(digits) != 6 or value[0] != "#" or any(c not in "0123456789abcdefABCDEF" for c in digits):
                raise CommandError("color must look like #rrggbb")
            out[key] = value.lower()
        elif key == "brightness":
            out[key] = number(value, 1, 100, "brightness")
        elif key == "effect":
            if value not in EFFECTS:
                raise CommandError("unknown effect")
            out[key] = value
        else:
            raise CommandError(f"unknown field: {key}")
    return out


class Room:
    def __init__(self, send, rules=None, on_event=None):
        self.send = send
        self.rules = {**DEFAULT_RULES, **(rules or {})}
        if not self.rules["fan_off_c"] < self.rules["fan_on_c"] < self.rules["fan_max_c"]:
            raise ValueError("must satisfy fan_off_c < fan_on_c < fan_max_c")
        self.on_event = on_event or (lambda kind, text: None)
        self.online = False
        self.sensors = {"temp": None, "hum": None, "lux": None, "motion": None, "rssi": None, "uptime": None}
        self.light = {"on": False, "color": "#fff1d6", "brightness": 60, "effect": "solid"}
        self.fan = 0
        self.scene = None
        self.auto = {name: True for name in AUTOMATIONS}
        self.hold = {"light": 0.0, "fan": 0.0}
        self.last_motion = None
        self.auto_lit = False
        self.focus_until = None
        self.focus_total = 0
        self.celebrate_until = None
        self.before_focus = None

    # ---- From the ESP32 ----
    def node_status(self, online):
        if online != self.online:
            self.online = online
            self.on_event("node", "ESP32 connected" if online else "ESP32 disconnected")

    def node_state(self, state):
        """The real state reported by the board always overrides our guess."""
        light = state.get("light")
        if isinstance(light, dict):
            for key, value in light.items():
                try:
                    self.light.update(clean_light({key: value}))
                except CommandError:
                    pass
        fan = state.get("fan")
        if isinstance(fan, int) and not isinstance(fan, bool) and 0 <= fan <= 100:
            self.fan = fan

    def telemetry(self, data, now):
        for key in self.sensors:
            value = data.get(key)
            if key == "motion":
                self.sensors[key] = value if isinstance(value, bool) else None
            else:
                ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                self.sensors[key] = value if ok else None
        if self.sensors["motion"]:
            self.last_motion = now
        self.run_rules(now)

    def button(self, n, now):
        """The board handles buttons 1 and 2 itself; we only pause the automation."""
        if n == 1:
            self._manual("light", now)
            self.on_event("button", "Button 1: light")
        elif n == 2:
            self._manual("fan", now)
            self.on_event("button", "Button 2: fan")
        elif n == 3:
            self.stop_focus(now) if self.focus_until else self.start_focus(25, now)

    # ---- From the dashboard ----
    def command(self, body, now):
        if not isinstance(body, dict) or len(body) != 1:
            raise CommandError("send exactly one command")
        kind, value = next(iter(body.items()))
        if kind == "light":
            patch = clean_light(value)
            self._manual("light", now)
            self._set_light(patch)
        elif kind == "fan":
            speed = number(value, 0, 100, "fan speed")
            self._manual("fan", now)
            self._set_fan(speed)
        elif kind == "scene":
            if not isinstance(value, str) or value not in SCENES:
                raise CommandError("unknown scene")
            scene = SCENES[value]
            self._manual("light", now)
            self._set_light(scene["light"])
            if "fan" in scene:
                self._manual("fan", now)
                self._set_fan(scene["fan"])
            self.scene = value
            self.on_event("scene", f"Scene: {scene['name']}")
        elif kind == "auto":
            if not isinstance(value, dict) or not value:
                raise CommandError("the automation command is empty")
            for name, enabled in value.items():
                if name not in AUTOMATIONS or not isinstance(enabled, bool):
                    raise CommandError("unknown automation")
            self.auto.update(value)
            # Someone who turns an automation on expects it to act right away.
            if value.get("fan"):
                self.hold["fan"] = 0.0
            if value.get("motion"):
                self.hold["light"] = 0.0
            self.run_rules(now)
        elif kind == "focus":
            if value == 0 and not isinstance(value, bool):
                self.stop_focus(now)
            else:
                self.start_focus(number(value, 1, 1440, "duration"), now)
        else:
            raise CommandError("unknown command")

    # ---- Focus mode ----
    def start_focus(self, minutes, now):
        if self.focus_until is None and self.celebrate_until is None:
            self.before_focus = dict(self.light)
        self.celebrate_until = None
        self.focus_total = minutes * 60
        self.focus_until = now + self.focus_total
        self._set_light(FOCUS_LIGHT)
        self.on_event("focus", f"Focus mode started: {minutes} min")

    def stop_focus(self, now):
        if self.focus_until is None:
            return
        self.focus_until = None
        self._restore_light(now)
        self.on_event("focus", "Focus mode stopped")

    def _restore_light(self, now):
        if self.before_focus:
            self._set_light(self.before_focus)
        self.before_focus = None
        self.last_motion = now  # keep the restored light from turning off at once

    # ---- Rules ----
    def tick(self, now):
        if self.focus_until is not None and now >= self.focus_until:
            self.focus_until = None
            # If the light was changed by hand during focus, that is the light to return to.
            self.before_focus = self.before_focus or dict(self.light)
            self.celebrate_until = now + FOCUS_DONE_S
            self._set_light(FOCUS_DONE_LIGHT)
            self.on_event("focus", "Focus time is up")
        elif self.celebrate_until is not None and now >= self.celebrate_until:
            self.celebrate_until = None
            self._restore_light(now)
        self.run_rules(now)

    def is_night(self, hour):
        start, end = self.rules["night_from"], self.rules["night_to"]
        return start <= hour < end if start <= end else hour >= start or hour < end

    hour = staticmethod(lambda: 12)  # main.py plugs in the real clock

    def run_rules(self, now):
        if not self.online:
            return
        self._fan_rule(now)
        self._motion_rule(now)

    def _fan_rule(self, now):
        temp = self.sensors["temp"]
        if not self.auto["fan"] or now < self.hold["fan"] or temp is None:
            return
        on, off, top = (self.rules[k] for k in ("fan_on_c", "fan_off_c", "fan_max_c"))
        if temp <= off:
            target = 0
        elif temp >= on or self.fan:
            share = min(1.0, max(0.0, (temp - on) / (top - on)))
            target = 40 + round(share * 6) * 10  # 40-100%, in steps of ten
        else:
            target = 0
        if target != self.fan:
            if bool(target) != bool(self.fan):
                self.on_event("auto", f"{temp:.1f} °C: fan {'on' if target else 'off'}")
            self._set_fan(target)

    def _motion_rule(self, now):
        busy = self.focus_until is not None or self.celebrate_until is not None
        if not self.auto["motion"] or busy or now < self.hold["light"]:
            return
        lux = self.sensors["lux"]
        dark = lux is not None and lux < self.rules["dark_lux_pct"]
        if self.sensors["motion"] and dark and not self.light["on"]:
            light = {"on": True, "color": "#ffd9a0", "brightness": 80, "effect": "solid"}
            if self.auto["night"] and self.is_night(self.hour()):
                light.update(color="#ff7a30", brightness=self.rules["night_max_brightness"])
            self._set_light(light)
            self.auto_lit = True
            self.on_event("auto", "Motion in the dark: light on")
        elif self.auto_lit and self.light["on"] and self.last_motion is not None \
                and now - self.last_motion >= self.rules["motion_off_s"]:
            self._set_light({"on": False})
            self.auto_lit = False
            self.on_event("auto", "No motion: light off")

    # ---- Shared ----
    def _manual(self, device, now):
        self.hold[device] = now + self.rules["override_s"]
        self.scene = None
        if device == "light":
            self.auto_lit = False
            if self.celebrate_until is not None:
                self.light.update(self.before_focus)  # do not let the celebration color stick
                self.celebrate_until = None
            # A light picked by hand must not be overwritten when focus ends.
            self.before_focus = None

    def _set_light(self, patch):
        self.light.update(patch)
        self.scene = None
        self.send({"light": dict(self.light)})

    def _set_fan(self, speed):
        self.fan = speed
        self.send({"fan": speed})

    def snapshot(self, now):
        return {
            "online": self.online,
            "sensors": dict(self.sensors),
            "light": dict(self.light),
            "fan": self.fan,
            "scene": self.scene,
            "auto": dict(self.auto),
            "hold": {k: max(0, round(v - now)) for k, v in self.hold.items()},
            "focus": {
                "left": max(0, math.ceil(self.focus_until - now)) if self.focus_until is not None else 0,
                "total": self.focus_total if self.focus_until is not None else 0,
            },
        }
