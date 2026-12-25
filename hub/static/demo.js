// Sunucusuz tanıtım (GitHub Pages ya da ?demo). Gerçek kurallar hub/core.py içindedir,
// burada yalnızca panelin gezilebilmesi için küçük bir taklidi çalışır.
window.Demo = function () {
  const scenes = {
    calisma: ["Çalışma", { on: true, color: "#fff1d6", brightness: 100, effect: "solid" }],
    film: ["Film", { on: true, color: "#5b3dff", brightness: 22, effect: "solid" }],
    gunbatimi: ["Gün batımı", { on: true, color: "#ff6a2b", brightness: 60, effect: "breathe" }],
    parti: ["Parti", { on: true, color: "#ff2bd6", brightness: 90, effect: "rainbow" }],
    gece: ["Gece", { on: true, color: "#ff7a30", brightness: 8, effect: "solid" }, 0],
    kapali: ["Hepsi kapalı", { on: false }, 0],
  };
  const s = {
    online: true, mqtt: true, simulated: true, sensors: {}, fan: 0, scene: null,
    light: { on: false, color: "#fff1d6", brightness: 60, effect: "solid" },
    auto: { fan: true, motion: true, night: true }, hold: { light: 0, fan: 0 }, focus: { left: 0, total: 0 },
    events: [], scenes: Object.fromEntries(Object.entries(scenes).map(([k, v]) => [k, v[0]])),
  };
  let temp = 26.4, t = 95, notify = () => {}, before = null;
  const until = { light: 0, fan: 0, focus: 0 };
  const log = text => { s.events = [{ ts: Date.now() / 1000, text }, ...s.events].slice(0, 30); };
  const hold = d => { until[d] = Date.now() + 9e5; };

  function step() {
    const day = Math.sin(t / 240 * 2 * Math.PI + .6), now = Date.now();
    if (t % 2 === 0) {
      temp += (27.2 + 2.6 * day - s.fan * .028 - temp) * .06;
      s.sensors = { temp: +temp.toFixed(1), hum: +(46 - 7 * day).toFixed(1), lux: Math.max(2, Math.round(48 + 52 * day)), motion: t % 60 < 35, rssi: -56, uptime: t };
    }
    t++;
    for (const d of ["light", "fan"]) s.hold[d] = Math.max(0, Math.round((until[d] - now) / 1000));
    if (s.focus.left) {
      s.focus.left = Math.max(0, Math.ceil((until.focus - now) / 1000));
      if (!s.focus.left) { Object.assign(s.light, before); log("Odak süresi tamamlandı"); }
    }
    if (s.auto.fan && !s.hold.fan) {
      const next = temp <= 25.5 ? 0 : temp >= 27 || s.fan ? 40 + Math.round(Math.min(1, Math.max(0, (temp - 27) / 4)) * 6) * 10 : 0;
      if (!next !== !s.fan) log(`${temp.toFixed(1)} °C: fan ${next ? "açıldı" : "kapandı"}`);
      s.fan = next;
    }
    if (s.auto.motion && !s.hold.light && !s.focus.left && s.sensors.motion && s.sensors.lux < 30 && !s.light.on) {
      Object.assign(s.light, { on: true, color: "#ffd9a0", brightness: 80, effect: "solid" });
      log("Karanlıkta hareket: ışık açıldı");
    }
    notify(structuredClone(s));
  }

  return {
    subscribe(callback) { notify = callback; log("ESP32 bağlandı"); step(); setInterval(step, 1000); },
    async command(body) {
      const [kind, value] = Object.entries(body)[0];
      if (kind === "light") { Object.assign(s.light, value); s.scene = null; hold("light"); }
      if (kind === "fan") { s.fan = value; hold("fan"); }
      if (kind === "auto") { Object.assign(s.auto, value); if (value.fan) until.fan = 0; if (value.motion) until.light = 0; }
      if (kind === "scene") {
        const [name, light, fan] = scenes[value];
        Object.assign(s.light, light); hold("light"); s.scene = value;
        if (fan !== undefined) { s.fan = fan; hold("fan"); }
        log("Sahne: " + name);
      }
      if (kind === "focus" && value) {
        if (!s.focus.left) before = { ...s.light };
        until.focus = Date.now() + value * 6e4;
        s.focus = { left: value * 60, total: value * 60 }; s.scene = null;
        Object.assign(s.light, { on: true, color: "#7fe8d2", brightness: 80, effect: "solid" });
        log(`Odak modu başladı: ${value} dk`);
      } else if (kind === "focus" && s.focus.left) {
        s.focus = { left: 0, total: 0 }; Object.assign(s.light, before); log("Odak modu durduruldu");
      }
      notify(structuredClone(s));
    },
    async history(hours) {
      const step = Math.max(60, hours * 25), now = Math.floor(Date.now() / 1000 / step) * step, rows = [];
      for (let ts = now - hours * 3600 + step; ts <= now; ts += step) {
        const d = new Date(ts * 1000), warm = Math.sin((d.getHours() + d.getMinutes() / 60 - 9) / 24 * 2 * Math.PI);
        const noise = Math.sin(ts / 700) * .15 + Math.sin(ts / 1900) * .2;
        rows.push([ts, +(25.2 + 2.4 * warm + noise).toFixed(2), +(47 - 8 * warm - noise * 3).toFixed(1)]);
      }
      return { step, rows };
    },
  };
};
