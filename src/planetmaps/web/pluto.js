/* Pluto and Charon: raster relief underneath, everything else as SVG with D3. */
(async () => {
  const S = SHEET, W = 3360, H = 2470;
  await loadFonts();
  const fmtK = v => (v < 0 ? "\u2212" : "") + Math.abs(v).toLocaleString("en-GB").replace(",", "\u2009");
  const svg = newSheet(W, H), T = S.lettering;
  const POS = { main: [90, 200], charon: [2250, 250], far: [2400, 1420] };
  const unplaced = [];

  const around = r => aroundPoint(r, 13, 8);
  const drift = (step, rings = 6) => driftBy(step, rings);

  for (const [name, disc] of Object.entries(S.discs)) {
    const D = disc.D, C = D / 2, [ox, oy] = POS[name];
    const frame = svg.append("g").attr("transform", `translate(${ox},${oy})`);
    frame.append("clipPath").attr("id", "limb-" + name).append("circle").attr("cx", C).attr("cy", C).attr("r", C);
    const map = frame.append("g").attr("clip-path", `url(#limb-${name})`);
    const layer = n => map.append("g").attr("class", "layer-" + n);
    layer("base").append("image").attr("width", D).attr("height", D).attr("href", BASE[name].image);
    const cl = layer("contours").attr("fill", "none").attr("stroke", "#6d3b30");
    cl.append("path").attr("d", disc.contours).attr("stroke-width", .5).attr("opacity", .34);
    cl.append("path").attr("d", disc.zero).attr("stroke-width", .9).attr("opacity", .5);
    layer("edge").append("path").attr("d", disc.edge).attr("fill", "none").attr("stroke", "#3b3532")
      .attr("stroke-width", 1.1).attr("stroke-dasharray", "7 4").attr("opacity", .75);
    layer("graticule").selectAll("path").data(disc.graticule).join("path").attr("d", d => d3.line()(d.pts))
      .attr("fill", "none").attr("stroke", "#3f5f73").attr("stroke-width", .6).attr("opacity", d => d.v === 0 ? .65 : .3);
    const figures = map.append("g").attr("class", "layer-contours");
    const names = layer("names");

    const p0r = disc.lat0 * Math.PI / 180;
    const inside = insideDisc(C);
    const placed = [];
    function place(f, cls, lines, spots, pad, size, group = names) {
      for (const [dx, dy, anchor] of spots) {
        const t = group.append("text").attr("class", cls).attr("text-anchor", anchor).attr("x", f.x + dx).attr("y", f.y + dy);
        if (size) t.style("font-size", size + "px");
        lines.forEach((s, j) => t.append("tspan").attr("x", f.x + dx).attr("dy", j ? "1.15em" : 0)
          .attr("class", j && cls.startsWith("mons") ? "sub" : null).text(s));
        const b = t.node().getBBox();
        const wide = { x: b.x - pad, y: b.y - pad / 2, width: b.width + 2 * pad, height: b.height + pad };
        if (inside(b) && !placed.some(q => overlap(q, wide))) { placed.push(b); return t; }
        t.remove();
      }
      return null;
    }
    const small = name === "far";
    const rank = f => f.kind === "Planitia" && f.d > 1000 ? 0 : f.kind === "Regio" || f.kind === "Terra" ? 1
      : f.kind === "Mons" ? 2 : f.kind === "Planitia" ? 3 : f.kind === "Crater" ? 4 : 5;

    // Summit marks go down first so that no name covers one.
    for (const f of disc.features.filter(f => f.kind === "Mons")) {
      names.append("path").attr("class", "peak").attr("d", `M${f.x},${f.y - 6}L${f.x + 5.5},${f.y + 4}L${f.x - 5.5},${f.y + 4}Z`);
      placed.push({ x: f.x - 6, y: f.y - 6, width: 12, height: 12 });
    }
    for (const f of [...disc.features].sort((a, b) => rank(a) - rank(b) || b.d - a.d)) {
      const k = rank(f), words = f.name.split(" ");
      let cls, lines, spots, pad = 3, size = null;
      if (k === 0) {
        cls = "sea"; lines = words.map(w => w.toUpperCase()); spots = drift(20); size = 40;
      } else if (k === 1) {
        cls = "area"; size = small ? 12.5 : Math.max(17, Math.min(34, 13 + f.d / 90));
        lines = f.d > 700 ? words.map(w => w.toUpperCase()) : [f.name.toUpperCase()]; spots = drift(size * .8);
      } else if (k === 2) {
        cls = "mons" + (f.d < 120 || small ? " g2" : "");
        lines = [f.name]; if (f.top !== null && f.top !== undefined && !small) lines.push(`${fmtK(f.top)} m`);
        spots = [...around(10), ...drift(9).slice(1, 33)];
      } else if (k === 3) {
        cls = "region"; size = 17; lines = f.name.toUpperCase().split(" "); spots = drift(12);
      } else if (k === 4) {
        cls = "crater " + (small || f.d < 40 ? "g2" : f.d < 90 ? "g1" : "g0"); lines = [f.name];
        spots = [...(f.r > 34 ? [[0, 4, "middle"]] : []), ...around(Math.max(f.r, 3) + 2), ...drift(9).slice(9, 33)];
      } else {
        cls = "trough" + (f.d < 250 || small ? " g2" : ""); lines = [f.name]; spots = drift(9);
      }
      if (!place(f, cls, lines, spots, pad, size) && !place(f, cls, lines, [...spots, ...drift(14, 8)], 0, size && size * .85))
        unplaced.push(f.name);
    }

    // Notes on the two sorts of blank, set where there is most room for them.
    const note = (x, y, lines, cls) => place({ x, y }, cls, lines, drift(24, 10), 6);
    if (name === "main") {
      note(C, D * .9, ["NOT SEEN", "In darkness throughout the 2015 flyby"], "blank");
      note(D * .83, D * .66, ["PHOTOGRAPHED ONLY", "No reliable heights: blurred, distant views"], "blank photo");
    } else if (name === "charon") note(C, D * .9, ["NOT SEEN"], "blank");

    // A few height figures, after the names, so they never push one off.
    const step = name === "charon" ? 4000 : 2000, last = [];
    for (const [x, y, a, level] of disc.clabels) {
      if (small || level % step !== 0 || last.some(q => Math.hypot(q[0] - x, q[1] - y) < 190)) continue;
      const b = { x: x - 19, y: y - 11, width: 38, height: 22 };
      if (!inside(b) || placed.some(p => overlap(p, b))) continue;
      placed.push(b); last.push([x, y]);
      figures.append("text").attr("class", "cfig").attr("text-anchor", "middle")
        .attr("transform", `translate(${x},${y}) rotate(${a})`).attr("y", 3).text(fmtK(level));
    }

    // Degrees, only where they find a clear spot: latitudes on the middle meridian, longitudes on the equator.
    if (!small) for (const g of disc.graticule) {
      if (g.kind === "lon" && ((g.v - disc.lon0 + 360) % 360 || 0) % 30) continue;
      const lonText = g.v === 0 ? "0°" : `${g.v}°E`;
      let q;
      if (g.kind === "lat") q = g.pts.reduce((a, b) => Math.abs(b[0] - C) < Math.abs(a[0] - C) ? b : a);
      else {
        const l = (g.v - disc.lon0) * Math.PI / 180, k = 2 / (1 + Math.cos(p0r) * Math.cos(l));
        if (Math.cos(l) < -.01) continue;
        q = [(2 + k * Math.sin(l)) * D / 4, (2 + k * Math.sin(p0r) * Math.cos(l)) * D / 4];
      }
      if (g.kind === "lat" && Math.abs(q[0] - C) > 3) continue;
      const b = { x: q[0] - 18, y: q[1] - 8, width: 36, height: 16 };
      if (!inside(b) || placed.some(p => overlap(p, b))) continue;
      placed.push(b);
      figures.append("text").attr("class", "deg").attr("text-anchor", "middle").attr("x", q[0]).attr("y", q[1] + 4)
        .text(g.kind === "lat" ? `${Math.abs(g.v)}°${g.v > 0 ? "N" : g.v < 0 ? "S" : ""}` : lonText);
    }

    discBorder(frame, C, small ? 9 : 16, small ? 1.6 : 3);

    map.on("pointermove.read", e => {
      const out = document.getElementById("readout");
      if (!out || !disc.grid) return;
      const [px, py] = d3.pointer(e, frame.node()), at = discLatLon(px, py, C, disc.lat0, disc.lon0);
      if (!at) return;
      const lat = at[0], lon = ((at[1] % 360) + 360) % 360;
      const [r, gg, flag] = gridAt(disc.grid, px / D, py / D);
      const h = flag === 0 ? `${fmtK(Math.round((r * 256 + gg - 20000) / 50) * 50)} m` : flag === 1 ? "no reliable height" : "not seen";
      out.textContent = `${disc.body === "pluto" ? "Pluto" : "Charon"} ${latName(+lat.toFixed(1))} ${lon.toFixed(1)}°E · ${h}`;
    });
    disc.frame = frame;
  }

  /* titles, captions and key */
  const text = textOn(svg);
  const c = n => POS[n][0] + S.discs[n].D / 2, under = n => POS[n][1] + S.discs[n].D;
  text(c("main"), 98, "title", "PLUTO", "middle");
  text(c("main"), 146, "subtitle", "The side New Horizons saw closest, 14 July 2015", "middle");
  text(c("charon"), 180, "title second", "CHARON", "middle");
  text(c("charon"), 218, "subtitle small", "Pluto’s large moon, drawn to the same scale", "middle");
  text(c("far"), under("far") + 46, "subtitle small", "Pluto’s other side, at half the scale", "middle");
  text(c("far"), under("far") + 72, "note", "Seen only from days out, so mostly blurred or dark", "middle");

  const ky = H - 205, BW = 58;
  const scale = (x, y, body, label) => {
    const P = S.palettes[body], n = P.colours.length;
    text(x, y, "keyhead", label);
    for (let i = 0; i < n - 1; i++) {
      svg.append("rect").attr("x", x + i * BW).attr("y", y + 12).attr("width", BW).attr("height", 18)
        .attr("fill", d3.interpolateRgb(P.colours[i], P.colours[i + 1])(.5)).attr("stroke", "#555").attr("stroke-width", .4);
    }
    P.breaks.forEach((h, i) => text(x + i * BW, y + 48, "key", fmtK(h), "middle"));
  };
  scale(90, ky, "pluto", "Pluto: height in metres (bands are unequal)");
  scale(90, ky + 82, "charon", "Charon: height in metres");

  const kx = 90 + 14 * BW + 80;
  const row = (y, draw, label) => keyRow(svg, kx, y, draw, label, 48);
  const box = (g, fill) => g.append("rect").attr("width", 34).attr("y", -9).attr("height", 18).attr("fill", fill).attr("stroke", "#777");
  const pat = svg.append("defs").append("pattern").attr("id", "hatch").attr("width", 6.4).attr("height", 6.4)
    .attr("patternUnits", "userSpaceOnUse").attr("patternTransform", "rotate(-45)");
  pat.append("rect").attr("width", 6.4).attr("height", 6.4).attr("fill", "#e2e0dc");
  pat.append("rect").attr("width", 1.2).attr("height", 6.4).attr("fill", "#b2b0b0");
  row(ky + 4, g => box(g, "#a5a5a5"), "Grey: photographed, no reliable height");
  row(ky + 32, g => box(g, "url(#hatch)"), "Hatched: not seen");
  row(ky + 60, g => g.append("path").attr("d", "M0,0H34").attr("stroke", "#3b3532").attr("stroke-dasharray", "7 4"), "Limit of the heights");
  row(ky + 88, g => g.append("path").attr("class", "peak").attr("d", "M17,-6L22.5,4L11.5,4Z"), "Mountains: highest point, ± a few hundred m");
  row(ky + 116, g => g.append("path").attr("d", "M0,0H34").attr("stroke", "#6d3b30"), "Contours: Pluto 1000 m, Charon 2000 m");

  const km = S.discs.main.D / (4 * S.radius.pluto), bx = kx + 430;
  text(bx, ky, "keyhead", "Kilometres at the centre of the two large discs");
  scaleBar(svg, bx, ky, km, 1000, [0, 500, 1000], fmtK);
  text(bx, ky + 70, "note", "Scale doubles towards the edge of each disc");

  const hx = bx + 520;
  ["About these heights",
    "Measured from spheres of radius 1188.3 km (Pluto) and 606 km (Charon):",
    "there is no sea, and no measured gravity surface, to use instead.",
    "They come from pairs of photographs (stereo), not from a laser altimeter.",
    "Published precision for Pluto is about 90–230 m in one well-imaged region;",
    "expect worse towards the edges, and do not trust single pixels."]
    .forEach((s, i) => text(hx, ky + i * 25, i ? "note" : "keyhead", s));
  text(90, H - 22, "credit", "Heights and images: New Horizons LORRI and MVIC, global mosaics by Schenk et al. (2018), via USGS Astrogeology. Names: IAU Gazetteer of Planetary Nomenclature (approved names only).");
  text(W - 90, H - 22, "credit", "Oblique stereographic projections. Relief lit from the upper left, heights ×2.2 for shading only.", "end");

  /* controls on the interactive page */
  const tools = document.getElementById("bar");
  if (tools) {
    for (const [name, label] of [["names", "Names"], ["contours", "Contours"], ["graticule", "Lat/long"], ["edge", "Limit of heights"]]) {
      toggle(tools, label, true, checked => svg.selectAll(".layer-" + name).style("display", checked ? null : "none"));
    }
    zoomControls(tools, svg, W, H, 600, W * 2);
    readout(tools);
    for (const [name, disc] of Object.entries(S.discs)) disc.grid = await loadGrid(BASE[name].heights);
  }
  window.unplaced = unplaced;
  window.ready = true;
})();
