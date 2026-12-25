"""MQTT connection.

Topics (node = room1):
  smartroom/room1/status     online | offline      (retained, last will)
  smartroom/room1/state      {"light":{...},"fan":0} (retained)
  smartroom/room1/telemetry  {"temp":24.1,...}
  smartroom/room1/button     {"n":1}
  smartroom/room1/set        hub -> ESP32 command
"""
import json


class MqttBus:
    def __init__(self, config, on_message, on_link):
        import paho.mqtt.client as mqtt

        self.root = f"smartroom/{config['node']}/"
        self.on_message = on_message
        self.on_link = on_link
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"smartroom-hub-{config['node']}")
        if config.get("mqtt_user"):
            self.client.username_pw_set(config["mqtt_user"], config.get("mqtt_password"))
        self.client.on_connect = self._connected
        self.client.on_disconnect = lambda *_: self.on_link(False, "disconnected")
        self.client.on_message = self._message
        self.client.reconnect_delay_set(1, 30)
        self.address = (config["mqtt_host"], config["mqtt_port"])

    def start(self):
        # Connects even if the broker comes up later.
        self.client.connect_async(*self.address, keepalive=30)
        self.client.loop_start()

    def stop(self):
        self.client.disconnect()
        self.client.loop_stop()

    def send(self, command):
        # Do not queue commands while offline: old ones must not be applied all at once later.
        if self.client.is_connected():
            self.client.publish(self.root + "set", json.dumps(command), qos=1)

    def _connected(self, client, _userdata, _flags, reason, _props):
        if reason.is_failure:
            self.on_link(False, str(reason))
            return
        client.subscribe([(self.root + t, 1) for t in ("status", "state", "telemetry", "button")])
        self.on_link(True, "connected")

    def _message(self, _client, _userdata, msg):
        topic = msg.topic[len(self.root):]
        # An old button press must not be replayed when the hub restarts.
        if topic == "button" and msg.retain:
            return
        try:
            text = msg.payload.decode("utf-8")
            data = text if topic == "status" else json.loads(text)
        except ValueError:
            return
        if topic == "status" or isinstance(data, dict):
            self.on_message(topic, data)
