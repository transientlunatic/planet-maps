/* The near-side sheet: raster relief underneath, everything else as SVG with D3. */
(async () => {
  const S = SHEET, D = S.disc, M = { l: 80, r: 80, t: 150, b: 190 };
  const W = D + M.l + M.r, H = D + M.t + M.b, C = D / 2;
  const levelled = S.level != null, hills = !!S.summits;
  await loadFonts();
  const svg = newSheet(W, H), T = S.lettering;
  const frame = svg.append("g").attr("transform", `translate(${M.l},${M.t})`);
  frame.append("clipPath").attr("id", "limb").append("circle").attr("cx", C).attr("cy", C).attr("r", C);
  const map = frame.append("g").attr("clip-path", "url(#limb)");
  const layer = name => map.append("g").attr("class", "layer-" + name);

  const base = layer("base").append("image").attr("width", D).attr("height", D).attr("href", BASE.mare);
  layer("seas").append("path").attr("d", S.coast).attr("fill", "none").attr("stroke", "#4f7f9b").attr("stroke-width", .7);
  layer("contours").append("path").attr("class", "cline").attr("d", S.contours).attr("fill", "none")
    .attr("stroke", "#8a5a32").attr("stroke-width", .55).attr("opacity", .55);
  layer("graticule").selectAll("path").data(S.graticule).join("path").attr("d", d => d3.line()(d.pts))
    .attr("fill", "none").attr("stroke", "#3f5f73").attr("stroke-width", .6)
    .attr("opacity", d => d.v === 0 ? .75 : .35);

  const figures = layer("contours");
  const sitesL = layer("sites"), names = layer("names"), more = layer("more");

  /* ---- placement: most important first; anything that would collide is left out ---- */
  const placed = [];
  const inside = insideDisc(C);
  function place(group, f, cls, lines, spots, size) {
    for (const [dx, dy, anchor] of spots) {
      const t = group.append("text").attr("class", cls).attr("text-anchor", anchor).attr("x", f.x + dx).attr("y", f.y + dy);
      if (size) t.style("font-size", size + "px");
      lines.forEach((s, i) => t.append("tspan").attr("x", f.x + dx).attr("dy", i ? "1.2em" : 0).text(s));
      const b = t.node().getBBox();
      if (inside(b) && !placed.some(p => overlap(p, b))) { placed.push(b); return true; }
      t.remove();
    }
    return false;
  }
  const around = r => aroundPoint(r, 12, 6);
  const drift = step => driftBy(step, 4);
  const caps = s => s.toUpperCase().split(" ");

  for (const s of S.sites) {
    const g = sitesL.append("g").attr("transform", `translate(${s.x},${s.y})`);
    siteMark(g);
    placed.push({ x: s.x - 6, y: s.y - 6, width: 12, height: 12 });
  }

  if (!hills) {
  names.append("path").attr("id", "apen").attr("d", d3.line().curve(d3.curveBasis)(S.apenninus)).attr("fill", "none");
  const ap = names.append("text").attr("class", "range arc");
  ap.append("textPath").attr("href", "#apen").attr("startOffset", "50%").attr("text-anchor", "middle").text("MONTES APENNINUS");
  for (let k = 0; k < ap.node().getNumberOfChars(); k++) placed.push(ap.node().getExtentOfChar(k));
  }

  // Equator longitudes, landing sites and famous craters first; area names then drift around them.
  for (const g of S.graticule.filter(g => g.kind === "lon")) placed.push({ x: g.pts[60][0] - 14, y: g.pts[60][1] - 15, width: 28, height: 14 });
  for (const s of S.sites) place(sitesL, s, "sitename", [s.name], around(9));
  for (const f of S.features.filter(f => f.famous && f.tier === 1)) feature(names, f);

  const seas = S.features.filter(f => f.kind === "Mare" || f.kind === "Oceanus").sort((a, b) => b.d - a.d);
  for (const f of seas) {
    const size = (hills ? .72 : 1) * (f.d > 1500 ? 34 : f.d > 900 ? 30 : f.d > 500 ? 23 : f.d > 300 ? 18 : 14);
    const words = caps(f.name);
    place(names, f, hills ? "sea quiet" : "sea", f.d > 250 && words.length > 1 ? words : [words.join(" ")], drift(size), size);
  }

  const bySize = tier => S.features.filter(f => f.tier === tier && !["Mare", "Oceanus"].includes(f.kind) && f.name !== "Montes Apenninus")
    .filter(f => !(tier === 1 && f.famous)).sort((a, b) => b.d - a.d);
  function feature(group, f) {
    if (f.kind === "Crater")
      return f.r > 34 || T.big_craters.includes(f.name) ? place(group, f, "crater big", [f.name], [[0, 5, "middle"], [0, -f.r * .45, "middle"], [0, f.r * .55, "middle"], ...around(f.r + 3)])
        : place(group, f, "crater", [f.name], around(Math.max(f.r, 3) + 2));
    if (f.kind === "Mons") return place(group, f, f.name.startsWith("Montes") ? "range small" : "mons", [f.name.startsWith("Montes") ? f.name.toUpperCase() : f.name], drift(12));
    return place(group, f, "lake", [f.name], drift(11));
  }
  if (!hills) for (const f of bySize(1)) feature(names, f);

  // Height figures go in after the main names, so they never push a name off.
  for (const [x, y, a, level] of S.clabels) {
    const b = { x: x - 17, y: y - 10, width: 34, height: 20 };
    if (!inside(b) || placed.some(p => overlap(p, b))) continue;
    placed.push(b);
    figures.append("text").attr("class", "cfig").attr("text-anchor", "middle")
      .attr("transform", `translate(${x},${y}) rotate(${a})`).attr("y", 3.3).text(fmt(level));
  }
  if (!hills) for (const f of bySize(2)) feature(more, f);

  /* ---- summits: marked by drop, more of them as the map is enlarged ----
     Order of claim on the space: range names, named mountains, then unnamed heights. */
  const peaksL = layer("summits"), fixed = placed.length;
  const tri = r => `M0,${-r * 1.15}L${r},${r * .6}L${-r},${r * .6}Z`;
  const shape = (s, r) => s.drop >= 2000 ? tri(r) : d3.symbol(d3.symbolCircle, Math.PI * (r * .72) ** 2)();
  const radius = (s, u) => (s.drop >= 2000 ? 6.2 : s.drop >= 1000 ? 5 : 4) * u;
  const boxAt = (s, r) => ({ x: s.x - r, y: s.y - r, width: 2 * r, height: 2 * r });

  function mark(s, u) {
    const p = peaksL.append("path").attr("d", shape(s, radius(s, u))).attr("transform", `translate(${s.x},${s.y})`)
      .attr("class", s.rim ? "top" : "peak").style("stroke-width", (s.rim ? 1.5 : .8) * u + "px");
    p.append("title").text([s.name, `${fmt(s.h)} m`, s.drop === null ? "" : `drop ${s.drop} m`,
      s.rim ? `rim of ${s.rim}` : s.central ? `central peak of ${s.central}` : ""].filter(x => x).join(", "));
  }
  // A label beside its mark; if `far`, it may stand off at the end of a leader line.
  function label(s, lines, u, cls, size, far) {
    const t = peaksL.append("text").attr("class", cls).style("font-size", size * u + "px").style("stroke-width", 2.6 * u + "px");
    const dirs = [[1, 0], [-1, 0], [0, -1], [0, 1], [.8, -.7], [.8, .7], [-.8, -.7], [-.8, .7], [.97, -.26], [.97, .26], [-.97, -.26], [-.97, .26], [.26, -.97], [-.26, -.97], [.26, .97], [-.26, .97]];
    for (const dist of far ? [8, 14, 24, 36, 50, 66, 84, 105, 130, 160, 190] : [8]) {
      for (const [cx, cy] of dirs) {
        const anchor = cx > .3 ? "start" : cx < -.3 ? "end" : "middle";
        const x = s.x + cx * dist * u, h = lines.length * 12 * u;
        const y = s.y + cy * dist * u + (cy > .3 ? 9 * u : cy < -.3 ? -h + 10 * u : -h / 2 + 10 * u);
        t.attr("text-anchor", anchor).selectAll("*").remove();
        lines.forEach((line, i) => t.append("tspan").attr("x", x).attr("y", y + i * 12 * u).text(line));
        const b = t.node().getBBox();
        // A leader may not run through another name or mark, or later names through it.
        const own = boxAt(s, radius(s, u) + 9 * u);  // neighbouring marks may touch the start
        const steps = dist > 12 ? d3.range(5, dist - 1, 3).map(d => ({ x: s.x + cx * d * u - u, y: s.y + cy * d * u - u, width: 2 * u, height: 2 * u })) : [];
        if (inside(b) && !placed.some(p => overlap(p, b)) && !steps.some(q => !overlap(own, q) && placed.some(p => !(p.width < 14 * u && overlap(own, p)) && overlap(p, q)))) {
          placed.push(b, ...steps);
          if (dist > 12) peaksL.insert("line", "text").attr("class", "leader").style("stroke-width", .8 * u + "px")
            .attr("x1", s.x + cx * 5 * u).attr("y1", s.y + cy * 5 * u)
            .attr("x2", s.x + cx * (dist - 2) * u).attr("y2", s.y + cy * (dist - 2) * u);
          return true;
        }
      }
    }
    t.remove();
    return false;
  }

  // Where summits crowd together their labels are placed by hand: offsets from the
  // mark to the first line of the label, in screen pixels.
  const HAND = T.by_hand;
  function handLabel(s, u) {
    const [dx, dy, anchor] = HAND[s.name], x = s.x + dx * u, y = s.y + dy * u;
    const t = peaksL.append("text").attr("class", "summit named").attr("text-anchor", anchor)
      .style("font-size", 12 * u + "px").style("stroke-width", 2.6 * u + "px");
    [s.name, fmt(s.h)].forEach((line, i) => t.append("tspan").attr("x", x).attr("y", y + i * 12 * u).text(line));
    const b = t.node().getBBox();
    placed.push(b);
    // Leader from just outside the mark to the nearest edge of the label.
    const ex = Math.max(b.x, Math.min(s.x, b.x + b.width)), ey = Math.max(b.y, Math.min(s.y, b.y + b.height));
    const len = Math.hypot(ex - s.x, ey - s.y), at = d => [s.x + (ex - s.x) * d / len, s.y + (ey - s.y) * d / len];
    peaksL.insert("line", "text").attr("class", "leader").style("stroke-width", .8 * u + "px")
      .attr("x1", at(5 * u)[0]).attr("y1", at(5 * u)[1]).attr("x2", ex).attr("y2", ey);
    for (let d = 6 * u; d < len; d += 3 * u) placed.push({ x: at(d)[0] - u, y: at(d)[1] - u, width: 2 * u, height: 2 * u });
  }

  // Range names, sized to the length of the range and set along its high ground.
  function rangeName(r, i, u, marks, shrink = 1) {
    let best = null;
    for (const off of [0, 14, -14, 26, -26, 40, -40, 54, -54, 70, -70, 88, -88]) for (const along of [50, 36, 64, 78, 22]) {
      const a = r.pts[0], z = r.pts[r.pts.length - 1], len = Math.hypot(z[0] - a[0], z[1] - a[1]);
      const nx = -(z[1] - a[1]) / len, ny = (z[0] - a[0]) / len;
      const path = peaksL.append("path").attr("id", `range${i}_${off}_${along}`).attr("fill", "none")
        .attr("d", d3.line().curve(d3.curveBasis)(r.pts.map(([x, y]) => [x + off * nx, y + off * ny])));
      const t = peaksL.append("text").attr("class", "ridge").style("font-size", "20px");
      t.append("textPath").attr("href", `#range${i}_${off}_${along}`).attr("startOffset", along + "%").attr("text-anchor", "middle").text(r.name.toUpperCase());
      const size = Math.max(10, Math.min(22, 20 * 1.15 * r.length / t.node().getComputedTextLength())) * shrink;
      t.style("font-size", size + "px");
      const boxes = d3.range(t.node().getNumberOfChars()).map(k => t.node().getExtentOfChar(k));
      const clash = boxes.some(b => placed.some(p => overlap(p, b)));
      const cost = boxes.filter(b => marks.some(p => overlap(p, b))).length * 3 + Math.abs(off) / 10 + Math.abs(along - 50) / 10;
      // Reject names that would run off the end of their curve or over the limb.
      const mid = path.node().getTotalLength() * along / 100, halfText = t.node().getComputedTextLength() / 2;
      const whole = mid - halfText >= 0 && mid + halfText <= path.node().getTotalLength() && boxes.every(inside);
      if (whole && !clash && (!best || cost < best.cost)) {
        if (best) { best.t.remove(); best.path.remove(); }
        best = { cost, t, path, boxes };
      } else { t.remove(); path.remove(); }
    }
    if (best) placed.push(...best.boxes);
    else if (shrink === 1) rangeName(r, i, u, marks, .8);
    else console.log("no room for", r.name);
  }

  function drawSummits(minDrop, k, z = 1) {  // k: screen pixels per map unit
    peaksL.selectAll("*").remove();
    placed.length = fixed;
    const u = 1 / k;
    const first = T.first_summits;
    const rank = s => first.includes(s.name) ? first.indexOf(s.name) : first.length;
    const named = S.summits.filter(s => s.name).sort((a, b) => rank(a) - rank(b) || (b.drop || 0) - (a.drop || 0));
    const rest = S.summits.filter(s => !s.name && s.drop >= minDrop).sort((a, b) => b.drop - a.drop);
    for (const s of named) { placed.push(boxAt(s, radius(s, u))); mark(s, u); }
    for (const s of named) if (HAND[s.name]) handLabel(s, u);
    // Range names go down first (they can only slide along their range); the named
    // mountains can always reach free space with a leader line.
    const marks = rest.filter(s => s.drop >= 2000).map(s => boxAt(s, radius(s, u)));
    S.ranges.forEach((r, i) => rangeName(r, i, u, marks));
    for (const s of named)
      if (!HAND[s.name] && !label(s, [s.name, fmt(s.h)], u, "summit named", 12, true)) console.log("no room for", s.name);
    peaksL.selectAll("text.ridge").style("opacity", z < 1.8 ? 1 : .3);  // let the summits through
    const shown = [];
    for (const s of rest) {
      const box = boxAt(s, radius(s, u));
      if (placed.some(p => overlap(p, box))) continue;
      placed.push(box);
      mark(s, u);
      shown.push(s);
    }
    for (const s of shown) label(s, [fmt(s.h)], u, "summit", 10.5, false);
  }
  if (hills) drawSummits(2000, 1);

  /* ---- limb, degrees, title, key ---- */
  discBorder(frame, C);
  discDegrees(frame.append("g"), S.graticule, C, D, 11, 19);

  const text = textOn(svg);
  text(40, 82, "title", levelled ? "THE MOON WITH SEAS" : "THE MOON");
  
  const subtitle = text(40, 122, "subtitle", levelled ? `An imaginary near side, with water to ${fmt(S.level)} m` : hills ? "Mountains of the near side" : "The near side");
  text(W - 40, 82, "sheetno", levelled ? "Sheet 2, with seas" : hills ? "Sheet 3" : "Sheet 2", "end");
  text(W - 40, 116, "note", S.gravity ? "Heights in metres above a surface of equal gravity potential" : "Heights in metres from a 1737.4 km sphere", "end");
  text(W - 40, 138, "note", "Contours every 1000 m", "end");

  const ky = H - 118;
  text(40, ky, "keyhead", "Height, metres");
  const col = d3.scaleLinear().domain(S.ramp.map(d => d[0])).range(S.ramp.map(d => d[1]));
  d3.range(-6000, 6000, 1000).forEach((h, i) => {
    svg.append("rect").attr("x", 40 + i * 36).attr("y", ky + 12).attr("width", 36).attr("height", 18).attr("fill", col(h + 500)).attr("stroke", "#555").attr("stroke-width", .4);
    if (i % 2 === 0) text(40 + i * 36, ky + 46, "key", fmt(h), "middle");
  });
  const row = (x, y, draw, label) => keyRow(svg, x, y, draw, label);
  row(540, ky + 6, g => g.append("rect").attr("width", 34).attr("y", -9).attr("height", 18).attr("fill", "#aec6d3").attr("stroke", "#4f7f9b"), levelled ? "Below sea level" : "Mare (dark, smooth lava)");
  if (!hills) row(540, ky + 36, g => siteMark(g, 17), "Spacecraft landing site");

  if (hills) {
    const mark = (d, cls) => g => g.append("path").attr("d", d).attr("transform", "translate(17,0)").attr("class", cls).style("stroke-width", cls === "top" ? "1.5px" : ".8px");
    row(840, ky + 6, mark(tri(6.5), "peak"), "Summit, drop 2000 m or more");
    row(840, ky + 36, mark(tri(6.5), "top"), "Hollow: on a crater rim");
    row(1140, ky + 6, mark(d3.symbol(d3.symbolCircle, 46)(), "peak"), "Drop 500 to 2000 m (zoom in)");
    text(1140, ky + 41, "key", "Named mountains always shown");
  }

  // Scale bar, true at the centre of the disc.
  const km = D / (4 * 1737.4), bar = 1000 * km, bx = W - 40 - bar;
  text(bx, ky, "keyhead", "Kilometres at the centre");
  scaleBar(svg, bx, ky, km, 1000, [0, 500, 1000]);
  text(W - 40, ky + 66, "note", "Scale doubles towards the edge", "end");
  if (hills) text(40, H - 44, "credit", "Drop: height of a summit above the lowest pass leading to higher ground (topographic prominence), found on a 950 m grid. Unnamed summits are given by height alone.");
  text(40, H - 24, "credit", levelled ? "Heights: LRO LOLA. Gravity: GRAIL GRGM1200A to degree 360, with rotation and the Earth tide. Names: IAU Gazetteer. Data via USGS Astrogeology and NASA." : "Heights: LRO LOLA. Mare outlines: from LRO camera (WAC) brightness and terrain smoothness, approximate. Names: IAU Gazetteer. Data via USGS Astrogeology.");
  text(W - 40, H - 24, "credit", "Stereographic projection. Relief lit from the upper left, heights ×3 for shading only.", "end");

  /* ---- controls on the interactive page ---- */
  const tools = document.getElementById("bar");
  d3.select(".layer-more").style("display", "none");
  if (hills) d3.select(".layer-sites").style("display", "none");
  if (tools) {
    for (const [name, label, on] of [["names", "Names", 1], ...(hills ? [["summits", "Summits", 1]] : [["more", "More names", 0]]), ["contours", "Contours", 1], ["sites", "Landing sites", hills ? 0 : 1], ["graticule", "Lat/long", 1], ...(levelled ? [] : [["seas", "Seas", 1]])]) {
      toggle(tools, label, on, checked => {
        svg.selectAll(".layer-" + name).style("display", checked ? null : "none");
        if (name === "seas") base.attr("href", checked ? BASE.mare : BASE.plain);
      });
    }
    if (levelled) seaSlider(tools);
    const out = readout(tools);
    let fit;
    const whole = zoomControls(tools, svg, W, H, 500, W * 2, w => { fit = w; if (hills) resummit(); });
    fit = whole;
    function resummit() {  // constant size on screen, lower threshold as you go in
      const z = fit / whole;
      drawSummits(z < 1.3 ? 2000 : z < 2.5 ? 1000 : 500, Math.max(fit / W, .8), z);
      names.selectAll("text.sea").style("opacity", z < 1.8 ? 1 : .3);
    }
    if (hills) resummit();
    const grid = await loadGrid(HEIGHTS);
    map.on("pointermove", e => {
      const [px, py] = d3.pointer(e, frame.node());
      const at = discLatLon(px, py, C);
      if (!at) return;
      const [lat, lon] = at;
      const [r, g] = gridAt(grid, px / D, py / D);
      out.textContent = `${latName(+lat.toFixed(1))} ${lonName(+lon.toFixed(1))} · ${fmt(r * 256 + g - 10000)} m`;
    });
  }
  /* Redraw the sea at another level: dry relief, then flooded pixels over it. */
  async function seaSlider(tools) {
    const wrap = document.createElement("label");
    wrap.innerHTML = `Sea level <input type="range" min="-3500" max="0" step="50" value="${S.level}" style="width:260px"> <b></b>`;
    tools.append(wrap);
    const slider = wrap.querySelector("input"), shown = wrap.querySelector("b");
    shown.textContent = `${fmt(S.level)} m`;
    const load = async src => { const i = new Image(); i.src = src; await i.decode(); return i; };
    const [dry, light, height] = await Promise.all([load(BASE.plain), load(LIGHT), load(LEVELS)]);
    const n = height.width;
    const cv = Object.assign(document.createElement("canvas"), { width: n, height: n });
    const cx = cv.getContext("2d", { willReadFrequently: true });
    const pixels = img => { cx.drawImage(img, 0, 0, n, n); return cx.getImageData(0, 0, n, n).data.slice(); };
    const land = pixels(dry), lit = pixels(light), code = pixels(height);
    const sea = d3.scaleLinear().domain([-6000, -3000, -1000, 1000]).range(["#94aec0", "#a9c3d1", "#bfd3dc", "#ccdbe0"]).clamp(true);
    const colours = d3.range(256).map(k => { const c = d3.rgb(sea(k * 25 - 5000)); return [c.r, c.g, c.b]; });
    const draw = level => {
      const limit = (level + 5000) / 25, out = new ImageData(new Uint8ClampedArray(land), n, n);
      const half = n / 2;
      for (let y = 0; y < n - 1; y++)
        for (let x = 0; x < n - 1; x++) {
          if (Math.hypot(x - half, y - half) > half - 1) continue;
          const p = 4 * (y * n + x), wet = code[p] < limit;
          if (wet !== code[p + 4] < limit || wet !== code[p + 4 * n] < limit) out.data.set([79, 127, 155], p);
          else if (wet) for (let k = 0; k < 3; k++) out.data[p + k] = colours[code[p]][k] * lit[p + k] / 200;
        }
      cx.putImageData(out, 0, 0);
      base.attr("href", cv.toDataURL("image/jpeg", .9));
    };
    let pending = false;
    slider.oninput = () => {
      shown.textContent = `${fmt(+slider.value)} m`;
      subtitle.text(`An imaginary near side, with water to ${fmt(+slider.value)} m`);
      d3.select(".layer-seas").style("display", "none");
      if (pending) return;
      pending = true;
      setTimeout(() => { pending = false; draw(+slider.value); }, 60);
    };
  }
  window.ready = true;
})();
