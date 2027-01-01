/* What every sheet shares.  Each sheet script decides what to letter and in what order. */
const fmt = v => (v < 0 ? "\u2212" : "") + Math.abs(v);
const latName = v => v === 0 ? "0°" : `${Math.abs(v)}°${v > 0 ? "N" : "S"}`;
const lonName = v => v === 0 ? "0°" : `${Math.abs(v)}°${v > 0 ? "E" : "W"}`;

const loadFonts = () => Promise.all(["400 12px Lato", "italic 400 12px Lato", "700 12px Lato",
  "400 12px 'EB Garamond'", "italic 400 12px 'EB Garamond'", "600 12px 'EB Garamond'"]
  .map(f => document.fonts.load(f)));

/* ---- placing names ---- */
const overlap = (a, b) => a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
// Whether a box lies wholly inside a disc of radius C.
const insideDisc = C => b => [[b.x, b.y], [b.x + b.width, b.y], [b.x, b.y + b.height], [b.x + b.width, b.y + b.height]]
  .every(([x, y]) => Math.hypot(x - C, y - C) < C - 3);
// Places to try around a mark of radius r: [dx, dy, anchor].
const aroundPoint = (r, below, diagonal) => [[r, 4, "start"], [-r, 4, "end"], [0, -r - 3, "middle"], [0, r + below, "middle"],
  [r * .7, -r * .7, "start"], [r * .7, r + diagonal, "start"], [-r * .7, -r * .7, "end"], [-r * .7, r + diagonal, "end"]];
// Places for area names, nearest first, so that big names always find room.
const driftBy = (step, rings) => {
  const out = [[0, 0, "middle"]];
  for (let k = 1; k <= rings; k++)
    for (const [a, b] of [[0, 1], [0, -1], [1, 0], [-1, 0], [1, 1], [-1, -1], [1, -1], [-1, 1]])
      out.push([a * k * step, b * k * step, "middle"]);
  return out;
};

/* ---- the sheet and its furniture ---- */
function newSheet(W, H) {
  const svg = d3.select("#sheet").attr("viewBox", `0 0 ${W} ${H}`).attr("width", W).attr("height", H);
  svg.append("rect").attr("width", W).attr("height", H).attr("fill", "#fbf8f0");
  return svg;
}
const textOn = svg => (x, y, cls, s, anchor = "start") =>
  svg.append("text").attr("x", x).attr("y", y).attr("class", cls).attr("text-anchor", anchor).text(s);

function keyRow(svg, x, y, draw, label, inset = 46) {
  const g = svg.append("g").attr("transform", `translate(${x},${y})`);
  draw(g);
  g.append("text").attr("x", inset).attr("y", 5).attr("class", "key").text(label);
}

function siteMark(g, cx = 0) {
  g.append("circle").attr("cx", cx).attr("r", 5.5).attr("class", "site");
  g.append("circle").attr("cx", cx).attr("r", 1.6).attr("fill", "#a4232b");
}

// Black and white bar of four parts, `length` km long at k pixels per km.
function scaleBar(svg, x, y, k, length, ticks, label = v => v) {
  const bar = length * k;
  for (let i = 0; i < 4; i++)
    svg.append("rect").attr("x", x + i * bar / 4).attr("y", y + 14).attr("width", bar / 4).attr("height", 10)
      .attr("fill", i % 2 ? "#fbf8f0" : "#222").attr("stroke", "#222");
  ticks.forEach(v => textOn(svg)(x + v * k, y + 44, "key", label(v), "middle"));
}

function discBorder(frame, C, gap = 30, width = 3) {
  frame.append("circle").attr("cx", C).attr("cy", C).attr("r", C).attr("fill", "none").attr("stroke", "#222").attr("stroke-width", 1.2);
  frame.append("circle").attr("cx", C).attr("cy", C).attr("r", C + gap).attr("fill", "none").attr("stroke", "#222").attr("stroke-width", width);
}

// Degrees around and across a disc centred on the equator.
function discDegrees(frame, graticule, C, D, top, bottom) {
  const deg = (x, y, s, cls = "deg") => frame.append("text").attr("class", cls).attr("x", x).attr("y", y).attr("text-anchor", "middle").text(s);
  for (const g of graticule.filter(g => g.kind === "lat"))
    for (const end of [g.pts[0], g.pts[g.pts.length - 1]]) {
      const a = Math.atan2(end[1] - C, end[0] - C);
      deg(C + (C + 15) * Math.cos(a), C + (C + 15) * Math.sin(a) + 4, latName(g.v));
    }
  deg(C, -top, "90°N"); deg(C, D + bottom, "90°S");
  for (const g of graticule.filter(g => g.kind === "lon")) {
    const mid = g.pts[(g.pts.length - 1) / 2];
    const v = ((g.v % 360) + 540) % 360 - 180;  // a disc centred on 180 runs past it
    deg(mid[0], mid[1] - 4, v === -180 ? "180°" : lonName(v), "deg eq");
  }
}

/* ---- the interactive page ---- */
function toggle(tools, label, on, change) {
  const l = document.createElement("label");
  l.innerHTML = `<input type="checkbox" ${on ? "checked" : ""}> ${label}`;
  l.firstChild.onchange = e => change(e.target.checked);
  tools.append(l);
}

function readout(tools) {
  const out = document.createElement("span");
  out.id = "readout";
  tools.append(out);
  return out;
}

// − and + buttons that keep the middle of the window where it is.
function zoomControls(tools, svg, W, H, min, max, after = () => {}) {
  let fit = window.innerWidth;
  const zoom = f => {
    const cx = (scrollX + innerWidth / 2) / fit, cy = (scrollY + innerHeight / 2) / fit;
    fit = Math.min(max, Math.max(min, fit * f));
    svg.attr("width", fit).attr("height", fit * H / W);
    scrollTo(cx * fit - innerWidth / 2, cy * fit - innerHeight / 2);
    after(fit);
  };
  for (const [s, f] of [["−", 1 / 1.4], ["+", 1.4]]) {
    const b = document.createElement("button");
    b.textContent = s; b.onclick = () => zoom(f); tools.append(b);
  }
  svg.attr("width", fit).attr("height", fit * H / W);
  return fit;
}

// Decode a picture of packed heights so that it can be read pixel by pixel.
async function loadGrid(src) {
  const img = new Image();
  img.src = src;
  await img.decode();
  const cv = Object.assign(document.createElement("canvas"), { width: img.width, height: img.height });
  const ctx = cv.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);
  return { ctx, w: img.width, h: img.height };
}
const gridAt = (g, fx, fy) => g.ctx.getImageData(Math.floor(fx * g.w), Math.floor(fy * g.h), 1, 1).data;

// Latitude and longitude (degrees) under a point of a stereographic disc C pixels in radius.
function discLatLon(px, py, C, lat0 = 0, lon0 = 0) {
  const x = (px - C) / (C / 2), y = (C - py) / (C / 2), rho = Math.hypot(x, y) || 1e-9;
  if (rho > 2) return null;
  const c = 2 * Math.atan(rho / 2), p0 = lat0 * Math.PI / 180;
  const lat = Math.asin(Math.cos(c) * Math.sin(p0) + y * Math.sin(c) * Math.cos(p0) / rho) * 180 / Math.PI;
  const lon = lon0 + Math.atan2(x * Math.sin(c), rho * Math.cos(p0) * Math.cos(c) - y * Math.sin(p0) * Math.sin(c)) * 180 / Math.PI;
  return [lat, lon];
}
