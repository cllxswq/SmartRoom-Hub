import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from core import FOCUS_DONE_S, CommandError, Room
from main import Hub, make_handler
from store import Store


class RoomCase(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.room = Room(self.sent.append)
        self.room.node_status(True)

    def sense(self, now, temp=22.0, lux=80, motion=False):
        self.room.telemetry({"temp": temp, "hum": 45, "lux": lux, "motion": motion}, now)


class FanTests(RoomCase):
    def test_hysteresis(self):
        self.sense(0, temp=26.5)
        self.assertEqual(self.room.fan, 0)
        self.sense(5, temp=27.0)
        self.assertEqual(self.room.fan, 40)
        self.sense(10, temp=26.0)
        self.assertEqual(self.room.fan, 40)
        self.sense(15, temp=25.4)
        self.assertEqual(self.room.fan, 0)

    def test_full_speed_when_hot(self):
        self.sense(0, temp=35)
        self.assertEqual(self.room.fan, 100)

    def test_manual_choice_pauses_automation(self):
        self.sense(0, temp=29)
        self.room.command({"fan": 0}, 1)
        self.sense(800, temp=29)
        self.assertEqual(self.room.fan, 0)
        self.sense(902, temp=29)
        self.assertGreater(self.room.fan, 0)

    def test_broken_sensor_changes_nothing(self):
        self.sense(0, temp=29)
        fan = self.room.fan
        for bad in (None, "29", True, float("nan")):
            self.sense(5, temp=bad)
            self.assertEqual(self.room.fan, fan)
            self.assertIsNone(self.room.sensors["temp"])


class MotionTests(RoomCase):
    def test_light_on_in_dark_then_off(self):
        self.sense(0, lux=10, motion=True)
        self.assertTrue(self.room.light["on"])
        self.sense(299, lux=60)
        self.assertTrue(self.room.light["on"])
        self.sense(300, lux=60)
        self.assertFalse(self.room.light["on"])

    def test_no_light_in_daylight(self):
        self.sense(0, lux=70, motion=True)
        self.assertFalse(self.room.light["on"])

    def test_night_is_dim(self):
        self.room.hour = lambda: 2
        self.sense(0, lux=5, motion=True)
        self.assertEqual(self.room.light["brightness"], 25)

    def test_manual_light_is_never_turned_off(self):
        self.room.command({"light": {"on": True}}, 0)
        self.sense(5000, lux=5)
        self.assertTrue(self.room.light["on"])

    def test_wall_button_pauses_automation(self):
        self.room.button(1, 0)
        self.sense(1, lux=5, motion=True)
        self.assertFalse(self.room.light["on"])

    def test_night_window_crosses_midnight(self):
        self.assertEqual([h for h in range(24) if self.room.is_night(h)], [0, 1, 2, 3, 4, 5, 6, 23])


class FocusTests(RoomCase):
    def test_finish_celebrates_then_restores(self):
        self.room.command({"light": {"on": True, "color": "#112233"}}, 0)
        self.room.command({"focus": 1}, 1)
        self.assertEqual(self.room.snapshot(31)["focus"], {"left": 30, "total": 60})
        self.room.tick(61)
        self.assertEqual(self.room.light["effect"], "breathe")
        self.room.tick(61 + FOCUS_DONE_S)
        self.assertEqual((self.room.light["color"], self.room.light["effect"]), ("#112233", "solid"))

    def test_light_changed_during_focus_survives(self):
        self.room.command({"focus": 1}, 0)
        self.room.command({"light": {"color": "#aabbcc"}}, 10)
        self.room.tick(60)
        self.room.tick(60 + FOCUS_DONE_S)
        self.assertEqual((self.room.light["color"], self.room.light["effect"]), ("#aabbcc", "solid"))

    def test_touching_light_during_celebration(self):
        self.room.command({"focus": 1}, 0)
        self.room.tick(60)
        self.room.command({"light": {"on": True, "brightness": 30}}, 62)
        self.assertEqual((self.room.light["color"], self.room.light["effect"]), ("#fff1d6", "solid"))

    def test_restart_keeps_original_light(self):
        self.room.command({"focus": 5}, 0)
        self.room.command({"focus": 10}, 5)
        self.room.command({"focus": 0}, 10)
        self.assertFalse(self.room.light["on"])

    def test_button_toggles(self):
        self.room.button(3, 0)
        self.assertIsNotNone(self.room.focus_until)
        self.room.button(3, 5)
        self.assertIsNone(self.room.focus_until)


class CommandTests(RoomCase):
    def test_rejects_bad_commands_without_sending(self):
        bad = [None, [], {}, {"x": 1}, {"fan": 101}, {"fan": True}, {"fan": "5"}, {"light": {}},
               {"light": {"color": "red"}}, {"light": {"brightness": 0}}, {"light": {"effect": "x"}},
               {"light": {"evil": 1}}, {"scene": "none"}, {"scene": []}, {"focus": 1441}, {"focus": False},
               {"auto": {"x": True}}, {"auto": {"fan": 1}}, {"fan": 1, "focus": 1}]
        for body in bad:
            with self.subTest(body=body), self.assertRaises(CommandError):
                self.room.command(body, 0)
        self.assertEqual(self.sent, [])

    def test_scene_is_remembered_until_light_changes(self):
        self.room.command({"scene": "movie"}, 0)
        self.assertEqual(self.room.scene, "movie")
        self.room.command({"light": {"brightness": 50}}, 1)
        self.assertIsNone(self.room.scene)


class StoreTests(unittest.TestCase):
    def test_buckets_and_cleanup(self):
        store = Store(":memory:")
        store.add(1000, 10, 40)
        now = 40 * 86400
        store.add(now - 60, 20, 50)
        store.add(now - 1, 22, None)
        self.assertEqual(sum(1 for _ in store.db.execute("SELECT 1 FROM samples")), 2)
        rows = store.history(now, 24)["rows"]
        self.assertEqual(rows[-1][1:], (21.0, 50.0))
        store.close()


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hub = Hub({"node": "room1"}, True, ":memory:")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.hub))
        cls.server.daemon_threads = True
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.hub.start()
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.hub.stop()

    def post(self, body, kind="application/json"):
        request = urllib.request.Request(self.base + "/api/command", body.encode(), {"Content-Type": kind})
        try:
            with urllib.request.urlopen(request, timeout=5) as reply:
                return reply.status
        except urllib.error.HTTPError as error:
            with error:
                return error.code

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as reply:
            return reply.read()

    def test_command_reaches_state(self):
        self.assertEqual(self.post('{"fan": 70}'), 200)
        self.assertEqual(json.loads(self.get("/api/state"))["fan"], 70)

    def test_refuses_foreign_and_broken_requests(self):
        self.assertEqual(self.post('{"fan": 1}', "text/plain"), 415)
        self.assertEqual(self.post("{"), 400)
        self.assertEqual(self.post('{"fan": 999}'), 400)
        self.assertEqual(self.post(" " * 3000), 413)

    def test_static_files_and_history(self):
        for path in ("/", "/app.js", "/room.js", "/demo.js", "/style.css"):
            self.assertTrue(self.get(path))
        self.assertGreater(len(json.loads(self.get("/api/history?hours=24"))["rows"]), 100)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get("/../core.py")
        caught.exception.close()

    def test_event_stream_sends_state_first(self):
        with urllib.request.urlopen(self.base + "/api/events", timeout=5) as stream:
            self.assertIn("sensors", json.loads(stream.readline()[6:]))


if __name__ == "__main__":
    unittest.main()
