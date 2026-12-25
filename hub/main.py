"""SmartRoom-Hub: the room hub that runs on a Raspberry Pi."""
import argparse
import json
import queue
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bus import MqttBus
from core import SCENES, CommandError, Room
from sim import SimNode, seed_history
from store import Store

HERE = Path(__file__).resolve().parent
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/room.js": ("room.js", "text/javascript; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/demo.js": ("demo.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


class Hub:
    def __init__(self, config, simulated, db_path):
        self.lock = threading.RLock()
        self.simulated = simulated
        self.link = simulated
        self.events = deque(maxlen=30)
        self.clients = set()
        self.last_saved = 0.0
        self.stopping = threading.Event()
        self.store = Store(db_path)
        self.room = Room(self._send, config.get("rules"), self._event)
        self.room.hour = lambda: time.localtime().tm_hour
        if simulated:
            seed_history(self.store, time.time())
            self.last_saved = time.time()
            self.node = SimNode(self.receive)
        else:
            self.bus = MqttBus(config, self.receive, self._link)

    def start(self):
        (self.node if self.simulated else self.bus).start()
        threading.Thread(target=self._ticker, daemon=True).start()

    def stop(self):
        self.stopping.set()
        (self.node if self.simulated else self.bus).stop()
        self.store.close()

    def _send(self, command):
        if self.simulated:
            # Scheduled separately so it never re-enters the thread holding the lock; delayed like a real network.
            threading.Timer(0.05, self.node.receive, (command,)).start()
        else:
            self.bus.send(command)

    def _event(self, kind, text):
        self.events.appendleft({"ts": int(time.time()), "kind": kind, "text": text})

    def _link(self, up, reason):
        with self.lock:
            if up != self.link:
                self._event("mqtt", f"MQTT {reason}")
            elif not up:
                print("MQTT:", reason)
            self.link = up
            if not up:
                self.room.node_status(False)
        self.broadcast()

    def receive(self, topic, data):
        now = time.time()
        with self.lock:
            if topic == "status":
                self.room.node_status(data == "online")
            elif topic == "state":
                self.room.node_state(data)
            elif topic == "telemetry":
                self.room.telemetry(data, now)
                s = self.room.sensors
                if now - self.last_saved >= 60 and (s["temp"] is not None or s["hum"] is not None):
                    self.last_saved = now
                    self.store.add(now, s["temp"], s["hum"])
            elif topic == "button":
                self.room.button(data.get("n"), now)
        self.broadcast()

    def command(self, body):
        with self.lock:
            if not self.room.online and not (isinstance(body, dict) and "auto" in body):
                raise ConnectionError("ESP32 is offline, command not sent")
            self.room.command(body, time.time())
        self.broadcast()

    def snapshot(self):
        with self.lock:
            return {**self.room.snapshot(time.time()), "mqtt": self.link, "simulated": self.simulated,
                    "events": list(self.events), "scenes": {k: v["name"] for k, v in SCENES.items()}}

    def _ticker(self):
        while not self.stopping.wait(1):
            with self.lock:
                before = (dict(self.room.light), self.room.fan)
                self.room.tick(time.time())
                changed = before != (self.room.light, self.room.fan)
            if changed:
                self.broadcast()

    def broadcast(self):
        data = json.dumps(self.snapshot(), ensure_ascii=False)
        with self.lock:
            for client in self.clients:
                # A slow client gets the latest state instead of a backlog.
                try:
                    client.get_nowait()
                except queue.Empty:
                    pass
                client.put_nowait(data)


def make_handler(hub):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 30

        def log_message(self, *_):
            pass

        def reply(self, code, body, kind="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in STATIC:
                name, kind = STATIC[url.path]
                self.reply(200, (HERE / "static" / name).read_bytes(), kind)
            elif url.path == "/api/state":
                self.reply(200, hub.snapshot())
            elif url.path == "/api/history":
                hours = parse_qs(url.query).get("hours", ["24"])[0]
                if hours not in ("1", "24", "168"):
                    self.reply(400, {"error": "hours must be 1, 24 or 168"})
                else:
                    self.reply(200, hub.store.history(time.time(), int(hours)))
            elif url.path == "/api/events":
                self.stream()
            else:
                self.reply(404, {"error": "not found"})

        def stream(self):
            inbox = queue.Queue(1)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            with hub.lock:
                hub.clients.add(inbox)
            try:
                self.wfile.write(f"data: {json.dumps(hub.snapshot(), ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
                while not hub.stopping.is_set():
                    try:
                        self.wfile.write(f"data: {inbox.get(timeout=10)}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": waiting\n\n")
                    self.wfile.flush()
            except OSError:
                pass  # the tab was closed
            finally:
                with hub.lock:
                    hub.clients.discard(inbox)

        def do_POST(self):
            # A request rejected before its body is read must close the connection.
            self.close_connection = True
            if self.path != "/api/command":
                return self.reply(404, {"error": "not found"})
            # Requiring application/json stops other sites from sending commands through the browser.
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, {"error": "application/json required"})
            length = self.headers.get("Content-Length", "")
            if not length.isdigit() or int(length) > 2048:
                return self.reply(413, {"error": "invalid request size"})
            try:
                hub.command(json.loads(self.rfile.read(int(length))))
            except ConnectionError as error:
                return self.reply(503, {"error": str(error)})
            except CommandError as error:
                return self.reply(400, {"error": str(error)})
            except ValueError:
                return self.reply(400, {"error": "invalid JSON"})
            self.reply(200, {"ok": True})

    return Handler


def load_config(path):
    config = {"mqtt_host": "127.0.0.1", "mqtt_port": 1883, "node": "room1",
              "http_host": "0.0.0.0", "http_port": 8080}
    if path.exists():
        config.update(json.loads(path.read_text(encoding="utf-8")))
    return config


def main():
    parser = argparse.ArgumentParser(description="SmartRoom-Hub")
    parser.add_argument("--sim", action="store_true", help="try it without a board or broker")
    parser.add_argument("--config", type=Path, default=HERE / "config.json")
    parser.add_argument("--port", type=int, help="web dashboard port")
    args = parser.parse_args()
    if not args.sim and not args.config.exists():
        parser.error(f"{args.config} not found. Copy config.example.json or try --sim.")
    config = load_config(args.config)
    if args.sim:
        config["http_host"] = "127.0.0.1"
    hub = Hub(config, args.sim, ":memory:" if args.sim else HERE / "smartroom.db")
    port = args.port or config["http_port"]
    server = ThreadingHTTPServer((config["http_host"], port), make_handler(hub))
    server.daemon_threads = True
    hub.start()
    print(f"Dashboard: http://localhost:{port}" + ("  (simulation)" if args.sim else ""), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        hub.stop()
        server.server_close()


if __name__ == "__main__":
    main()
