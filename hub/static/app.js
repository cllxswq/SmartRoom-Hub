const $ = id => document.getElementById(id);
const App = window.App = {
  clock: s => (s >= 3600 ? Math.floor(s / 3600) + ":" : "") + String(Math.floor(s / 60) % 60).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"),
};
const COLORS = { "#fff1d6": "Warm white", "#ff6a2b": "Orange", "#ff2bd6": "Pink", "#5b3dff": "Purple", "#2b9dff": "Blue", "#2bff88": "Green" };
const AUTOS = {
  fan: ["Smart fan", "Turns on and speeds up with the temperature"],
  motion: ["Motion light", "Turns on in the dark, off when nobody is around"],
  night: ["Night dimming", "Automatic light is dim and warm at night"],
};
const decimal = (n, d = 1) => n.toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });

// ---- Server ----
const live = {
  subscribe(callback) {
    const source = new EventSource("api/events");
    source.onmessage = e => callback(JSON.parse(e.data));
    source.onerror = () => { chip("Can't reach the hub", "bad"); setTimeout(() => source.readyState === 2 && live.subscribe(callback), 5000); source.readyState === 2 && source.close(); };
  },
  async command(body) {
    const reply = await fetch("api/command", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!reply.ok) throw new Error((await reply.json()).error);
  },
  async history(hours) {
    const reply = await fetch("api/history?hours=" + hours);
    if (!reply.ok) throw new Error("Could not load history");
    return reply.json();
  },
};
const server = location.hostname.endsWith(".github.io") || new URLSearchParams(location.search).has("demo") ? Demo() : live;

let state = null, toastTimer;
async function send(body) {
  try {
    await server.command(body);
  } catch (error) {
    $("toast").textContent = error instanceof TypeError ? "Can't reach the hub" : error.message;
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $("toast").hidden = true; }, 4000);
    if (state) render(state);
  }
}
function chip(text, kind) { $("link").textContent = text; $("link").className = "chip " + kind; }

// ---- Controls ----
const toggleLight = () => state && send({ light: { on: !state.light.on } });
const toggleFan = () => state && send({ fan: state.fan ? 0 : 60 });
const drawRoom = Room($("room"), { onLamp: toggleLight, onFan: toggleFan });
$("light-on").onclick = toggleLight;
$("fan-on").onclick = toggleFan;

for (const [color, name] of Object.entries(COLORS)) {
  const b = document.createElement("button");
  b.style.setProperty("--c", color);
  b.dataset.v = color;
  b.title = b.ariaLabel = name;
  b.onclick = () => send({ light: { on: true, color, effect: state?.light.effect === "rainbow" ? "solid" : state?.light.effect ?? "solid" } });
  $("swatches").append(b);
}
const picker = Object.assign(document.createElement("input"), { type: "color", title: "Custom color", ariaLabel: "Custom color" });
picker.onchange = () => send({ light: { on: true, color: picker.value, effect: "solid" } });
$("swatches").append(picker);

for (const [id, make] of [["brightness", v => ({ light: { on: true, brightness: v } })], ["fan", v => ({ fan: v })]]) {
  const input = $(id);
  input.oninput = () => { input.dataset.busy = 1; $("o-" + id).textContent = input.value + "%"; };
  input.onchange = () => { delete input.dataset.busy; send(make(+input.value)); };
}
$("effects").onclick = e => e.target.dataset.v && send({ light: { on: true, effect: e.target.dataset.v } });
$("focus-form").onsubmit = e => { e.preventDefault(); send({ focus: +$("focus-min").value }); };
$("focus-stop").onclick = () => send({ focus: 0 });

for (const [key, [name, hint]] of Object.entries(AUTOS)) {
  const row = document.createElement("div");
  row.innerHTML = `<span><b>${name}</b><small>${hint}</small></span><button class="switch" role="switch" aria-label="${name}" id="auto-${key}"></button>`;
  row.lastElementChild.onclick = () => state && send({ auto: { [key]: !state.auto[key] } });
  $("autos").append(row);
}

// ---- Draw the state ----
const press = (box, value) => { for (const b of $(box).querySelectorAll("button")) b.setAttribute("aria-pressed", b.dataset.v === value); };
const setSlider = (id, value) => { if (!$(id).dataset.busy) { $(id).value = value; $("o-" + id).textContent = value + "%"; } };
const pause = (id, seconds) => { $(id).textContent = seconds ? `Set by hand, automation paused for ${Math.ceil(seconds / 60)} min` : ""; };

function render(s) {
  state = s;
  $("sim").hidden = !s.simulated;
  if (!s.mqtt) chip("No MQTT connection", "bad");
  else if (!s.online) chip("ESP32 offline", "bad");
  else chip("ESP32 online" + (s.sensors.rssi != null ? ` · ${s.sensors.rssi} dBm` : ""), "ok");
  const v = s.online ? s.sensors : {};
  $("v-temp").textContent = v.temp == null ? "–" : decimal(v.temp) + " °C";
  $("v-hum").textContent = v.hum == null ? "–" : Math.round(v.hum) + "%";
  $("v-lux").textContent = v.lux == null ? "–" : v.lux + "%";
  $("v-motion").textContent = v.motion == null ? "–" : v.motion ? "Yes" : "No";
  $("light-on").setAttribute("aria-checked", s.light.on);
  $("fan-on").setAttribute("aria-checked", s.fan > 0);
  setSlider("brightness", s.light.brightness);
  setSlider("fan", s.fan);
  press("effects", s.light.effect);
  press("swatches", s.light.effect === "rainbow" ? null : s.light.color);
  pause("hold-light", s.auto.motion && s.hold.light);
  pause("hold-fan", s.auto.fan && s.hold.fan);
  for (const key in AUTOS) $("auto-" + key).setAttribute("aria-checked", s.auto[key]);
  if (!$("scenes").children.length) for (const [key, name] of Object.entries(s.scenes)) {
    const b = Object.assign(document.createElement("button"), { textContent: name, onclick: () => send({ scene: key }) });
    b.dataset.v = key;
    $("scenes").append(b);
  }
  press("scenes", s.scene);
  $("events").replaceChildren(...s.events.map(e => {
    const li = document.createElement("li"), time = document.createElement("time");
    time.textContent = new Date(e.ts * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
    li.append(time, e.text);
    return li;
  }));
  focusEnd = s.focus.left ? Date.now() + s.focus.left * 1000 : 0;
  drawFocus();
  drawRoom(s);
}

let focusEnd = 0;
function drawFocus() {
  const left = focusEnd ? Math.max(0, Math.ceil((focusEnd - Date.now()) / 1000)) : 0, running = left > 0;
  $("focus-left").textContent = running ? App.clock(left) : "";
  $("focus-form").hidden = running;
  $("focus-stop").hidden = $("focus-bar").hidden = !running;
  if (running) $("focus-bar").firstElementChild.style.width = left / state.focus.total * 100 + "%";
  return left;
}
setInterval(() => { if (focusEnd) { state.focus.left = drawFocus(); drawRoom(state); } }, 1000);

// ---- Charts ----
let hours = 24, past = null;
const when = ts => new Date(ts * 1000).toLocaleString("en-GB", hours > 24 ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { hour: "2-digit", minute: "2-digit" });

function chart(id, column, color, unit) {
  const box = $(id), rows = past.rows.filter(r => r[column] != null);
  if (rows.length < 2) { box.innerHTML = '<p class="empty">Not enough measurements yet.</p>'; return; }
  const W = box.clientWidth, H = 190, L = 30, R = 46, T = 12, B = 24;
  const values = rows.map(r => r[column]);
  let low = Math.floor(Math.min(...values) - .5), high = Math.ceil(Math.max(...values) + .5);
  const tick = Math.max(1, Math.ceil((high - low) / 4));
  low = Math.floor(low / tick) * tick; high = Math.ceil(high / tick) * tick;
  const end = Date.now() / 1000, start = end - hours * 3600;
  const x = ts => L + Math.max(0, (ts - start) / (end - start)) * (W - L - R), y = v => T + (high - v) / (high - low) * (H - T - B);
  let grid = "", path = "";
  for (let v = low; v <= high; v += tick) grid += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  const marks = W < 420 ? 2 : 4;
  for (let i = 0; i <= marks; i++) grid += `<text x="${L + (W - L - R) * i / marks}" y="${H - 5}" text-anchor="${i ? i === marks ? "end" : "middle" : "start"}">${hours > 24 ? new Date((start + (end - start) * i / marks) * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : when(start + (end - start) * i / marks)}</text>`;
  // A gap in the data is a gap in the line.
  rows.forEach((r, i) => { path += (i && r[0] - rows[i - 1][0] <= Math.max(past.step * 2.5, 700) ? "L" : "M") + x(r[0]).toFixed(1) + " " + y(r[column]).toFixed(1); });
  const final = rows.at(-1);
  box.innerHTML = `<svg role="img" aria-label="${unit === "°C" ? "Temperature" : "Humidity"} chart, latest value ${decimal(final[column])}">${grid}<path class="line" stroke="${color}" d="${path}"/>
    <circle cx="${x(final[0])}" cy="${y(final[column])}" r="4" fill="${color}" stroke="var(--card)" stroke-width="2"/><text x="${x(final[0]) + 8}" y="${y(final[column]) + 4}" style="fill:var(--text);font-weight:600">${decimal(final[column])}</text>
    <g class="cross" visibility="hidden"><line stroke="var(--muted)" y1="${T}" y2="${H - B}"/><circle r="4.5" fill="${color}" stroke="var(--card)" stroke-width="2"/></g></svg><div class="tip" hidden></div>`;
  const cross = box.querySelector(".cross"), tip = box.querySelector(".tip");
  box.onpointermove = e => {
    const px = e.clientX - box.getBoundingClientRect().left;
    const r = rows.reduce((a, b) => Math.abs(x(b[0]) - px) < Math.abs(x(a[0]) - px) ? b : a);
    cross.setAttribute("visibility", "visible");
    cross.firstElementChild.setAttribute("transform", `translate(${x(r[0])})`);
    cross.lastElementChild.setAttribute("transform", `translate(${x(r[0])} ${y(r[column])})`);
    tip.hidden = false;
    tip.textContent = `${when(r[0])} · ${unit === "%" ? decimal(r[column]) + "%" : decimal(r[column]) + " " + unit}`;
    tip.style.left = Math.min(W - tip.offsetWidth, Math.max(0, x(r[0]) - tip.offsetWidth / 2)) + "px";
  };
  box.onpointerleave = () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; };
}
function drawCharts() {
  if (!past) return;
  chart("c-temp", 1, "var(--temp)", "°C");
  chart("c-hum", 2, "var(--hum)", "%");
  $("rows").innerHTML = past.rows.toReversed().map(r => `<tr><td>${when(r[0])}</td><td>${r[1] == null ? "–" : decimal(r[1])}</td><td>${r[2] == null ? "–" : decimal(r[2])}</td></tr>`).join("");
}
async function loadHistory() {
  try { past = await server.history(hours); drawCharts(); } catch { /* the connection badge already warns */ }
}
$("range").onclick = e => { if (e.target.dataset.v) { hours = +e.target.dataset.v; press("range", e.target.dataset.v); loadHistory(); } };
new ResizeObserver(drawCharts).observe($("c-temp"));
setInterval(loadHistory, 60000);

server.subscribe(render);
loadHistory();
