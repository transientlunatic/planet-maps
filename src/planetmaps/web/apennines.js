/* Draws the sheet: raster relief underneath, everything else as SVG with D3. */
(async () => {
  const S = SHEET, M = { l: 74, r: 74, t: 190, b: 250 };
  const W = S.width + M.l + M.r, H = S.height + M.t + M.b;
  await document.fonts.ready;
  await loadFonts();

  const svg = newSheet(W, H);
  const frame = svg.append("g").attr("transform", `translate(${M.l},${M.t})`);
  frame.append("clipPath").attr("id", "neat").append("rect").attr("width", S.width).attr("height", S.height);
  const map = frame.append("g").attr("clip-path", "url(#neat)");
  const layer = name => map.append("g").attr("class", "layer-" + name);

  const base = layer("base").append("image").attr("width", S.width).attr("height", S.height)
    .attr("preserveAspectRatio", "none").attr("href", BASE.mare);
  const ct = layer("contours").attr("fill", "none").attr("stroke", "#8a5a32");
  ct.append("path").attr("d", S.contours.minor).attr("stroke-width", .45).attr("opacity", .5);
  ct.append("path").attr("d", S.contours.index).attr("stroke-width", 1.05).attr("opacity", .65);

  const path = d3.line();
  layer("graticule").selectAll("path").data(S.graticule).join("path").attr("d", d => path(d.pts))
    .attr("fill", "none").attr("stroke", "#4a4a4a").attr("stroke-width", .6)
    .attr("stroke-dasharray", "2 5").attr("opacity", .6);

  const grid = layer("grid");
  for (let e = 50; e < S.ekm; e += 50)
    grid.append("line").attr("class", "grid").attr("x1", e * S.scale).attr("x2", e * S.scale).attr("y1", 0).attr("y2", S.height);
  for (let n = 50; n < S.nkm; n += 50)
    grid.append("line").attr("class", "grid").attr("y1", S.height - n * S.scale).attr("y2", S.height - n * S.scale).attr("x1", 0).attr("x2", S.width);

  /* ---- names, placed most important first; a name that would collide is left out ---- */
  const labels = layer("names");
  const placed = [];
  const hits = b => placed.some(p => overlap(p, b));
  const claim = el => { const b = el.getBBox(); placed.push(b); return b; };

  S.curves.forEach((c, i) => {
    labels.append("path").attr("id", "curve" + i).attr("d", d3.line().curve(d3.curveBasis)(c.pts)).attr("fill", "none");
    const t = labels.append("text").attr("class", c.cls);
    t.append("textPath").attr("href", "#curve" + i).attr("startOffset", "50%").attr("text-anchor", "middle").text(c.text);
    const n = t.node().getNumberOfChars();
    for (let k = 0; k < n; k++) { const e = t.node().getExtentOfChar(k); placed.push(e); }
  });

  const symbols = layer("symbols");
  for (const s of S.sites) {
    const g = symbols.append("g").attr("transform", `translate(${s.x},${s.y})`);
    g.append("circle").attr("r", 7).attr("class", "site");
    g.append("circle").attr("r", 2).attr("fill", "#a4232b");
    placed.push({ x: s.x - 8, y: s.y - 8, width: 16, height: 16 });
  }

  function place(d, cls, text, spots, sub) {
    for (const [dx, dy, anchor] of spots) {
      const t = labels.append("text").attr("class", cls).attr("x", d.x + dx).attr("y", d.y + dy)
        .attr("text-anchor", anchor).text(text);
      if (sub) t.append("tspan").attr("class", "sub").attr("x", d.x + dx).attr("dy", "1.15em").text(sub);
      const b = t.node().getBBox();
      if (!hits(b) && b.x > 3 && b.y > 3 && b.x + b.width < S.width - 3 && b.y + b.height < S.height - 3) {
        claim(t.node());
        return t;
      }
      t.remove();
    }
    return null;
  }
  const around = r => [[r, 4, "start"], [-r, 4, "end"], [0, -r - 2, "middle"], [0, r + 10, "middle"],
    [r * .7, -r * .7, "start"], [r * .7, r + 4, "start"], [-r * .7, -r * .7, "end"]];

  for (const s of S.sites) place(s, "sitename", s.name, around(11), s.sub);

  const peaks = S.features.filter(f => f.spot).sort((a, b) => b.d - a.d)
    .filter(f => f.kind === "Mons");
  const spotAt = (x, y) => {
    symbols.append("path").attr("d", `M${x},${y - 4.5}L${x + 4.2},${y + 3}L${x - 4.2},${y + 3}Z`).attr("class", "peak");
    placed.push({ x: x - 5, y: y - 5, width: 10, height: 10 });
  };
  for (const f of peaks)
    if (place({ x: f.spot[0], y: f.spot[1] }, "mons", f.name, around(8), `${f.spot[2]} m`)) spotAt(f.spot[0], f.spot[1]);
  if (!peaks.some(f => Math.hypot(f.spot[0] - S.high.x, f.spot[1] - S.high.y) < 12)) {
    spotAt(S.high.x, S.high.y);
    place(S.high, "height", `${S.high.h} m`, around(8));
  }

  const rank = f => ({ Crater: 3, Sinus: 5, Lacus: 4, Palus: 4, Promontorium: 2, Rima: 2.5, Rimae: 2.5, Dorsum: 2, Vallis: 2 }[f.kind] || 0);
  const named = S.features.filter(f => rank(f) && !(f.kind === "Sinus" && f.name === "Sinus Aestuum"))
    .sort((a, b) => (b.d >= 30) - (a.d >= 30) || b.d - a.d || rank(b) - rank(a));
  for (const f of named) {
    const r = f.d / 2 * S.scale;
    if (f.kind === "Crater") {
      if (f.d < 5) continue;
      if (f.d >= 30) place(f, "crater big", f.name, [[0, 6, "middle"], [0, -r * .4, "middle"], [0, r + 16, "middle"], [-12, 6, "start"], [8, -r - 6, "start"], [12, 6, "end"]]);
      else place(f, f.d >= 12 ? "crater" : "crater tiny", f.name, around(Math.max(r, 4) + 3));
    } else if (["Lacus", "Palus", "Sinus"].includes(f.kind)) {
      place(f, "lake", f.name, [[0, 0, "middle"], [0, 22, "middle"], [0, -22, "middle"]]);
    } else {
      place(f, "line", f.name, [[0, 0, "middle"], [0, 14, "middle"], [0, -14, "middle"], [18, 4, "start"], [-18, 4, "end"]]);
    }
  }

  /* ---- neatline, grid numbers, degrees ---- */
  frame.append("rect").attr("width", S.width).attr("height", S.height).attr("fill", "none").attr("stroke", "#222").attr("stroke-width", 1.2);
  frame.append("rect").attr("x", -30).attr("y", -30).attr("width", S.width + 60).attr("height", S.height + 60)
    .attr("fill", "none").attr("stroke", "#222").attr("stroke-width", 3);
  const margin = frame.append("g").attr("class", "margin");
  for (let e = 0; e <= S.ekm; e += 50)
    for (const y of [-7, S.height + 15])
      margin.append("text").attr("x", e * S.scale).attr("y", y).attr("text-anchor", "middle").attr("class", "gridno").text(String(e).padStart(3, "0"));
  for (let n = 0; n <= S.nkm; n += 50)
    for (const x of [-15, S.width + 15])
      margin.append("text").attr("x", x).attr("y", S.height - n * S.scale + 4).attr("text-anchor", "middle").attr("class", "gridno").text(String(n).padStart(3, "0"));
  for (const g of S.graticule) {
    const lab = g.kind === "lat" ? `${g.v}°N` : g.v === 0 ? "0°" : `${Math.abs(g.v)}°${g.v < 0 ? "W" : "E"}`;
    for (let i = 1; i < g.pts.length; i++) {
      const [a, b] = [g.pts[i - 1], g.pts[i]], k = g.kind === "lat" ? 0 : 1;
      for (const edge of [0, g.kind === "lat" ? S.width : S.height]) {
        if ((a[k] - edge) * (b[k] - edge) > 0 || a[k] === b[k]) continue;
        const c = a[1 - k] + (edge - a[k]) / (b[k] - a[k]) * (b[1 - k] - a[1 - k]);
        if (g.kind === "lat") margin.append("text").attr("class", "deg").attr("text-anchor", "middle")
          .attr("transform", `translate(${edge ? edge + 46 : -46},${c}) rotate(${edge ? 90 : -90})`).attr("y", 4).text(lab);
        else margin.append("text").attr("class", "deg").attr("text-anchor", "middle").attr("x", c).attr("y", edge ? edge + 50 : -40).text(lab);
      }
    }
  }

  /* ---- title and key ---- */
  const text = textOn(svg);
  text(M.l - 30, 82, "title", "THE MOON");
  text(M.l - 30, 122, "subtitle", "Montes Apenninus and the Apollo 15 country");
  text(W - M.r + 30, 82, "sheetno", "Sheet 1", "end");
  text(W - M.r + 30, 122, "note", "Heights in metres from a 1737.4 km sphere. Contours every 200 m, heavier every 1000 m.", "end");

  const ky = M.t + S.height + 100;
  let x = M.l - 30;
  text(x, ky, "keyhead", "Height, metres");
  const heights = d3.range(-4000, 3000, 500);
  const col = d3.scaleLinear().domain(S.ramp.map(d => d[0])).range(S.ramp.map(d => d[1]));
  heights.forEach((h, i) => {
    svg.append("rect").attr("x", x + i * 40).attr("y", ky + 14).attr("width", 40).attr("height", 22).attr("fill", col(h + 250)).attr("stroke", "#555").attr("stroke-width", .4);
    if (i % 2 === 0) text(x + i * 40, ky + 54, "key", h, "middle");
  });
  x += 640;
  text(x, ky, "keyhead", "Key");
  const row = (i, j, draw, label) => {
    const g = svg.append("g").attr("transform", `translate(${x + j * 250},${ky + 26 + i * 30})`);
    draw(g);
    g.append("text").attr("x", 46).attr("y", 5).attr("class", "key").text(label);
  };
  row(0, 0, g => g.append("rect").attr("width", 34).attr("y", -9).attr("height", 18).attr("fill", "#b4c8d2"), "Mare (dark, smooth lava)");
  row(1, 0, g => g.append("path").attr("d", "M0,3C12,-9,22,9,34,-3").attr("fill", "none").attr("stroke", "#8a5a32").attr("stroke-width", 1.2), "Contour");
  row(2, 0, g => g.append("path").attr("d", "M17,-6L23,5L11,5Z").attr("class", "peak"), "Summit (from the height model)");
  row(0, 1, g => { g.append("circle").attr("cx", 17).attr("r", 7).attr("class", "site"); g.append("circle").attr("cx", 17).attr("r", 2).attr("fill", "#a4232b"); }, "Landing or impact site");
  row(1, 1, g => g.append("line").attr("x2", 34).attr("class", "grid"), "50 km grid");
  row(2, 1, g => g.append("line").attr("x2", 34).attr("stroke", "#4a4a4a").attr("stroke-dasharray", "2 5"), "5° latitude and longitude");

  x = W - M.r + 30 - 100 * S.scale;
  text(x, ky, "keyhead", "Kilometres");
  for (let i = 0; i < 4; i++)
    svg.append("rect").attr("x", x + i * 25 * S.scale).attr("y", ky + 16).attr("width", 25 * S.scale).attr("height", 10)
      .attr("fill", i % 2 ? "#fbf8f0" : "#222").attr("stroke", "#222");
  [0, 25, 50, 75, 100].forEach(k => text(x + k * S.scale, ky + 46, "key", k, "middle"));
  const a = S.sites[0];
  const ref = v => String(Math.floor(v)).padStart(3, "0");
  text(W - M.r + 30, ky + 78, "note", `Apollo 15: grid ${ref(a.east)} ${ref(a.north)}, ${a.h} m.`, "end");
  text(M.l - 30, H - 34, "credit", "Heights: LRO LOLA 118 m model. Mare outlines: from LRO camera (WAC) brightness, approximate. Names: IAU Gazetteer of Planetary Nomenclature. Data via USGS Astrogeology.");
  text(W - M.r + 30, H - 34, "credit", "Transverse Mercator, sphere. Relief lit from the north-west, heights ×2 for shading only.", "end");

  /* ---- controls on the interactive page ---- */
  const bar = document.getElementById("bar");
  if (bar) {
    for (const [name, label] of [["contours", "Contours"], ["names", "Names"], ["symbols", "Symbols"], ["grid", "Grid"], ["graticule", "Lat/long"], ["mare", "Mare tint"]]) {
      const l = document.createElement("label");
      l.innerHTML = `<input type="checkbox" checked> ${label}`;
      l.firstChild.onchange = e => {
        if (name === "mare") base.attr("href", e.target.checked ? BASE.mare : BASE.plain);
        else svg.select(".layer-" + name).style("display", e.target.checked ? null : "none");
      };
      bar.append(l);
    }
    const out = document.createElement("span");
    out.id = "readout";
    bar.append(out);
    let fit = window.innerWidth;
    const zoom = f => { fit = Math.min(W * 2, Math.max(500, fit * f)); svg.attr("width", fit).attr("height", fit * H / W); };
    for (const [s, f] of [["−", 1 / 1.4], ["+", 1.4]]) {
      const b = document.createElement("button");
      b.textContent = s; b.onclick = () => zoom(f); bar.append(b);
    }
    zoom(1);
    const heightGrid = await loadGrid(HEIGHTS), img = { width: heightGrid.w, height: heightGrid.h }, cx = heightGrid.ctx;
    map.on("pointermove", e => {
      const [px, py] = d3.pointer(e, frame.node());
      const i = Math.floor(px / S.width * img.width), j = Math.floor(py / S.height * img.height);
      if (i < 0 || j < 0 || i >= img.width || j >= img.height) return;
      const [r, g] = cx.getImageData(i, j, 1, 1).data;
      out.textContent = `grid ${ref(px / S.scale)} ${ref((S.height - py) / S.scale)} · ${r * 256 + g - 10000} m`;
    });
  }
  document.title = "Moon sheet 1: Montes Apenninus";
  window.ready = true;
})();
