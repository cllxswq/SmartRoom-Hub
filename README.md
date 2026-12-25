<p align="center">
  <a href="https://cllxswq.github.io/SmartRoom-Hub/hub/static/?demo"><img src="docs/room.gif" width="640" alt="Isometric room: the sun sets, the lamp turns on when motion is detected, focus mode starts, the fan spins and the light changes color"></a>
</p>

<h1 align="center">SmartRoom-Hub</h1>

<p align="center">
  A smart room built with a Raspberry Pi and an ESP32. The room on the dashboard is a live view of the real one.
</p>

<p align="center">
  <b><a href="https://cllxswq.github.io/SmartRoom-Hub/hub/static/?demo">Try the live demo</a></b> ·
  <a href="#try-it-without-a-board">Try it without a board</a> ·
  <a href="#setup">Setup</a> ·
  <a href="#limitations">Limitations</a>
</p>

Turn on the light and the lamp in the drawing lights up. Speed up the fan and its blades spin faster. When it gets dark, stars appear in the window. You can also click the lamp and the fan right in the drawing.

No cloud, no account. Everything stays on your home network.

> **Status: in active development.** The hub, dashboard and MQTT communication have been tested end to end with a simulated ESP32, and the ESP32 code compiles. Testing on real boards and on a Raspberry Pi is next.

![Web dashboard with simulated data](docs/panel.png)

## What does it do?

| Feature | How it works |
|---|---|
| **Smart fan** | Turns on at 27 °C, speeds up as it gets warmer, turns off below 25.5 °C |
| **Motion light** | Turns on when the room is dark and there is motion, off after 5 minutes without motion |
| **Night dimming** | Between 23:00 and 07:00 the automatic light is dim and warm |
| **Focus mode** | A focus light stays on for the whole session, then breathes green for 10 seconds and returns to the previous light |
| **Scenes** | Work, Movie, Sunset, Party, Night, All off |
| **History** | Temperature and humidity are kept for 30 days, with 1 hour, 24 hour and 7 day charts |

**You have the last word.** Change the light or fan by hand and the automation leaves that device alone for 15 minutes.
**Works even if the Pi is off.** The light and fan buttons are wired straight to the ESP32.

## System

![The ESP32 sends readings to the Raspberry Pi over MQTT, and the browser follows the dashboard live](docs/system.svg)

| MQTT topic | Direction | Example |
|---|---|---|
| `smartroom/room1/telemetry` | ESP32 → Pi | `{"temp":24.6,"hum":45,"lux":62,"motion":true,"rssi":-56,"uptime":840}` |
| `smartroom/room1/state` | ESP32 → Pi | `{"light":{"on":true,"color":"#ff6a2b","brightness":60,"effect":"breathe"},"fan":40}` |
| `smartroom/room1/set` | Pi → ESP32 | `{"fan":70}` |
| `smartroom/room1/button` | ESP32 → Pi | `{"n":3}` |
| `smartroom/room1/status` | ESP32 → Pi | `online`; the broker publishes `offline` if the connection drops |

## Try it without a board

```
cd hub
python3 main.py --sim
```

On Windows: `py main.py --sim`. Then open <http://localhost:8080>. No extra packages needed. A simulated day lasts 4 minutes, so wait for nightfall.

## Wiring

![ESP32 wiring diagram](docs/wiring.svg)

| Pin | Part |
|---|---|
| 13, 14, 27 | Light, fan and focus buttons > GND |
| 25, 26, 33 | R, G, B legs of a common-cathode RGB LED (220 Ω each) |
| 32 | IRLZ44N MOSFET gate (220 Ω in series, 10 kΩ to GND) > 5V fan |
| 4 | DHT22 module |
| 23 | PIR (HC-SR501) |
| 34 | LDR and 10 kΩ voltage divider |

- Don't power the fan from an ESP32 pin or from 3V3. Use a separate 5V supply and join the grounds.
- The striped end of the 1N5819 diode faces the 5V side.
- Not every part is required. Set missing sensors to `0` at the top of `room_node.ino`.
- For a common-anode LED, set `COMMON_ANODE 1` and connect the long leg to 3V3 instead of GND.

## Setup

### 1. Raspberry Pi

```
git clone https://github.com/cllxswq/SmartRoom-Hub.git
cd SmartRoom-Hub
bash deploy/install.sh
```

The script installs Mosquitto with a password, sets up the hub as a service that starts at boot, and finally prints the dashboard address and the MQTT details for your ESP32.

> Careful if you already have Mosquitto installed: the script adds a setting that disables passwordless access on port 1883 and restarts Mosquitto. Older devices that connect without a password will stop working. If you have your own 1883 configuration, merge it first.

### 2. ESP32

1. Install the **esp32** (Espressif, 3.x) board package in the Arduino IDE.
2. From the library manager, install **PubSubClient**, **ArduinoJson** (7.x) and **DHT sensor library** (Adafruit).
3. Copy `firmware/room_node/secrets.example.h` to `secrets.h` in the same folder and fill it in.
4. Select **ESP32 Dev Module** as the board and upload `room_node.ino`.

`secrets.h` and `config.json` are ignored by git, so your passwords never end up in the repo.

### 3. Settings

Temperature thresholds, night hours and wait times are in `hub/config.json`. After changing them: `sudo systemctl restart smartroom-hub`

If something goes wrong, check the logs: `journalctl -u smartroom-hub -f`

## Limitations

- The dashboard has no password, so anyone on the same network can use it. Don't expose port 8080 or 1883 on your router. To open it only from the Pi, set `"http_host": "127.0.0.1"`.
- MQTT traffic travels unencrypted on your home network (no TLS).
- Ambient light is a relative 0-100 value, not lux. Tune the `dark_lux_pct` threshold for your own room.
- A PIR detects motion, not presence. If you sit perfectly still, the light may turn off.
- While MQTT is unreachable, reconnection attempts can delay the buttons by a few seconds.
- Only one room node is supported for now.

## Test

```
cd hub
pip install -r requirements.txt
python3 -m unittest -v
```

To try your own broker without an ESP32: `python3 sim.py --host <pi-address> --user smartroom --password <password>`

---

The room images were taken from the program itself, with simulated data.
