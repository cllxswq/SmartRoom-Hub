// SmartRoom-Hub room node
// Board: ESP32 Dev Module (esp32 package 3.x) | Serial monitor: 115200
// Libraries: PubSubClient, ArduinoJson 7, DHT sensor library (Adafruit)
//
// Set missing parts to 0: the dashboard shows no value for them.
#define HAS_DHT 1
#define HAS_PIR 1
#define HAS_LDR 1
#define COMMON_ANODE 0   // 1 if the RGB LED's long leg goes to 3V3

#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "secrets.h"
#if HAS_DHT
#include <DHT.h>
#endif

#define NODE "room1"
#define TOPIC(name) "smartroom/" NODE "/" name

const int PIN_BUTTON[3] = {13, 14, 27};  // light, fan, focus
const int PIN_RGB[3] = {25, 26, 33};
const int PIN_FAN = 32;                  // MOSFET gate
const int PIN_DHT = 4;
const int PIN_PIR = 23;
const int PIN_LDR = 34;                  // ADC1: also works while WiFi is on

const uint32_t DEBOUNCE_MS = 40;
const uint32_t TELEMETRY_MS = 5000;
const uint32_t RETRY_MS = 10000;

struct Light {
  bool on = false;
  uint8_t r = 255, g = 241, b = 214;
  uint8_t brightness = 60;  // 1-100
  enum Effect : uint8_t { SOLID, BREATHE, RAINBOW } effect = SOLID;
} light;
const char* EFFECT_NAMES[] = {"solid", "breathe", "rainbow"};
uint8_t fanSpeed = 0;  // 0-100

WiFiClient net;
PubSubClient mqtt(net);
#if HAS_DHT
DHT dht(PIN_DHT, DHT22);
#endif

struct Button {
  bool stable = HIGH, last = HIGH;
  uint32_t changed = 0;
} buttons[3];

uint32_t lastTelemetry = 0, lastWifiTry = 0, lastMqttTry = 0;
bool motionSent = false;

// ---------- Outputs ----------

void writeChannel(int i, float value) {  // value: 0-1
  uint32_t duty = lroundf(value * value * 4095);  // curve close to how the eye sees brightness
#if COMMON_ANODE
  duty = 4095 - duty;
#endif
  ledcWrite(PIN_RGB[i], duty);
}

void renderLight() {
  float level = light.on ? light.brightness / 100.0f : 0;
  float rgb[3] = {light.r / 255.0f, light.g / 255.0f, light.b / 255.0f};
  if (light.effect == Light::BREATHE) {
    level *= 0.55f + 0.45f * sinf((millis() % 4000) / 4000.0f * TWO_PI);
  } else if (light.effect == Light::RAINBOW) {
    float hue = (millis() % 8000) / 8000.0f * 6;
    for (int i = 0; i < 3; i++) {
      float d = fabsf(fmodf(hue + 6 - i * 2, 6) - 3);  // each color shifted by 120 degrees
      rgb[i] = constrain(d - 1, 0.0f, 1.0f);
    }
  }
  for (int i = 0; i < 3; i++) writeChannel(i, rgb[i] * level);
}

void renderFan() {
  ledcWrite(PIN_FAN, fanSpeed * 1023 / 100);
}

// ---------- MQTT ----------

void publishState() {
  char color[8];
  snprintf(color, sizeof color, "#%02x%02x%02x", light.r, light.g, light.b);
  JsonDocument doc;
  doc["light"]["on"] = light.on;
  doc["light"]["color"] = color;
  doc["light"]["brightness"] = light.brightness;
  doc["light"]["effect"] = EFFECT_NAMES[light.effect];
  doc["fan"] = fanSpeed;
  char out[200];
  serializeJson(doc, out, sizeof out);
  mqtt.publish(TOPIC("state"), out, true);
}

void publishTelemetry() {
  JsonDocument doc;
#if HAS_DHT
  float t = dht.readTemperature(), h = dht.readHumidity();
  if (!isnan(t)) doc["temp"] = roundf(t * 10) / 10;
  if (!isnan(h)) doc["hum"] = roundf(h * 10) / 10;
#endif
#if HAS_LDR
  doc["lux"] = analogRead(PIN_LDR) * 100 / 4095;  // relative light 0-100, not lux
#endif
#if HAS_PIR
  motionSent = digitalRead(PIN_PIR);
  doc["motion"] = motionSent;
#endif
  doc["rssi"] = WiFi.RSSI();
  doc["uptime"] = millis() / 1000;
  char out[200];
  serializeJson(doc, out, sizeof out);
  mqtt.publish(TOPIC("telemetry"), out);
  lastTelemetry = millis();
}

void onCommand(char*, byte* payload, unsigned int length) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, length)) return;

  JsonObject l = doc["light"];
  if (!l.isNull()) {
    if (l["on"].is<bool>()) light.on = l["on"];
    if (l["brightness"].is<int>()) light.brightness = constrain(l["brightness"].as<int>(), 1, 100);
    const char* color = l["color"] | "";
    unsigned r, g, b;
    if (strlen(color) == 7 && sscanf(color, "#%2x%2x%2x", &r, &g, &b) == 3) {
      light.r = r; light.g = g; light.b = b;
    }
    const char* effect = l["effect"] | "";
    for (int i = 0; i < 3; i++)
      if (!strcmp(effect, EFFECT_NAMES[i])) light.effect = (Light::Effect)i;
  }
  if (doc["fan"].is<int>()) {
    fanSpeed = constrain(doc["fan"].as<int>(), 0, 100);
    renderFan();
  }
  publishState();
}

void keepConnected() {
  uint32_t now = millis();
  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastWifiTry > RETRY_MS) {
      lastWifiTry = now;
      WiFi.disconnect();
      WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    }
    return;
  }
  if (mqtt.connected() || (lastMqttTry && now - lastMqttTry < RETRY_MS)) return;
  // If the board disappears, the broker publishes "offline" for us.
  if (mqtt.connect("smartroom-" NODE, MQTT_USER, MQTT_PASSWORD, TOPIC("status"), 1, true, "offline")) {
    mqtt.publish(TOPIC("status"), "online", true);
    mqtt.subscribe(TOPIC("set"), 1);
    publishState();
    publishTelemetry();
    Serial.println("MQTT connected");
  } else {
    Serial.printf("MQTT error: %d\n", mqtt.state());
  }
  lastMqttTry = millis();
}

// ---------- Buttons ----------

void pressed(int i) {
  // Light and fan are wired to the board: they work even when the Pi or WiFi is down.
  if (i == 0) {
    light.on = !light.on;
  } else if (i == 1) {
    fanSpeed = fanSpeed == 0 ? 40 : fanSpeed < 70 ? 70 : fanSpeed < 100 ? 100 : 0;
    renderFan();
  }
  char msg[12];
  snprintf(msg, sizeof msg, "{\"n\":%d}", i + 1);
  mqtt.publish(TOPIC("button"), msg);  // button first, so the hub pauses its automation
  if (i < 2) publishState();
}

void readButtons() {
  uint32_t now = millis();
  for (int i = 0; i < 3; i++) {
    Button& b = buttons[i];
    bool level = digitalRead(PIN_BUTTON[i]);
    if (level != b.last) {
      b.last = level;
      b.changed = now;
    }
    if (level != b.stable && now - b.changed > DEBOUNCE_MS) {
      b.stable = level;
      if (level == LOW) pressed(i);
    }
  }
}

// ---------- Main flow ----------

void setup() {
  Serial.begin(115200);
  for (int pin : PIN_RGB) ledcAttach(pin, 5000, 12);
  ledcAttach(PIN_FAN, 25000, 10);  // 25 kHz: no fan whine
  renderLight();
  renderFan();
  for (int pin : PIN_BUTTON) pinMode(pin, INPUT_PULLUP);
#if HAS_PIR
  pinMode(PIN_PIR, INPUT);
#endif
#if HAS_DHT
  dht.begin();
#endif

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  net.setConnectionTimeout(2000);  // keep the buttons from freezing for long when the Pi is off
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setSocketTimeout(2);
  mqtt.setKeepAlive(15);
  mqtt.setCallback(onCommand);
}

void loop() {
  readButtons();
  renderLight();
  keepConnected();
  mqtt.loop();
  if (mqtt.connected()) {
    bool moved = false;
#if HAS_PIR
    moved = digitalRead(PIN_PIR) && !motionSent;  // do not hold motion back for 5 s
#endif
    if (moved || millis() - lastTelemetry > TELEMETRY_MS) publishTelemetry();
  }
  delay(5);
}
