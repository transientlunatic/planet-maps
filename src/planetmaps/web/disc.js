/* Any world from its settings: hemispheres side by side, names by size. */
(async () => {
  const S = SHEET, D = S.size, C = D / 2, GAP = 120, M = { l: 90, r: 90, t: 190, b: 200 };
  const n = S.discs.length, W = n * D + (n - 1) * GAP + M.l + M.r, H = D + M.t + M.b;
  await loadFonts();
  const svg = newSheet(W, H), text = textOn(svg), unplaced = [];

  S.discs.forEach((disc, i) => {
    const frame = svg.append("g").attr("transform", `translate(${M.l + i * (D + GAP)},${M.t})`);
    frame.append("clipPath").attr("id", "limb" + i).append("circle").attr("cx", C).attr("cy", C).attr("r", C);
    const map = frame.append("g").attr("clip-path", `url(#limb${i})`);
    const layer = name => map.append("g").attr("class", "layer-" + name);
    layer("base").append("image").attr("width", D).attr("height", D).attr("href", BASE[i].image);
    layer("contours").append("path").attr("d", disc.contours).attr("fill", "none").attr("stroke", "#6d3b30")
      .attr("stroke-width", .5).attr("opacity", .4);
    layer("graticule").selectAll("path").data(disc.graticule).join("path").attr("d", d => d3.line()(d.pts))
      .attr("fill", "none").attr("stroke", "#3f5f73").attr("stroke-width", .6).attr("opacity", d => d.v === 0 ? .65 : .3);
    const figures = map.append("g").attr("class", "layer-contours"), names = layer("names");

    const inside = insideDisc(C), placed = [];
    const clear = b => inside(b) && !placed.some(q => overlap(q, b));
    for (const f of [...disc.features].sort((a, b) => b.d - a.d)) {
      if (f.d < S.minimum) continue;
      const crater = f.kind === "Crater";
      const cls = crater ? "crater g" + (f.r > 30 ? 0 : f.r > 12 ? 1 : 2) : f.kind === "Mons" ? "mons g2"
        : /^(Planitia|Planum|Terra|Regio)/.test(f.kind) ? "region" : "trough g2";
      const spots = crater ? aroundPoint(Math.max(f.r, 3) + 2, 13, 8) : driftBy(10, 2);
      let put = false;
      for (const [dx, dy, anchor] of spots) {
        const t = names.append("text").attr("class", cls).attr("text-anchor", anchor).attr("x", f.x + dx).attr("y", f.y + dy).text(f.name);
        const b = t.node().getBBox();
        if (clear(b)) { placed.push(b); put = true; break; }
        t.remove();
      }
      if (!put) unplaced.push(f.name);
    }
    const last = [];
    for (const [x, y, a, level] of disc.clabels) {
      if (last.some(q => Math.hypot(q[0] - x, q[1] - y) < 190)) continue;
      const b = { x: x - 19, y: y - 11, width: 38, height: 22 };
      if (!clear(b)) continue;
      placed.push(b); last.push([x, y]);
      figures.append("text").attr("class", "cfig").attr("text-anchor", "middle")
        .attr("transform", `translate(${x},${y}) rotate(${a})`).attr("y", 3).text(fmt(level));
    }
    discBorder(frame, C);
    frame.append("text").attr("class", "subtitle small").attr("x", C).attr("y", D + 62).attr("text-anchor", "middle").text(disc.label);

    map.on("pointermove.read", e => {
      const out = document.getElementById("readout");
      if (!out || !disc.grid) return;
      const [px, py] = d3.pointer(e, frame.node()), at = discLatLon(px, py, C, disc.lat0, disc.lon0);
      if (!at) return;
      const lat = at[0], lon = ((at[1] + 180) % 360 + 360) % 360 - 180;
      const [r, g] = gridAt(disc.grid, px / D, py / D);
      out.textContent = `${latName(+lat.toFixed(1))} ${lonName(+lon.toFixed(1))} · ${fmt(r * 256 + g - S.offset)} m`;
    });
  });

  text(W / 2, 90, "title", S.title, "middle");
  text(W / 2, 138, "subtitle", S.subtitle, "middle");
  const ky = H - 118, BW = 58;
  text(40, ky, "keyhead", "Height, metres");
  S.colours.slice(0, -1).forEach((c, i) => svg.append("rect").attr("x", 40 + i * BW).attr("y", ky + 12).attr("width", BW)
    .attr("height", 18).attr("fill", d3.interpolateRgb(c, S.colours[i + 1])(.5)).attr("stroke", "#555").attr("stroke-width", .4));
  S.breaks.forEach((h, i) => text(40 + i * BW, ky + 48, "key", fmt(h), "middle"));
  const km = D / (4 * S.radius), length = +(S.radius / 4).toPrecision(1), bx = W - 40 - Math.max(length * km, 210);
  text(bx, ky, "keyhead", "Kilometres at the centre");
  scaleBar(svg, bx, ky, km, length, [0, length / 2, length]);
  text(W - 40, ky + 66, "note", "Scale doubles towards the edge", "end");
  text(40, H - 22, "credit", S.credit);
  text(W - 40, H - 22, "credit", S.datum, "end");

  const tools = document.getElementById("bar");
  if (tools) {
    for (const [name, label] of [["names", "Names"], ["contours", "Contours"], ["graticule", "Lat/long"]])
      toggle(tools, label, true, checked => svg.selectAll(".layer-" + name).style("display", checked ? null : "none"));
    zoomControls(tools, svg, W, H, 600, W * 2);
    readout(tools);
    for (let i = 0; i < n; i++) S.discs[i].grid = await loadGrid(BASE[i].heights);
  }
  window.unplaced = unplaced;
  window.ready = true;
})();
