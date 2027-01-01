/* Any world from its settings: hemispheres side by side, names graded by size and kind. */
(async () => {
  const S = SHEET, D = S.size, C = D / 2, GAP = 120, M = { l: 90, r: 90, t: 190, b: 230 };
  const n = S.discs.length, W = n * D + (n - 1) * GAP + M.l + M.r, H = D + M.t + M.b;
  const L = Object.assign({
    areas: {}, first: [], notes: {},
    // smallest diameter or length in km printed for each kind of feature, and in the "More names" layer
    printed: { crater: 90, line: 150, spot: 0 }, more: { crater: 40, line: 60, spot: 0 },
  }, S.lettering);
  await loadFonts();
  const svg = newSheet(W, H), text = textOn(svg), unplaced = [];
  const palettes = Object.keys(S.palettes);
  const state = { palette: window.VARIANT || palettes[0] };
  const images = [];

  const kindOf = f => f.kind === "Crater" ? "crater" : /^(Planitia|Planum|Terra|Regio|Tessera)/.test(f.kind) ? "region"
    : /^Corona/.test(f.kind) ? "corona"
    : /^(Mare|Oceanus)/.test(f.kind) ? "sea" : /^(Sinus|Lacus|Palus)/.test(f.kind) ? "lake"
    : f.name.startsWith("Montes ") ? "range"  // lunar ranges: Montes Apenninus and the like
    : /^(Mons|Tholus|Patera)/.test(f.kind) ? "mount" : /^Facula/.test(f.kind) ? "spot" : "line";

  S.discs.forEach((disc, i) => {
    const frame = svg.append("g").attr("transform", `translate(${M.l + i * (D + GAP)},${M.t})`);
    frame.append("clipPath").attr("id", "limb" + i).append("circle").attr("cx", C).attr("cy", C).attr("r", C);
    const map = frame.append("g").attr("clip-path", `url(#limb${i})`);
    const layer = name => map.append("g").attr("class", "layer-" + name);
    images.push([i, layer("base").append("image").attr("width", D).attr("height", D).attr("href", BASE[i][state.palette])]);
    if (BASE[i].rays)
      layer("rays").append("image").attr("width", D).attr("height", D).attr("href", BASE[i].rays).style("mix-blend-mode", "screen");
    if (BASE[i].texture)
      layer("texture").append("image").attr("width", D).attr("height", D).attr("href", BASE[i].texture)
        .style("mix-blend-mode", S.texture.blend || "soft-light").style("opacity", S.texture.strength ?? 1);
    if (disc.coast)
      layer("seas").append("path").attr("d", disc.coast).attr("fill", "none").attr("stroke", "#4f7f9b").attr("stroke-width", .7);
    const lines = layer("contours").attr("fill", "none").attr("stroke", "#6d3b30");
    lines.append("path").attr("d", disc.contours).attr("stroke-width", .5).attr("opacity", .34);
    if (BASE[i].gaps) layer("gaps").append("image").attr("width", D).attr("height", D).attr("href", BASE[i].gaps);
    layer("graticule").selectAll("path").data(disc.graticule).join("path").attr("d", d => d3.line()(d.pts))
      .attr("fill", "none").attr("stroke", "#3f5f73").attr("stroke-width", .6).attr("opacity", d => d.v === 0 ? .65 : .3);
    const figures = map.append("g").attr("class", "layer-contours");
    const marks = layer("marks"), names = layer("names"), more = layer("more");

    const inside = insideDisc(C), placed = [];
    // Set `rows` at the first of `spots` that is free, keeping `pad` clear around it.
    function place(group, f, cls, rows, spots, size, pad = 0) {
      for (const [dx, dy, anchor] of spots) {
        const t = group.append("text").attr("class", cls).attr("text-anchor", anchor).attr("x", f.x + dx).attr("y", f.y + dy);
        if (size) t.style("font-size", size + "px");
        rows.forEach((s, j) => t.append("tspan").attr("x", f.x + dx).attr("dy", j ? "1.15em" : 0).attr("class", j && !size ? "sub" : null).text(s));
        const b = t.node().getBBox();
        const wide = { x: b.x - pad, y: b.y - pad / 2, width: b.width + 2 * pad, height: b.height + pad };
        if (inside(b) && !placed.some(q => overlap(q, wide))) { placed.push(b); return true; }
        t.remove();
      }
      return false;
    }
    const dot = (x, y, r = 8) => placed.push({ x: x - r, y: y - r, width: 2 * r, height: 2 * r });
    const around = r => aroundPoint(r, 13, 8);

    // marked places first, so that no name covers them
    for (const s of disc.sites) {
      const g = marks.append("g").attr("transform", `translate(${s.x},${s.y})`);
      if (s.mark === "site") siteMark(g);
      else g.append("path").attr("d", "M-6,0H6M0,-6V6").attr("class", "cross");
      dot(s.x, s.y);
    }
    const { low, high } = disc.extremes;
    if (high) { marks.append("path").attr("class", "peak").attr("d", `M${high.x},${high.y - 7}l6,11h-12z`); dot(high.x, high.y); }
    if (low) { marks.append("circle").attr("class", "peak").attr("cx", low.x).attr("cy", low.y).attr("r", 3.8); dot(low.x, low.y, 6); }
    for (const s of disc.sites) place(marks, s, "sitename", [s.name, s.note].filter(Boolean), around(9));
    if (high) place(marks, high, "height", ["Highest point", `${fmt(high.h)} m`], around(9));
    if (low) place(marks, low, "height", ["Lowest point", `${fmt(low.h)} m`], around(8));

    // keep clear of the longitudes written along the equator
    if (disc.lat0 === 0) for (const g of disc.graticule.filter(g => g.kind === "lon")) {
      const [x, y] = g.pts[(g.pts.length - 1) / 2];
      dot(x, y - 8, 12);
    }

    const done = new Set();
    const by = Object.fromEntries(disc.features.map(f => [f.name, f]));
    const spotsFor = f => f.kind === "Crater" || kindOf(f) === "corona" ? [...(f.r > 34 ? [[0, 4, "middle"]] : []), ...around(Math.max(f.r, 3) + 2)]
      : driftBy(10, 4);
    function graded(f, group, pad) {
      const kind = kindOf(f);
      const g = kind === "crater" ? (f.d >= 300 ? 0 : f.d >= 160 ? 1 : 2) : kind === "line" ? (f.d >= (L.long ?? 400) ? 0 : 2) : 2;
      done.add(f.name);
      const caps = kind === "region" || kind === "range";
      const rows = caps ? [f.name.toUpperCase()] : [f.name];
      if (!place(group, f, caps ? kind : `${kind} g${g}`, rows, spotsFor(f), 0, pad) && group === names) unplaced.push(f.name);
    }
    // the features chosen for this world, then its plains, then everything else by size
    for (const name of L.first) if (by[name]) {
      done.add(name);
      const f = by[name], note = L.notes[name], kind = kindOf(f);
      if (!place(names, f, kind === "crater" ? "crater g0" : `${kind} g0`, note ? [name, note] : [name], spotsFor(f))) unplaced.push(name);
    }
    for (const [name, size] of Object.entries(L.areas).sort((a, b) => b[1] - a[1])) if (by[name]) {
      const words = name.toUpperCase().split(" ");
      done.add(name);
      if (!place(names, by[name], "area", size > 22 ? words : [words.join(" ")], driftBy(size * .7, 6), size)) unplaced.push(name);
    }
    // seas: spaced capitals sized to the sea, two lines if large
    for (const f of disc.features.filter(f => kindOf(f) === "sea").sort((a, b) => b.d - a.d)) {
      if (done.has(f.name)) continue;
      const size = f.d > 1500 ? 28 : f.d > 900 ? 24 : f.d > 500 ? 19 : f.d > 300 ? 15 : 12;
      const words = f.name.toUpperCase().split(" ");
      done.add(f.name);
      if (!place(names, f, "sea", f.d > 250 && words.length > 1 ? words : [words.join(" ")], driftBy(size, 4), size)) unplaced.push(f.name);
    }
    const bySize = (list, min) => list.filter(f => !done.has(f.name) && f.d >= (min[kindOf(f)] ?? 0)).sort((a, b) => b.d - a.d);
    bySize(disc.features.filter(f => kindOf(f) === "region"), L.printed).forEach(f => graded(f, names, 2));
    bySize(disc.features, L.printed).forEach(f => graded(f, names, f.d >= 160 ? 4 : 2));

    // a few height figures, after the printed names so that they never push one off
    const last = [];
    for (const [x, y, a, level] of disc.clabels) {
      if (level % 2000 !== 0 || last.some(q => Math.hypot(q[0] - x, q[1] - y) < 170)) continue;
      const b = { x: x - 19, y: y - 11, width: 38, height: 22 };
      if (!inside(b) || placed.some(q => overlap(q, b))) continue;
      placed.push(b); last.push([x, y]);
      figures.append("text").attr("class", "cfig").attr("text-anchor", "middle")
        .attr("transform", `translate(${x},${y}) rotate(${a})`).attr("y", 3).text(fmt(level));
    }
    bySize(disc.features, L.more).forEach(f => graded(f, more, 1));

    discBorder(frame, C);
    if (disc.lat0 === 0) discDegrees(frame, disc.graticule, C, D, 10, 20);
    frame.append("text").attr("class", "subtitle small").attr("x", C).attr("y", D + 70).attr("text-anchor", "middle").text(disc.label);

    map.on("pointermove.read", e => {
      const out = document.getElementById("readout");
      if (!out || !disc.grid) return;
      const [px, py] = d3.pointer(e, frame.node()), at = discLatLon(px, py, C, disc.lat0, disc.lon0);
      if (!at) return;
      const lat = at[0], lon = ((at[1] + 180) % 360 + 360) % 360 - 180;
      const [r, g, b] = gridAt(disc.grid, px / D, py / D);
      out.textContent = `${latName(+lat.toFixed(1))} ${lonName(+lon.toFixed(1))} · ${b > 127 ? S.gaps.toLowerCase() : `${fmt(r * 256 + g - S.offset)} m`}`;
    });
  });

  text(W / 2, 82, "title", S.title, "middle");
  text(W / 2, 128, "subtitle", S.subtitle, "middle");
  const ky = H - 128, BW = 62, nb = S.breaks.length - 1;
  text(40, ky, "keyhead", "Height, metres (bands are unequal)");
  const keys = d3.range(nb).map(i => svg.append("rect").attr("x", 40 + i * BW).attr("y", ky + 12).attr("width", BW)
    .attr("height", 18).attr("stroke", "#555").attr("stroke-width", .4));
  S.breaks.forEach((h, i) => text(40 + i * BW, ky + 48, "key", fmt(h), "middle"));
  const paintKey = () => keys.forEach((r, i) =>
    r.attr("fill", d3.interpolateRgb(S.palettes[state.palette][i], S.palettes[state.palette][i + 1])(.5)));
  paintKey();

  const kx = 40 + nb * BW + 90, sites = S.discs.flatMap(d => d.sites);
  let row = 0;
  const key = (draw, label) => keyRow(svg, kx, ky + 4 + 26 * row++, draw, label);
  if (sites.some(s => s.mark === "site")) key(g => siteMark(g, 17), "Landing site");
  if (sites.some(s => s.mark === "cross")) key(g => g.append("path").attr("d", "M11,0H23M17,-6V6").attr("class", "cross"), "Reference point");
  if (S.discs.some(d => d.extremes.high)) key(g => g.append("path").attr("class", "peak").attr("d", "M17,-7l6,11h-12z"), S.discs.some(d => d.extremes.low) ? "Highest point; a dot marks the lowest" : "Highest point");
  if (S.texture.legend) key(g => [0, 1, 2].forEach(k => g.append("rect").attr("x", k * 34 / 3).attr("width", 34 / 3)
    .attr("y", -9).attr("height", 18).attr("fill", ["#9c9689", "#d9d0b0", "#f6efd4"][k])), S.texture.legend);
  if (S.seas) key(g => g.append("rect").attr("width", 34).attr("y", -9).attr("height", 18).attr("fill", "#aec6d3").attr("stroke", "#4f7f9b"), S.seas);
  if (S.gaps) key(g => g.append("rect").attr("width", 34).attr("y", -9).attr("height", 18).attr("fill", "#d9d7d2").attr("stroke", "#888"), S.gaps);
  if (S.rays) key(g => g.append("rect").attr("width", 34).attr("y", -9).attr("height", 18).attr("fill", "#f7f6f2").attr("stroke", "#888"), S.rays);

  const km = D / (4 * S.radius), length = +(S.radius / 2.5).toPrecision(1), bx = W - 40 - Math.max(length * km, 210);
  text(bx, ky, "keyhead", "Kilometres at the centre of each disc");
  scaleBar(svg, bx, ky, km, length, [0, length / 2, length]);
  text(W - 40, ky + 66, "note", "Scale doubles towards the edge", "end");
  text(40, H - 22, "credit", S.credit);
  text(W - 40, H - 22, "credit", S.datum, "end");

  d3.selectAll(".layer-more").style("display", "none");
  const tools = document.getElementById("bar");
  let wet = true;
  const paintBase = () => images.forEach(([i, im]) => im.attr("href", BASE[i][state.palette + (wet ? "" : "_dry")]));
  if (tools) {
    if (S.seas) toggle(tools, "Seas", 1, checked => {
      wet = checked;
      svg.selectAll(".layer-seas").style("display", wet ? null : "none");
      paintBase();
    });
    for (const [name, label, on] of [["names", "Names", 1], ["more", "More names", 0], ["marks", "Marked places", 1],
      ["contours", "Contours", 1], ["graticule", "Lat/long", 1], ...(S.rays ? [["rays", S.rays, 1]] : []),
      ...(BASE[0].texture ? [["texture", S.texture.label, 1]] : []), ...(S.gaps ? [["gaps", "Show data gaps", 1]] : [])])
      toggle(tools, label, on, checked => svg.selectAll(".layer-" + name).style("display", checked ? null : "none"));
    if (palettes.length > 1) {
      const sel = document.createElement("label");
      sel.innerHTML = "Colours <select></select>";
      for (const p of palettes) sel.lastChild.append(new Option(p[0].toUpperCase() + p.slice(1), p));
      sel.lastChild.onchange = e => {
        state.palette = e.target.value;
        paintBase();
        paintKey();
      };
      tools.append(sel);
    }
    zoomControls(tools, svg, W, H, 600, W * 2.5);
    readout(tools);
    for (let i = 0; i < n; i++) S.discs[i].grid = await loadGrid(BASE[i].heights);
  }
  window.unplaced = unplaced;
  window.ready = true;
})();
