"""Sahte ESP32: kart olmadan hub'ı ve paneli denemek için.

Hub içinde:      python main.py --sim
Gerçek MQTT ile: python sim.py --host 127.0.0.1 --user smartroom --password ...
"""
import argparse
import json
import math
import random
import threading
import time

DAY_S = 240  # simülasyonda bir gün 4 dakika sürer


class SimNode:
    def __init__(self, publish):
        self.publish = publish
        self.light = {"on": False, "color": "#fff1d6", "brightness": 60, "effect": "solid"}
        self.fan = 0
        self.temp = 26.0
        self.started = time.monotonic()
        self.running = threading.Event()

    def start(self):
        self.running.set()
        self.publish("status", "online")
        self._state()
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self.running.clear()

    def receive(self, command):
        if isinstance(command.get("light"), dict):
            self.light.update(command["light"])
        if isinstance(command.get("fan"), int):
            self.fan = command["fan"]
        self._state()

    def _state(self):
        self.publish("state", {"light": dict(self.light), "fan": self.fan})

    def sample(self, elapsed):
        day = math.sin(elapsed / DAY_S * 2 * math.pi + 0.6)
        target = 27.2 + 2.6 * day - self.fan * 0.028
        self.temp += (target - self.temp) * 0.06
        return {
            "temp": round(self.temp + random.uniform(-0.05, 0.05), 1),
            "hum": round(46 - 7 * day + random.uniform(-0.3, 0.3), 1),
            "lux": max(2, min(100, round(48 + 52 * day))),
            "motion": elapsed % 60 < 35,
            "rssi": round(-54 + 4 * math.sin(elapsed / 9)),
            "uptime": int(elapsed),
        }

    def _loop(self):
        while self.running.is_set():
            self.publish("telemetry", self.sample(time.monotonic() - self.started))
            time.sleep(2)


def seed_history(store, now):
    """Panelin grafikleri boş açılmasın diye 24 saatlik uydurma geçmiş."""
    rng = random.Random(7)
    for minute in range(24 * 60, 0, -5):
        ts = now - minute * 60
        hour = time.localtime(ts).tm_hour + time.localtime(ts).tm_min / 60
        warm = math.sin((hour - 9) / 24 * 2 * math.pi)
        store.add(ts, 25.2 + 2.4 * warm + rng.uniform(-0.15, 0.15), 47 - 8 * warm + rng.uniform(-0.6, 0.6))


def main():
    import paho.mqtt.client as mqtt

    parser = argparse.ArgumentParser(description="MQTT üzerinden sahte ESP32")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--node", default="room1")
    parser.add_argument("--user")
    parser.add_argument("--password")
    args = parser.parse_args()
    root = f"smartroom/{args.node}/"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"fake-{args.node}")
    if args.user:
        client.username_pw_set(args.user, args.password)

    def publish(topic, data):
        payload = data if isinstance(data, str) else json.dumps(data)
        client.publish(root + topic, payload, retain=topic in ("status", "state"))

    node = SimNode(publish)
    client.will_set(root + "status", "offline", retain=True)
    client.on_message = lambda _c, _u, msg: node.receive(json.loads(msg.payload))

    def connected(c, _u, _f, reason, _p):
        print("MQTT:", reason)
        if not reason.is_failure:
            c.subscribe(root + "set", 1)
            publish("status", "online")

    client.on_connect = connected
    client.connect(args.host, args.port, keepalive=15)
    client.loop_start()
    node.start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        client.publish(root + "status", "offline", retain=True).wait_for_publish(2)
        client.disconnect()


if __name__ == "__main__":
    main()
