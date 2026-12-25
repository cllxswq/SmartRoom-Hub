// Odanın izometrik çizimi. Işık, fan, gün ışığı ve hareket gerçek duruma göre değişir.
window.Room = (() => {
  const S = 40, C = S * Math.cos(Math.PI / 6), H = S / 2;
  const at = (x, y, z) => [(x - y) * C, (x + y) * H - z * S].map(n => +n.toFixed(1));
  const poly = (points, fill, extra = "") => `<polygon points="${points.map(p => at(...p)).join(" ")}" fill="${fill}" ${extra}/>`;
  // Düzlem yardımcıları: içerik oda biriminde (z yukarı) çizilir.
  const onFloor = (z, inner) => `<g transform="matrix(${C} ${H} ${-C} ${H} 0 ${-z * S})">${inner}</g>`;
  const facingY = (y, inner) => `<g transform="matrix(${C} ${H} 0 ${-S} ${-C * y} ${H * y})">${inner}</g>`;
  const facingX = (x, inner) => `<g transform="matrix(${-C} ${H} 0 ${-S} ${C * x} ${H * x})">${inner}</g>`;
  const rect = (x, y, w, h, fill, extra = "") => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" ${extra}/>`;
  const box = (x, y, z, w, d, h, [top, front, side]) =>
    poly([[x, y + d, z], [x + w, y + d, z], [x + w, y + d, z + h], [x, y + d, z + h]], front) +
    poly([[x + w, y, z], [x + w, y + d, z], [x + w, y + d, z + h], [x + w, y, z + h]], side) +
    poly([[x, y, z + h], [x + w, y, z + h], [x + w, y + d, z + h], [x, y + d, z + h]], top);

  const WOOD = ["#d9a77c", "#b98459", "#a06f49"], WHITE = ["#f4f6fa", "#d4dbe8", "#bdc7d9"];
  const DARK = ["#46526b", "#333d53", "#293246"], TEAL = ["#3fb9a5", "#2b9384", "#227a6d"];
  const TALL = 6.4;
  const OUTLINE = [[0, 10, 0], [10, 10, 0], [10, 0, 0], [10, 0, TALL], [0, 0, TALL], [0, 10, TALL]];
  const LAMP = at(1.1, 1.1, 4.95), ESP = at(3.5, 1.7, 2.45), FAN = [8.7, 1.5, 3.5];

  function build() {
    let boards = "";
    for (let y = 1; y < 10; y++) boards += `<path d="M0 ${y}H10" stroke="#a87752" stroke-width=".04"/>`;
    const base = [
      box(0, 0, -0.35, 10, 10, 0.35, ["#c8946b", "#6d4a35", "#5b3d2c"]),
      onFloor(0, boards),
      poly([[0, 0, 0], [0, 10, 0], [0, 10, TALL], [0, 0, TALL]], "#93a7c9"),
      poly([[0, 0, 0], [10, 0, 0], [10, 0, TALL], [0, 0, TALL]], "#aebfdb"),
      facingX(0, rect(0, 0, 10, 0.3, "#dfe6f1")), facingY(0, rect(0, 0, 10, 0.3, "#eef2f8")),
      // Halı
      onFloor(0.02, `<circle cx="5.4" cy="6" r="2.9" fill="#2f6f73"/><circle cx="5.4" cy="6" r="2.45" fill="none" stroke="#8fd3c4" stroke-width=".12"/>`),
      // Raf, Raspberry Pi ve kitaplar
      box(2.3, 0, 4.2, 2.1, 0.7, 0.12, WOOD),
      box(3.6, 0.15, 4.32, 0.14, 0.45, 0.8, ["#ff9d7a", "#e46e4b", "#c65837"]), box(3.76, 0.15, 4.32, 0.16, 0.45, 0.65, ["#ffd98a", "#e6b450", "#c99a3c"]), box(3.95, 0.15, 4.32, 0.14, 0.45, 0.75, TEAL),
      box(2.5, 0.15, 4.32, 0.85, 0.45, 0.2, ["#59d18c", "#2f9e62", "#258552"]),
      // Tablo
      facingY(0.02, rect(7.5, 4.3, 1.7, 1.35, "#f4f6fa") + rect(7.62, 4.42, 1.46, 1.11, "#24476b") + `<path d="M7.62 4.42l.5.6.35-.35.61.6V4.42z" fill="#e8896b"/><circle cx="7.98" cy="5.22" r=".14" fill="#ffd98a"/>`),
      // Yatak
      box(0.15, 4, 0, 2.9, 5.7, 0.55, WOOD), box(0.2, 4.05, 0.55, 2.8, 5.6, 0.45, WHITE),
      box(0.2, 5.8, 0.6, 2.85, 3.9, 0.5, TEAL), box(0.6, 4.2, 1, 2, 1.1, 0.25, WHITE),
      // Lambader
      onFloor(0.02, `<circle cx="1.1" cy="1.1" r=".55" fill="#293246"/>`), box(1.05, 1.05, 0, 0.1, 0.1, 4.5, DARK),
      // Masa
      box(3, 0.3, 0, 0.18, 2, 2.2, WOOD), box(9.3, 0.3, 0, 0.18, 2, 2.2, WOOD), box(3, 0.3, 2.2, 6.5, 2, 0.16, WOOD),
      box(5.4, 0.7, 2.36, 0.9, 0.5, 0.08, DARK), box(5.75, 0.8, 2.4, 0.2, 0.15, 0.4, DARK), box(4.5, 0.75, 2.75, 2.7, 0.14, 1.65, DARK),
      box(5, 1.5, 2.36, 1.6, 0.5, 0.07, WHITE), box(6.85, 1.6, 2.36, 0.22, 0.3, 0.08, WHITE),
      box(3.2, 1.3, 2.36, 0.65, 0.4, 0.1, ["#3a4a6b", "#1f2940", "#1a2236"]),
      // Fan gövdesi
      box(8.3, 1.1, 2.36, 0.8, 0.6, 0.1, DARK), box(8.63, 1.35, 2.4, 0.14, 0.12, 0.9, DARK),
      // Bitki
      box(8.9, 8.6, 0, 0.8, 0.8, 0.75, ["#6d4a35", "#e8896b", "#cf7356"]),
    ].join("");
    const [px, py] = at(9.3, 9, 0.75);
    const plant = [-52, -28, -6, 18, 42].map((a, i) => `<ellipse cx="0" cy="-32" rx="9" ry="34" fill="${i % 2 ? "#3aa876" : "#2b8a60"}" transform="translate(${px} ${py}) rotate(${a})"/>`).join("");
    const [cx, cy] = at(5.9, 6.9, 0);
    const cat = `<g class="cat" fill="#e59a55"><path d="M${cx - 34} ${cy}q-4-26 24-28 26-2 34 14 6 14-4 14z"/><circle cx="${cx + 22}" cy="${cy - 11}" r="12"/><path d="M${cx + 12} ${cy - 17}l2-13 8 7zM${cx + 24} ${cy - 22}l9-7 1 12z"/><path d="M${cx + 16} ${cy - 10}q3 3 6 0M${cx + 25} ${cy - 10}q3 3 6 0" fill="none" stroke="#6b3d18" stroke-width="1.6"/><path d="M${cx - 32} ${cy - 2}q20 8 44-2" fill="none" stroke="#c97b38" stroke-width="7" stroke-linecap="round"/></g>`;
    const [sx, sy] = at(5.6, 3.7, 0);
    const chair = `<g transform="translate(${sx} ${sy})"><path d="M0-6V-40M-24 2 0-10 24 2" stroke="#293246" stroke-width="6" fill="none" stroke-linecap="round"/><ellipse cy="-46" rx="30" ry="14" fill="#333d53"/></g>`;
    const person = `<g class="fade" id="r-person" transform="translate(${sx} ${sy})"><path d="M-20-50q-4-58 20-60 24 2 20 60-20 12-40 0z" fill="#f0b64c"/><circle cy="-126" r="18" fill="#e0a77f"/><path d="M-19-122q-4-26 19-26 23 0 19 26-6-12-19-10-13-2-19 10z" fill="#3a2a25"/><path d="M16-92q22 0 26-16" stroke="#dca03a" stroke-width="10" fill="none" stroke-linecap="round"/></g>`;
    const chairBack = `<path d="M${sx - 26} ${sy - 50}q0-34 24-34 26 0 28 34-26 14-52 0z" fill="#46526b"/>`;

    let blades = "";
    for (let a = 0; a < 360; a += 72) blades += `<path d="M0 0Q.12.42.42.62.62.4.36.12z" fill="#8fd3c4" transform="rotate(${a})"/>`;
    const fan = facingY(FAN[1], `<g transform="translate(${FAN[0]} ${FAN[2]})"><circle r=".82" fill="#101624" fill-opacity=".45" stroke="#d4dbe8" stroke-width=".07"/><g id="r-blades">${blades}</g><circle r=".8" id="r-blur" fill="#8fd3c4" opacity="0"/><circle r=".13" fill="#f4f6fa"/></g>`);

    const stars = [[3.6, 5], [4.3, 4.4], [5.4, 5.1], [6.3, 4.7], [4.8, 3.7]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".035" fill="#fff"/>`).join("");
    const windowPane = facingX(0.02, rect(3, 2.4, 4, 3.2, "#eef2f8") + rect(3.18, 2.58, 3.64, 2.84, "#8fd0ff", 'id="r-sky"') +
      `<g id="r-stars">${stars}<circle cx="6.1" cy="4.6" r=".32" fill="#f7f1d8"/></g><circle id="r-sun" cx="4.2" cy="4.6" r=".38" fill="#ffe7a0"/>` +
      `<path d="M3.18 2.58h3.64v.5l-.5.3-.4-.2-.5.5-.7-.4-.6.5-.5-.5-.44.2z" fill="#26395c"/>` + rect(4.94, 2.58, 0.12, 2.84, "#eef2f8") + rect(3.18, 3.95, 3.64, 0.1, "#eef2f8"));

    const screen = facingY(0.9, rect(4.6, 2.86, 2.5, 1.44, "#0d2b2a") +
      `<g transform="translate(5.85 0) scale(1 -1)" text-anchor="middle" font-family="system-ui, sans-serif"><text id="r-label" y="-3.92" font-size=".22" fill="#8fd3c4"></text><text id="r-value" y="-3.22" font-size=".62" font-weight="700" fill="#e9fff9"></text></g>` +
      rect(4.6, 2.86, 2.5, 0.09, "#35c9ae", 'id="r-progress"'));

    return `<svg class="scene" viewBox="-400 -285 800 735" role="img" aria-label="Odanın canlı görünümü">
      <defs>
        <clipPath id="r-clip"><polygon points="${OUTLINE.map(p => at(...p)).join(" ")}"/></clipPath>
        <radialGradient id="r-wide"><stop class="lampstop" offset="0" stop-opacity=".95"/><stop class="lampstop" offset=".35" stop-opacity=".45"/><stop class="lampstop" offset="1" stop-opacity="0"/></radialGradient>
        <linearGradient id="r-day" x1="0" x2="1"><stop offset="0" stop-color="#fff3cf"/><stop offset="1" stop-color="#fff3cf" stop-opacity="0"/></linearGradient>
      </defs>
      ${base}
      <g id="r-daylight" class="fade" style="mix-blend-mode:soft-light">${poly([[3.1, 4, 0], [3.1, 8, 0], [9, 10, 0], [9, 5.5, 0]], "url(#r-day)")}</g>
      ${cat}${plant}${chair}${person}${chairBack}${fan}
      <polygon id="r-dark" class="fade" points="${[[0, 10, -.35], [10, 10, -.35], [10, 0, -.35], [10, 0, TALL], [0, 0, TALL], [0, 10, TALL]].map(p => at(...p)).join(" ")}" fill="#141b3c" style="mix-blend-mode:multiply"/>
      ${windowPane}${screen}
      <g class="glow" id="r-glow"><g clip-path="url(#r-clip)">
        <circle cx="${LAMP[0]}" cy="${LAMP[1]}" r="520" fill="url(#r-wide)" opacity=".75"/>
        <circle cx="${LAMP[0]}" cy="${LAMP[1]}" r="190" fill="url(#r-wide)" opacity=".8"/>
        ${onFloor(0.03, `<circle cx="2.6" cy="2.6" r="5" fill="url(#r-wide)" opacity=".6"/>`)}
        ${facingY(0.04, `<ellipse cx="5.9" cy="3.6" rx="3" ry="1.7" fill="url(#r-wide)" opacity=".7"/>`)}
      </g></g>
      <circle class="hit" id="r-lamp" cx="${LAMP[0]}" cy="${LAMP[1]}" r="21" fill="#dfe6f1"/>
      <g id="r-bulb" class="fade" pointer-events="none"><circle cx="${LAMP[0]}" cy="${LAMP[1]}" r="21" class="lampfill"/><circle cx="${LAMP[0]}" cy="${LAMP[1]}" r="12" fill="#fff" opacity=".75"/></g>
      <g id="r-motion" class="fade" fill="none" stroke="#8fd3c4" stroke-width="2.5"><ellipse class="ring" cx="${sx}" cy="${sy}" rx="95" ry="55"/><ellipse class="ring" cx="${sx}" cy="${sy}" rx="95" ry="55"/></g>
      <circle id="r-led" cx="${ESP[0]}" cy="${ESP[1]}" r="3.5"/>
      <circle class="packet" id="r-packet" cx="${ESP[0]}" cy="${ESP[1]}" r="5" fill="#59f0c8"/>
      <circle cx="${at(3.1, .6, 4.45)[0]}" cy="${at(3.1, .6, 4.45)[1]}" r="2.5" fill="#ff5a4d"/>
      <rect class="hit" id="r-fan" x="${at(...FAN)[0] - 34}" y="${at(...FAN)[1] - 42}" width="68" height="90" fill="transparent"/>
    </svg>`;
  }

  const mix = (a, b, t) => "#" + [1, 3, 5].map(i => {
    const [p, q] = [a, b].map(c => parseInt(c.slice(i, i + 2), 16));
    return Math.round(p + (q - p) * t).toString(16).padStart(2, "0");
  }).join("");
  const sky = day => day < .35 ? mix("#0d1638", "#f08a5d", day / .35) : mix("#f08a5d", "#8fd0ff", Math.min(1, (day - .35) / .3));

  return function (host, { onLamp, onFan }) {
    host.innerHTML = build();
    const svg = host.firstElementChild;
    const $ = id => svg.querySelector("#r-" + id);
    const still = matchMedia("(prefers-reduced-motion: reduce)");
    let speed = 0, target = 0, angle = 0, last = 0, frame = 0, uptime = null;
    $("lamp").onclick = onLamp;
    $("fan").onclick = onFan;

    function spin(now) {
      const dt = Math.min(.05, (now - last) / 1000);
      last = now;
      speed += (target - speed) * Math.min(1, dt * 1.8);
      angle = (angle - speed * 9 * dt) % 360;
      $("blades").setAttribute("transform", `rotate(${angle.toFixed(1)})`);
      $("blur").setAttribute("opacity", (speed / 100 * .35).toFixed(2));
      frame = target || speed > .5 ? requestAnimationFrame(spin) : 0;
    }

    return function update(s) {
      const day = (s.sensors.lux ?? 55) / 100, lit = s.light.on && s.online;
      svg.setAttribute("class", "scene" + (lit ? " " + s.light.effect : ""));
      svg.style.setProperty("--lamp", s.light.color);
      $("dark").style.opacity = .92 - day * .92;
      $("daylight").style.opacity = day;
      $("sky").setAttribute("fill", sky(day));
      $("stars").setAttribute("opacity", Math.max(0, 1 - day * 3));
      $("sun").setAttribute("opacity", Math.min(1, Math.max(0, day * 2 - .6)));
      $("glow").style.opacity = lit ? (.25 + s.light.brightness / 100 * .75) * (1 - day * .45) : 0;
      $("bulb").style.opacity = lit ? 1 : 0;
      $("person").style.opacity = s.sensors.motion ? 1 : 0;
      $("motion").style.opacity = s.sensors.motion ? 1 : 0;
      $("led").setAttribute("fill", s.online ? "#59f0c8" : "#ff5a4d");
      if (s.online && s.sensors.uptime !== uptime && !still.matches) {
        uptime = s.sensors.uptime;
        const p = $("packet");
        p.classList.remove("go");
        p.getBoundingClientRect();
        p.classList.add("go");
      }
      target = s.online ? s.fan : 0;
      if (target && !frame && !still.matches) { last = performance.now(); frame = requestAnimationFrame(spin); }
      const f = s.focus;
      $("label").textContent = f.left ? "ODAK MODU" : "ODA";
      $("value").textContent = f.left ? App.clock(f.left) : s.sensors.temp == null ? "–" : s.sensors.temp.toFixed(1).replace(".", ",") + "°";
      $("progress").setAttribute("width", f.left ? 2.5 * f.left / f.total : 0);
    };
  };
})();
