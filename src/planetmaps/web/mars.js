/* Mars in two hemispheres: raster relief underneath, everything else as SVG with D3. */
(async () => {
  const S = SHEET, D = S.disc, C = D / 2, GAP = 120, M = { l: 90, r: 90, t: 190, b: 230 };
  const W = 2 * D + GAP + M.l + M.r, H = D + M.t + M.b;
  await loadFonts();
  const svg = newSheet(W, H), T = S.lettering;
  const state = { palette: "rust", ice: true, marks: false };
  const images = [];
  const baseSrc = side => BASE[side][state.palette + (state.ice ? "_ice" : "")];

  // Printed names: large features only.  Everything else is on the "More names" layer.
  const { areas: AREAS, mounts: MOUNTS, craters: CRATERS } = T;

  const inside = insideDisc(C);
  const around = r => aroundPoint(r, 13, 8);
  const drift = step => driftBy(step, 5);

  Object.entries(S.sides).forEach(([side, H_], i) => {
    const frame = svg.append("g").attr("transform", `translate(${M.l + i * (D + GAP)},${M.t})`);
    frame.append("clipPath").attr("id", "limb-" + side).append("circle").attr("cx", C).attr("cy", C).attr("r", C);
    const map = frame.append("g").attr("clip-path", `url(#limb-${side})`).datum(side);
    const layer = name => map.append("g").attr("class", "layer-" + name);
    images.push([side, layer("base").append("image").attr("width", D).attr("height", D).attr("href", baseSrc(side))]);
    layer("marks").append("image").attr("width", D).attr("height", D).attr("href", BASE[side].marks)
      .style("mix-blend-mode", "multiply");
    const cl = layer("contours").attr("fill", "none").attr("stroke", "#8a5a32");
    cl.append("path").attr("d", H_.contours).attr("stroke-width", .5).attr("opacity", .5);
    cl.append("path").attr("d", H_.zero).attr("stroke-width", 1.1).attr("opacity", .75);
    layer("graticule").selectAll("path").data(H_.graticule).join("path").attr("d", d => d3.line()(d.pts))
      .attr("fill", "none").attr("stroke", "#3f5f73").attr("stroke-width", .6).attr("opacity", d => d.v === 0 ? .7 : .35);
    const figures = map.append("g").attr("class", "layer-contours");
    const sitesL = layer("sites"), names = layer("names"), more = layer("more");

    const placed = [];
    function place(group, f, cls, lines, spots, size) {
      for (const [dx, dy, anchor] of spots) {
        const t = group.append("text").attr("class", cls).attr("text-anchor", anchor).attr("x", f.x + dx).attr("y", f.y + dy);
        if (size) t.style("font-size", size + "px");
        lines.forEach((s, j) => t.append("tspan").attr("x", f.x + dx).attr("dy", j ? "1.15em" : 0).attr("class", j && cls === "mons" ? "sub" : null).text(s));
        const b = t.node().getBBox();
        if (inside(b) && !placed.some(p => overlap(p, b))) { placed.push(b); return true; }
        t.remove();
      }
      return false;
    }
    const dot = (x, y, r = 7) => placed.push({ x: x - r, y: y - r, width: 2 * r, height: 2 * r });

    for (const s of H_.sites) {
      const g = sitesL.append("g").attr("transform", `translate(${s.x},${s.y})`);
      siteMark(g);
      dot(s.x, s.y);
    }
    const summit = (g, x, y) => g.append("path").attr("class", "peak").attr("d", `M${x},${y - 6}L${x + 5.5},${y + 4}L${x - 5.5},${y + 4}Z`);
    for (const p of H_.peaks) { summit(names, p.x, p.y); dot(p.x, p.y); }
    const low = H_.extremes.low;
    if (low) { names.append("circle").attr("class", "peak").attr("cx", low.x).attr("cy", low.y).attr("r", 3.5); dot(low.x, low.y, 5); }

    for (const c of H_.curves) {
      names.append("path").attr("id", side + "-curve").attr("d", d3.line().curve(d3.curveBasis)(c.pts)).attr("fill", "none");
      const t = names.append("text").attr("class", "range");
      t.append("textPath").attr("href", `#${side}-curve`).attr("startOffset", "50%").attr("text-anchor", "middle").text(c.text);
      for (let k = 0; k < t.node().getNumberOfChars(); k++) placed.push(t.node().getExtentOfChar(k));
    }
    for (const g of H_.graticule.filter(g => g.kind === "lon")) dot(g.pts[60][0], g.pts[60][1] - 8, 11);

    for (const s of H_.sites) place(sitesL, s, "sitename", [s.name], around(9));
    for (const p of H_.peaks) place(names, p, "mons", [p.name, `${p.h} m`], around(9));
    if (low) place(names, low, "height", [`Lowest point ${fmt(low.h)} m`], around(7));
    const by = Object.fromEntries(H_.features.map(f => [f.name, f]));
    for (const name of CRATERS) if (by[name]) place(names, by[name], "crater", [name], around(Math.max(by[name].r, 3) + 2));
    for (const name of Object.keys(AREAS).sort((a, b) => AREAS[b] - AREAS[a])) {
      const f = by[name];
      if (!f) continue;
      const size = AREAS[name], words = name.toUpperCase().split(" ");
      place(names, f, "area", size > 17 ? words : [words.join(" ")], drift(size * .9), size);
    }
    // Graded gazetteer names: each grade is smaller and keeps more clear space about it,
    // so the extra names settle into open ground.  d is diameter, or length, in km.
    const done = new Set([...Object.keys(AREAS), ...MOUNTS, ...CRATERS, "Valles Marineris", "Vastitas Borealis", "Tharsis Montes", "Olympus Paterae"]);
    const WIDE = ["Terra", "Planum", "Planitia"], HIGH = ["Mons", "Tholus", "Patera"],
      TROUGH = ["Vallis", "Chasma", "Labyrinthus"], TEXTURE = ["Fossa", "Mensa", "Chaos", "Collis", "Unda"];
    const grades = [
      { pad: 5, min: f => WIDE.includes(f.kind) ? 300 : f.kind === "Mons" ? 400 : f.kind === "Crater" ? 230 : f.kind === "Chasma" ? 250 : f.kind === "Labyrinthus" ? 500 : f.kind === "Vallis" ? 700 : null },
      { pad: 9, min: f => f.kind === "Crater" ? 140 : HIGH.includes(f.kind) ? 100 : TROUGH.includes(f.kind) ? 350 : TEXTURE.includes(f.kind) ? 600 : WIDE.includes(f.kind) ? 0 : null },
      { pad: 14, min: f => f.kind === "Crater" ? 100 : HIGH.includes(f.kind) ? 60 : TROUGH.includes(f.kind) || TEXTURE.includes(f.kind) ? 300 : null },
      { pad: 3, more: true, min: f => f.kind.startsWith("Albedo") ? null : f.kind === "Crater" ? 70 : 150 },
    ];
    function graded(f, grade, i) {
      const group = grade.more ? more : names;
      const cls = WIDE.includes(f.kind) ? "region" : HIGH.includes(f.kind) ? "mount g" + Math.min(i, 2)
        : f.kind === "Crater" ? "crater g" + Math.min(i, 2) : "trough g" + Math.min(i, 2);
      const spots = f.kind === "Crater" ? [...(f.r > 30 ? [[0, 4, "middle"]] : []), ...around(Math.max(f.r, 3) + 2)] : drift(10).slice(0, 17);
      const words = f.name.toUpperCase().split(" ");
      const lines = cls !== "region" ? [f.name] : f.d > 1200 && words.length > 1 ? words : [words.join(" ")];
      // Keep a margin: test against boxes grown by the grade's padding.
      for (const [dx, dy, anchor] of spots) {
        const t = group.append("text").attr("class", cls).attr("text-anchor", anchor).attr("x", f.x + dx).attr("y", f.y + dy);
        lines.forEach((w, j) => t.append("tspan").attr("x", f.x + dx).attr("dy", j ? "1.15em" : 0).text(w));
        const b = t.node().getBBox(), p = grade.pad;
        const wide = { x: b.x - p, y: b.y - p / 2, width: b.width + 2 * p, height: b.height + p };
        if (inside(b) && !placed.some(q => overlap(q, wide))) { placed.push(b); return; }
        t.remove();
      }
    }
    grades.forEach((grade, i) => {
      H_.features.filter(f => !done.has(f.name) && grade.min(f) !== null && f.d >= grade.min(f))
        .sort((a, b) => b.d - a.d)
        .forEach(f => { done.add(f.name); graded(f, grade, i); });
      if (i !== 2) return;
      // A few height figures, after the printed names, so they never push one off.
      const last = [];
      for (const [x, y, a, level] of H_.clabels) {
        if (level % 4000 !== 0 || last.some(q => Math.hypot(q[0] - x, q[1] - y) < 150)) continue;
        const b = { x: x - 19, y: y - 11, width: 38, height: 22 };
        if (!inside(b) || placed.some(p => overlap(p, b))) continue;
        placed.push(b);
        last.push([x, y]);
        figures.append("text").attr("class", "cfig").attr("text-anchor", "middle")
          .attr("transform", `translate(${x},${y}) rotate(${a})`).attr("y", 3).text(fmt(level));
      }
    });

    /* limb and degrees */
    discBorder(frame, C);
    discDegrees(frame, H_.graticule, C, D, 10, 20);
    frame.append("text").attr("class", "subtitle").attr("x", C).attr("y", D + 70).attr("text-anchor", "middle")
      .text(side === "west" ? "Western hemisphere" : "Eastern hemisphere");

    map.on("pointermove.read", e => {
      const out = document.getElementById("readout");
      if (!out || !H_.grid) return;
      const [px, py] = d3.pointer(e, frame.node());
      const at = discLatLon(px, py, C, 0, H_.lon0);
      if (!at) return;
      const [lat, lon] = at;
      const [r, gg] = gridAt(H_.grid, px / D, py / D);
      out.textContent = `${latName(+lat.toFixed(1))} ${lonName(+lon.toFixed(1))} · ${fmt(r * 256 + gg - 10000)} m`;
    });
  });

  /* title and key */
  const text = textOn(svg);
  text(W / 2, 82, "title", "MARS", "middle");
  text(W / 2, 126, "subtitle", "The whole planet in two hemispheres", "middle");
  text(W - 40, 70, "note", "Heights in metres above the areoid (GMM-2B), Mars’s zero level of gravity potential", "end");
  text(W - 40, 94, "note", "Contours every 1000 m to 8000 m, then 12 000, 16 000 and 20 000 m. Heavier line: zero", "end");

  const ky = H - 128, BW = 62;
  text(40, ky, "keyhead", "Height, metres (bands are unequal)");
  const keys = S.breaks.slice(0, -1).map((h, i) => {
    text(40 + i * BW, ky + 48, "key", fmt(i ? h : -8200), "middle");
    return svg.append("rect").attr("x", 40 + i * BW).attr("y", ky + 12).attr("width", BW).attr("height", 18)
      .attr("stroke", "#555").attr("stroke-width", .4);
  });
  text(40 + 12 * BW, ky + 48, "key", "21 300", "middle");
  // Each box shows the colour half way up its band, matching the smooth tint on the map.
  const paintKey = () => keys.forEach((r, i) =>
    r.attr("fill", d3.interpolateRgb(S.palettes[state.palette][i], S.palettes[state.palette][i + 1])(.5)));
  paintKey();

  const row = (x, y, draw, label) => keyRow(svg, x, y, draw, label);
  const kx = 40 + 12 * BW + 110;
  row(kx, ky + 4, g => siteMark(g, 17), "Spacecraft landing site");
  row(kx, ky + 30, g => g.append("path").attr("class", "peak").attr("d", "M17,-6L22.5,4L11.5,4Z"), "Great volcano, with summit height");
  row(kx, ky + 56, g => g.append("rect").attr("width", 34).attr("y", -9).attr("height", 18).attr("fill", "#f6f8fa").attr("stroke", "#888"), "Polar ice (as imaged by Viking)");

  const km = D / (4 * S.R), bx = W - 40 - 2000 * km;
  text(bx, ky, "keyhead", "Kilometres at the centre of each disc");
  scaleBar(svg, bx, ky, km, 2000, [0, 1000, 2000]);
  text(W - 40, ky + 66, "note", "Scale doubles towards the edge", "end");
  text(40, H - 22, "credit", "Heights: MGS MOLA (463 m mosaic). Ice: Viking colour mosaic. Dark markings: MGS TES albedo. Names: IAU Gazetteer. Data via USGS Astrogeology and NASA.");
  text(W - 40, H - 22, "credit", "Equatorial stereographic projections. Relief lit from the upper left, heights ×4 for shading only.", "end");

  /* controls on the interactive page */
  d3.selectAll(".layer-more, .layer-marks").style("display", "none");
  const repaint = () => { images.forEach(([side, im]) => im.attr("href", baseSrc(side))); paintKey(); };
  const tools = document.getElementById("bar");
  if (tools) {
    for (const [name, label, on] of [["names", "Names", 1], ["more", "More names", 0], ["sites", "Landing sites", 1], ["contours", "Contours", 1],
      ["graticule", "Lat/long", 1], ["ice", "Polar ice", 1], ["marks", "Dark markings (telescope view)", 0]]) {
      toggle(tools, label, on, checked => {
        if (name === "ice") { state.ice = checked; return repaint(); }
        svg.selectAll(".layer-" + name).style("display", checked ? null : "none");
      });
    }
    const sel = document.createElement("label");
    sel.innerHTML = `Colours <select><option value="rust">Rust</option><option value="hill">Hill map</option></select>`;
    sel.querySelector("select").onchange = e => { state.palette = e.target.value; repaint(); };
    tools.append(sel);
    zoomControls(tools, svg, W, H, 600, W * 2.5);
    readout(tools);
    for (const [side, h] of Object.entries(S.sides)) h.grid = await loadGrid(BASE[side].heights);
  } else if (window.VARIANT === "hill") { state.palette = "hill"; repaint(); }
  window.ready = true;
})();
