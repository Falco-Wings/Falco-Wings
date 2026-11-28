/* Falco Wings demo UI. Polls /api/state; each ingest arrives on its own schedule. */
"use strict";
const API = "/api";
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const hhmm = m => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.round(m % 60)).padStart(2, "0")}`;
const COLORS = { spoofing: "#c46fd6", jamming: "#d9a13b", anomaly: "#d9a13b" };
const kv = rows => `<table class="kv">${rows.filter(Boolean).map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join("")}</table>`;
const tUTC = iso => iso ? iso.slice(11, 19) + " UTC" : "";

let STATE = {}, LAST = {}, TRACKS = null, GFW = null, customPt = null, playing = null, firstLoad = true;
let tNow = 1080, SC = null;

// ---------------------------------------------------------------- map
const BASEMAP = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";
const FALLBACK_STYLE = { version: 8, glyphs: "https://tiles.basemaps.cartocdn.com/v/20261118-01/fonts/{fontstack}/{range}.pbf", sources: {},
  layers: [{ id: "bg", type: "background", paint: { "background-color": "#0d1117" } }] };
const map = new maplibregl.Map({
  container: "map", style: FALLBACK_STYLE,
  center: [5.0, 54.7], zoom: 7.2, attributionControl: { compact: true },
});
// load the basemap, but never let a slow/blocked tile CDN stop the demo
fetch(BASEMAP).then(r => r.ok ? r.json() : Promise.reject()).then(st => {
  if (mapReady) swapBase(st); else map.once("load", () => swapBase(st));
}).catch(() => console.warn("basemap unavailable, using plain background"));
let mapReady = false;
function swapBase(st) {
  try { map.setGlyphs(st.glyphs); if (st.sprite) map.setSprite(st.sprite); } catch (e) { console.warn(e); }
  // insert basemap sources/layers below our own layers
  for (const [id, src] of Object.entries(st.sources)) if (!map.getSource(id)) map.addSource(id, src);
  const first = map.getStyle().layers.find(l => l.id !== "bg");
  for (const l of st.layers) if (!map.getLayer(l.id)) { try { map.addLayer(l, first ? first.id : undefined); } catch (e) { console.warn("basemap layer", l.id, e.message); } }
  if (map.getLayer("bg")) map.removeLayer("bg");
}
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");

const FC = (features = []) => ({ type: "FeatureCollection", features });
const pt = (lon, lat, p = {}) => ({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties: p });

map.on("load", () => {
  mapReady = true;
  const src = id => map.addSource(id, { type: "geojson", data: FC() });
  ["bbox", "reported", "ellipse", "track", "emitter", "emitterLbl", "dets", "vessels", "trails", "darkev", "darkevLbl", "gfw", "custom"].forEach(src);
  // watch area (set per scenario)
  map.addLayer({ id: "bbox", type: "line", source: "bbox", paint: { "line-color": "#38bdf8", "line-opacity": .35, "line-width": 1, "line-dasharray": [4, 3] } });
  map.addLayer({ id: "reported", type: "line", source: "reported", paint: { "line-color": "#d9a13b", "line-opacity": .55, "line-width": 1, "line-dasharray": [1, 2] } });
  map.addLayer({ id: "reported-lbl", type: "symbol", source: "reported", layout: { "text-field": ["get", "label"], "text-size": 10, "text-font": ["Montserrat Medium"], "symbol-placement": "line", "text-offset": [0, -.8] }, paint: { "text-color": "#d9a13b", "text-halo-color": "#0d1117", "text-halo-width": 1.5 } });
  // GFW density (real)
  map.addLayer({ id: "gfw", type: "circle", source: "gfw", layout: { visibility: "none" }, paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, 2.5, 10, 9], "circle-color": "#3fb39f", "circle-opacity": ["interpolate", ["linear"], ["get", "vh"], 1, .25, 5, .8], "circle-blur": .6 } });
  // AIS
  map.addLayer({ id: "trails", type: "line", source: "trails", paint: { "line-color": ["case", ["get", "dark"], "#e0525e", "#8fb3cc"], "line-opacity": ["case", ["get", "dark"], .75, .28], "line-width": ["case", ["get", "dark"], 1.6, 1] } });
  map.addLayer({ id: "vessels", type: "symbol", source: "vessels", layout: { "icon-image": "vessel", "icon-size": .55, "icon-rotate": ["get", "hdg"], "icon-rotation-alignment": "map", "icon-allow-overlap": true } });
  map.addLayer({ id: "darkev-ring", type: "circle", source: "darkev", paint: { "circle-radius": 9, "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": "#e0525e", "circle-stroke-width": 2 } });
  map.addLayer({ id: "darkev-lbl", type: "symbol", source: "darkevLbl", layout: { "text-field": ["concat", "AIS off ", ["get", "t"]], "text-size": 10, "text-font": ["Montserrat Medium"], "text-offset": [0, 1.5], "text-allow-overlap": true }, paint: { "text-color": "#e99aa1", "text-halo-color": "#0d1117", "text-halo-width": 1.5 } });
  // radar detections
  map.addLayer({ id: "dets-halo", type: "circle", source: "dets", filter: ["==", ["get", "suspect"], true], paint: { "circle-radius": 13, "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": "#e0525e", "circle-stroke-width": 1.2 } });
  map.addLayer({ id: "dets", type: "circle", source: "dets", paint: {
    "circle-radius": ["interpolate", ["linear"], ["get", "extent_m"], 40, 3.5, 300, 7.5],
    "circle-color": ["match", ["get", "status"], "dark_candidate", "#e0525e", "ais_present", "#3fb39f", "#5f6b7a"],
    "circle-stroke-color": "#0d1117", "circle-stroke-width": 1,
    "circle-opacity": ["match", ["get", "status"], "in_port", .45, .95] } });
  // Falco
  map.addLayer({ id: "track", type: "line", source: "track", paint: { "line-color": "#c46fd6", "line-width": 1.2, "line-opacity": .5, "line-dasharray": [2, 3] } });
  map.addLayer({ id: "ellipse-fill", type: "fill", source: "ellipse", paint: { "fill-color": ["get", "color"], "fill-opacity": .08 } });
  map.addLayer({ id: "ellipse-line", type: "line", source: "ellipse", paint: { "line-color": ["get", "color"], "line-width": 1.5 } });
  map.addLayer({ id: "emitter", type: "circle", source: "emitter", paint: { "circle-radius": 5, "circle-color": ["get", "color"], "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } });
  map.addLayer({ id: "emitter-lbl", type: "symbol", source: "emitterLbl", layout: { "text-field": ["get", "label"], "text-size": 11, "text-font": ["Montserrat Medium"], "text-offset": [0, -1.6], "text-allow-overlap": true }, paint: { "text-color": ["get", "color"], "text-halo-color": "#0d1117", "text-halo-width": 1.8 } });
  map.addLayer({ id: "custom", type: "circle", source: "custom", paint: { "circle-radius": 7, "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": "#c46fd6", "circle-stroke-width": 2 } });

  // vessel icon
  const c = document.createElement("canvas"); c.width = c.height = 32; const g = c.getContext("2d");
  g.fillStyle = "#e2e8f0"; g.strokeStyle = "#0d1117"; g.lineWidth = 2; g.beginPath(); g.moveTo(16, 3); g.lineTo(25, 27); g.lineTo(16, 22); g.lineTo(7, 27); g.closePath(); g.stroke(); g.fill();
  map.addImage("vessel", g.getImageData(0, 0, 32, 32));

  popups();
  poll();
  setInterval(poll, 1500);
  if (SC) applyScenario(SC, true);
});

const poly = b => ({ type: "Polygon", coordinates: [[[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]], [b[0], b[1]]]] });
function applyScenario(sc, force) {
  const changed = !SC || SC.id !== sc.id;
  SC = sc;
  if (!changed && !force) return;
  const sel = $("#scenarioSel"); if (sel.value !== sc.id) sel.value = sc.id;
  $("#scenRegion").textContent = sc.region;
  $("#tlHint").textContent = sc.event.start_min != null ? `event ${hhmm(sc.event.start_min)}–${hhmm(sc.event.end_min)} UTC` : "";
  // passes and presets
  $("#s1Pass").innerHTML = Object.entries(sc.passes).map(([k, p]) => `<option value="${k}"${k === sc.default_pass ? " selected" : ""}>${esc(p.label)}</option>`).join("");
  $("#falcoPreset").innerHTML = Object.entries(sc.presets).map(([k, p]) => `<option value="${k}"${k === sc.default_preset ? " selected" : ""}>${esc(p.label)}</option>`).join("") + '<option value="custom">Emitter: click on map</option>';
  $("#scenNote").textContent = sc.event.text;
  if (!mapReady) return;
  const b = sc.bbox;
  map.getSource("bbox").setData(FC([{ type: "Feature", properties: {}, geometry: poly([b.west, b.south, b.east, b.north]) }]));
  const ra = sc.reported_area;
  map.getSource("reported").setData(FC(ra ? [{ type: "Feature", properties: { label: "reported source area (press / GPSJam)" }, geometry: poly([ra.lon_min, ra.lat_min, ra.lon_max, ra.lat_max]) }] : []));
  map.jumpTo({ center: sc.view.center, zoom: sc.view.zoom });
  GFW = null; map.getSource("gfw").setData(FC());
  fetch(sc.gfw_file).then(r => r.ok ? r.json() : null).then(d => { if (!d || SC.id !== sc.id) return; GFW = d; map.getSource("gfw").setData(FC(d.presence.map(p => pt(p.lon, p.lat, p)))); }).catch(() => {});
  drawAis();
}

function popups() {
  const pop = new maplibregl.Popup({ closeButton: false, offset: 10 });
  const hover = (layer, html) => {
    map.on("mousemove", layer, e => { map.getCanvas().style.cursor = "pointer"; pop.setLngLat(e.lngLat).setHTML(html(e.features[0].properties)).addTo(map); });
    map.on("mouseleave", layer, () => { map.getCanvas().style.cursor = ""; pop.remove(); });
  };
  hover("dets", p => `<b>${esc(p.id)}</b> ${esc(p.status.replace("_", " "))}<br><span class="muted">${(+p.lat).toFixed(4)}°N ${(+p.lon).toFixed(4)}°E · ${p.extent_m} m · VV ${p.peak_vv_db} dB<br>Sentinel-1 ${esc(p.time)} · GFW match: ${esc(p.gfw_match)}</span>`);
  hover("vessels", p => `<b>${esc(p.name || p.id)}</b> ${esc(p.type)} · flag ${esc(p.flag)}<br><span class="muted">${(+p.sog).toFixed(1)} kn · heading ${Math.round((+p.hdg + 360) % 360)}° · ${TRACKS && TRACKS.simulated ? "simulated track" : esc(TRACKS && TRACKS.track_kind || "AIS track")}</span>`);
  hover("darkev-ring", p => `<b>${esc(p.name)}</b> switched AIS off<br><span class="muted">${esc(p.text)}</span>`);
  map.on("click", "dets", e => openChip(JSON.parse(e.features[0].properties.json)));
  map.on("click", e => {
    if ($("#falcoPreset").value !== "custom") return;
    if (map.queryRenderedFeatures(e.point, { layers: ["dets"] }).length) return;
    customPt = { lat: +e.lngLat.lat.toFixed(4), lon: +e.lngLat.lng.toFixed(4) };
    map.getSource("custom").setData(FC([pt(customPt.lon, customPt.lat)]));
    toast(`Emitter placed at ${customPt.lat.toFixed(3)}N ${customPt.lon.toFixed(3)}E`, "#c46fd6");
  });
}

// ---------------------------------------------------------------- API
async function post(path, body = {}) {
  const r = await fetch(API + path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) toast(`Request failed: ${path}`, "#e0525e");
  return r.json().catch(() => ({}));
}

async function poll() {
  let d;
  try { d = await (await fetch(API + "/state", { cache: "no-store" })).json(); } catch { return; }
  if (d.config && firstLoad) initConfig(d.config);
  if (d.scenario) applyScenario(d.scenario);
  STATE = d.state || {};
  for (const k of ["FALCO", "AIS", "S1", "RESULT"]) {
    const s = STATE[k], key = s ? s.status + s.updated : "none";
    if (key !== LAST[k]) {
      const prev = LAST[k]; LAST[k] = key;
      render(k, s, !firstLoad && prev !== undefined);
    }
  }
  renderLog(d.logs || []);
  renderLink(STATE.BRIDGE, d.server_time);
  firstLoad = false;
}

function initConfig(cfg) {
  $("#scenarioSel").innerHTML = Object.entries(cfg.scenarios || {}).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("");
  const sel = $("#aisSource"); sel.innerHTML = "";
  for (const [k, a] of Object.entries(cfg.adapters)) {
    const o = document.createElement("option"); o.value = k;
    o.textContent = a.label + (a.configured ? (a.live ? " (live)" : "") : (k === "emsa_cmss" ? " · authorised users only" : " · needs API key"));
    sel.appendChild(o);
  }
}

// ---------------------------------------------------------------- render
function setStatus(k, s) {
  const card = $(`#card-${k}`), st = $(".status", card);
  const status = s ? s.status : "idle";
  st.dataset.s = status;
  st.textContent = status === "arrived" ? "received " + (s.updated || "").slice(11, 19) : ({ idle: "waiting", requested: "requested", processing: "processing", error: "error" }[status] || status);
  $(".stage", card).textContent = s && s.status !== "arrived" ? (s.stage || (s.body && s.body.error) || "") : "";
  if (s && s.status === "error") $(".stage", card).textContent = s.body.error || "error";
}

function render(k, s, animate) {
  if (k === "RESULT") return renderResult(s ? s.body : null, animate);
  setStatus(k, s);
  const card = $(`#card-${k}`), res = $(".result", card);
  if (!s || s.status !== "arrived") {
    res.innerHTML = "";
    if (k === "S1") s1Steps(s);
    clearLayer(k);
    return;
  }
  if (animate) { card.classList.add("flash"); setTimeout(() => card.classList.remove("flash"), 1500); }
  if (k === "FALCO") renderFalco(s.body, res, animate);
  if (k === "AIS") renderAis(s.body, res, animate);
  if (k === "S1") { s1Steps(s); renderS1(s.body, res, animate); }
}

function clearLayer(k) {
  if (!map.isStyleLoaded()) return;
  if (k === "FALCO") ["ellipse", "track", "emitter", "emitterLbl"].forEach(id => map.getSource(id).setData(FC()));
  if (k === "AIS") { TRACKS = null; if (playing) play(); ["vessels", "trails", "darkev", "darkevLbl"].forEach(id => map.getSource(id).setData(FC())); $("#tlMarks").innerHTML = ""; $("#tlNote").textContent = "Request AIS history to replay the day"; }
  if (k === "S1") { map.getSource("dets").setData(FC()); if (map.getLayer("radar")) { map.removeLayer("radar"); map.removeSource("radar"); } }
}

function renderFalco(b, res, animate) {
  const e = b.ellipse, col = COLORS[b.kind] || "#fbbf24";
  map.getSource("ellipse").setData(FC([{ type: "Feature", properties: { color: col }, geometry: { type: "Polygon", coordinates: [e.polygon] } }]));
  const box = e.shape === "box";
  const em = FC([pt(e.lon, e.lat, { color: col, label: box ? `${b.kind} · reported area ${2 * e.a_km}×${2 * e.b_km} km` : `${b.kind} · ${e.a_km}×${e.b_km} km (95%)` })]);
  map.getSource("emitter").setData(em); map.getSource("emitterLbl").setData(em);
  if (box) {
    map.getSource("track").setData(FC());
    renderFalcoBox(b, e, res);
    if (animate) { toast(b.origin === "falco-udp" ? `Falco hardware: ${b.kind} reported, ${(b.satellites || []).length} satellite(s) flagged` : `Falco: ${b.kind} area reported`); map.fitBounds([[e.bounds[0], e.bounds[1]], [e.bounds[2], e.bounds[3]]], { padding: 60, maxZoom: 10 }); }
    return;
  }
  // ground track
  const az = b.pass.azimuth_deg * Math.PI / 180, L = 4.5, la = b.pass.tca_lat, lo = b.pass.tca_lon, k = 1 / Math.cos(la * Math.PI / 180);
  map.getSource("track").setData(FC([{ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[lo - Math.sin(az) * L * k, la - Math.cos(az) * L], [lo + Math.sin(az) * L * k, la + Math.cos(az) * L]] } }]));
  const rf = b.rf, hw = b.origin === "falco-udp";
  res.innerHTML = kv([
    ["Classification", `<span class="k-${b.kind}">${esc(b.kind.toUpperCase())}</span>, confidence ${Math.round(b.confidence * 100)}%`],
    ["Event", `${esc(b.event_id)} ${hw ? '<span class="flag">hardware</span>' : '<span class="flag">simulated</span>'}`],
    ["Pass TCA", `${esc(b.time.slice(0, 10))} ${esc(b.time.slice(11, 19))} UTC`],
    ["Emitter estimate", `${e.lat.toFixed(4)}°N ${e.lon.toFixed(4)}°E`],
    ["95% ellipse", `${e.a_km} × ${e.b_km} km, az ${e.azimuth_deg}°`],
    ["C/N0 drop · AGC", `${rf.cn0_drop_db} dB · ${rf.agc_change_db} dB`],
    ["OSNMA tag failures", rf.osnma_fail_ratio ? Math.round(rf.osnma_fail_ratio * 100) + "%" : "n/a (no auth data)"],
    ["Doppler fit", `${e.n_samples} samples, rms ${e.rms_hz} Hz`],
    b.fit_error_km != null ? ["Fit error vs. truth", `${b.fit_error_km} km`] : null,
    hw ? ["Received over UDP", tUTC(b.rx_utc)] : null,
  ]) + spark(b.doppler) + `<div class="note">${esc(b.why)}. ${esc(b.scenario.label)}${hw ? (b.scenario.doppler_source && b.scenario.doppler_source !== "hardware" ? "; orbit + Doppler " + esc(b.scenario.doppler_source) : "") : "; emulated packet, no RF transmitted"}.</div>`;
  if (animate) {
    toast(`${b.origin === "falco-udp" ? "Falco hardware" : "Falco downlink"}: ${b.kind} located (${e.a_km}×${e.b_km} km ellipse)`, col);
    map.flyTo({ center: [e.lon, e.lat], zoom: 9.3, speed: .8 });
  }
}

function renderFalcoBox(b, e, res) {
  const c = b.ccsds || {}, sc = b.scenario || {}, ba = sc.board_area;
  res.innerHTML = kv([
    ["Classification", `<span class="k-${b.kind}">${esc(b.kind.toUpperCase())}</span>${b.confidence ? `, confidence ${Math.round(b.confidence * 100)}%` : ""}`],
    ["Event", `${esc(b.event_id)} <span class="flag">${b.origin === "falco-udp" ? "hardware" : "simulated"}</span>`],
    ["Event time", `${esc(b.time.slice(0, 10))} ${esc(b.time.slice(11, 19))} UTC`],
    b.origin === "falco-udp" ? ["Received (host)", tUTC(b.rx_utc)] : null,
    b.ccsds ? ["CCSDS", `APID ${esc(c.apid)} · seq ${c.seq} · ${c.size} B · board t+${((c.elapsed_ms || 0) / 1000).toFixed(1)} s`] : null,
    ["Search area", `${e.bounds[0].toFixed(3)}–${e.bounds[2].toFixed(3)}°E, ${e.bounds[1].toFixed(3)}–${e.bounds[3].toFixed(3)}°N`],
    ["Area size", `${(2 * e.a_km).toFixed(0)} × ${(2 * e.b_km).toFixed(0)} km (box, no error ellipse)`],
    ba ? ["Board area (as sent)", `${ba.lon_min}–${ba.lon_max}°E, ${ba.lat_min}–${ba.lat_max}°N`] : null,
  ]) + (b.origin !== "falco-udp" ? `<div class="note">${esc(sc.label || "")}. ${esc(SC && SC.event.reported_kind ? "Public reports describe this event as " + SC.event.reported_kind + "." : "")}</div>` : `<table class="kv" style="margin-top:6px"><tr><td>Flagged satellites</td><td></td></tr>${(b.satellites || []).map(sv =>
      `<tr><td>${esc(sv.id)} · ${esc((sv.signals || []).join("+"))}</td><td>${esc(sv.reason_text)} · ${sv.confidence}%</td></tr>`).join("") || "<tr><td>none</td><td></td></tr>"}</table>
    <div class="note">${esc(sc.label || "")}.${SC && SC.event.reported_kind && SC.event.reported_kind !== b.kind ? " Note: public reports describe this event as " + esc(SC.event.reported_kind) + "; the board flags " + esc(b.kind) + "." : ""}</div>`);
}

function spark(samples) {
  const xs = samples.map(s => s[0]), ys = samples.map(s => s[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const P = samples.map(s => [((s[0] - x0) / (x1 - x0)) * 296 + 2, 42 - ((s[1] - y0) / (y1 - y0 || 1)) * 38]);
  return `<svg class="spark" viewBox="0 0 300 46" preserveAspectRatio="none">
    <polyline fill="none" stroke="#c46fd6" stroke-width="1.2" points="${P.map(p => p.join(",")).join(" ")}"/>
    ${P.map(p => `<rect x="${p[0] - 1}" y="${p[1] - 1}" width="2" height="2" fill="#d7dee8"/>`).join("")}
    <text x="4" y="44" fill="#5d6878" font-size="8" font-family="IBM Plex Mono">Doppler, ${(Math.round((y1 - y0) / 100) / 10).toFixed(1)} kHz over ${x1 - x0} s</text></svg>`;
}

async function renderAis(b, res, animate) {
  const c = b.counts;
  res.innerHTML = kv([
    ["Source", esc(b.label)],
    ["Window", `${esc(b.window[0].slice(0, 10))} ${esc(b.window[0].slice(11, 16))}–${esc(b.window[1].slice(11, 16))} UTC`],
    ["Vessels seen in area", c.vessels],
    ["Entered during window", c.entered],
    ["Left the area", c.left],
    ["AIS switched off at sea", `<span style="color:var(--red)">${c.went_dark}</span>`],
    ["AIS gaps > 1.5 h, then back", c.gaps],
  ]) + `<div class="note">${b.source_detail ? esc(b.source_detail) + " " : ""}${b.simulated_tracks ? "Track geometry is simulated around real GFW AIS-matched Sentinel-1 positions; vessel IDs are placeholders. " : ""}Other adapters: GFW API, aisstream.io (live), Copernicus Maritime Surveillance (authorised users).</div>`;
  if (b.tracks_url) {
    TRACKS = await (await fetch(b.tracks_url)).json();
    $("#trackSrc").textContent = TRACKS.simulated ? "simulated geometry" : (TRACKS.track_kind || "GFW AIS");
    TRACKS.summary = Object.fromEntries(b.vessels.map(v => [v.id, v]));
  }
  // timeline marks
  const marks = [];
  b.vessels.forEach(v => v.events.forEach(ev => { if (ev.type === "went_dark" || ev.type === "gap") marks.push({ t: ev.t, c: "#e0525e", l: "" }); }));
  const tm = iso => +iso.slice(11, 13) * 60 + +iso.slice(14, 16);
  Object.values(SC.passes).forEach(p => { const t = tm(p.time); marks.push({ t, c: "#4ea1d3", l: `${p.platform.replace("Sentinel-", "S")} ${hhmm(t)}`, left: t > 1000 }); });
  if (SC.event.start_min != null) marks.push({ t: SC.event.start_min, c: "#d9a13b", l: "", w: SC.event.end_min - SC.event.start_min });
  else { const t = tm(SC.falco_time); marks.push({ t, c: "#c46fd6", l: `Falco ${hhmm(t)}`, left: true }); }
  $("#tlMarks").innerHTML = marks.map(m => `<i style="left:${m.t / 1080 * 100}%;background:${m.c};color:${m.c}${m.w ? `;width:${m.w / 1080 * 100}%;opacity:.5` : ""}">${m.l ? `<b${m.left ? ' style="left:auto;right:3px"' : ""}>${m.l}</b>` : ""}</i>`).join("");
  $("#tlNote").textContent = `${c.vessels} vessels · red marks: AIS switched off · ${b.simulated_tracks ? "simulated tracks" : "AIS tracks"}`;
  drawAis();
  if (animate) {
    toast(`AIS history in: ${c.vessels} vessels, ${c.went_dark + c.gaps} went dark`, "#3fb39f");
    if (!playing) { tNow = 0; play(); }
  }
}

function posAt(v, m) {
  const p = v.pts;
  for (let i = 0; i < p.length - 1; i++) {
    if (p[i][0] <= m && m <= p[i + 1][0]) {
      if (p[i + 1][0] - p[i][0] > 25) return null;
      const f = (m - p[i][0]) / Math.max(1, p[i + 1][0] - p[i][0]);
      const la = p[i][1] + f * (p[i + 1][1] - p[i][1]), lo = p[i][2] + f * (p[i + 1][2] - p[i][2]);
      const hdg = Math.atan2((p[i + 1][2] - p[i][2]) * Math.cos(la * Math.PI / 180), p[i + 1][1] - p[i][1]) * 180 / Math.PI;
      return { la, lo, hdg, sog: p[i][3] };
    }
  }
  if (p.length && Math.abs(p[p.length - 1][0] - m) < 6) return { la: p[p.length - 1][1], lo: p[p.length - 1][2], hdg: 0, sog: p[p.length - 1][3] };
  return null;
}

function drawAis() {
  $("#tlClock").textContent = `${SC ? SC.day : ""} ${hhmm(tNow)} UTC`;
  $("#tl").value = tNow;
  if (!TRACKS || !map.isStyleLoaded()) return;
  const V = [], T = [], D = [];
  for (const v of TRACKS.vessels) {
    const sm = TRACKS.summary[v.id] || {}, dark = sm.status === "went_dark" || sm.status === "gap";
    const p = posAt(v, tNow);
    if (p) V.push(pt(p.lo, p.la, { id: v.id, name: v.name, type: v.type, flag: v.flag, sog: p.sog, hdg: p.hdg }));
    const tr = v.pts.filter(q => q[0] <= tNow && q[0] >= tNow - (dark ? 600 : 120)).map(q => [q[2], q[1]]);
    if (tr.length > 1) T.push({ type: "Feature", properties: { dark }, geometry: { type: "LineString", coordinates: tr } });
    (sm.events || []).forEach(ev => {
      if ((ev.type === "went_dark" || ev.type === "gap") && ev.at && tNow >= ev.t && (ev.type === "went_dark" || tNow < ev.t_back))
        D.push(pt(ev.at[1], ev.at[0], { t: hhmm(ev.t), name: v.name, text: ev.text }));
    });
  }
  map.getSource("vessels").setData(FC(V));
  map.getSource("trails").setData(FC(T));
  map.getSource("darkev").setData(FC(D)); map.getSource("darkevLbl").setData(FC(D));
}

function play() {
  if (playing) { clearInterval(playing); playing = null; $("#playIcon").innerHTML = '<path d="M7 5v14l12-7z"/>'; return; }
  if (tNow >= 1080) tNow = 0;
  $("#playIcon").innerHTML = '<path d="M6 5h4v14H6zM14 5h4v14h-4z"/>';
  playing = setInterval(() => { tNow = Math.min(1080, tNow + 6); drawAis(); if (tNow >= 1080) play(); }, 60);
}
$("#play").onclick = play;
$("#tl").oninput = e => { tNow = +e.target.value; drawAis(); };

function s1Steps(s) {
  const el = $("#s1Steps"); el.classList.toggle("show", !!s);
  const stage = !s ? -1 : s.status === "arrived" ? 4 : s.status === "requested" ? 0 : /queued/.test(s.stage || "") ? 1 : 2;
  el.querySelectorAll("span").forEach((sp, i) => { sp.className = i < stage ? "done" : i === stage ? "on" : ""; });
}

function renderS1(b, res, animate) {
  const c = b.counts;
  if (map.getLayer("radar")) { map.removeLayer("radar"); map.removeSource("radar"); }
  if (b.backdrop && b.backdrop.bounds) {
    const [[w, s], [e, n]] = b.backdrop.bounds;
    map.addSource("radar", { type: "image", url: b.backdrop.url, coordinates: [[w, n], [e, n], [e, s], [w, s]] });
    map.addLayer({ id: "radar", type: "raster", source: "radar", paint: { "raster-opacity": 0, "raster-opacity-transition": { duration: 1500 } }, layout: { visibility: $("#lyrRadar").checked ? "visible" : "none" } }, "bbox");
    setTimeout(() => map.getLayer("radar") && map.setPaintProperty("radar", "raster-opacity", .6), 50);
  }
  updateDets();
  res.innerHTML = kv([
    ["Platform", `${esc(b.platform)}, IW GRD VV+VH`],
    ["Acquired", `${esc(b.time.slice(0, 10))} ${esc(b.time.slice(11, 16))} UTC`],
    ["Objects detected", b.n],
    ["No AIS within 1.5 km", `<span style="color:var(--red)">${c.dark_candidate || 0}</span>`],
    ["With AIS", c.ais_present || 0],
    b.filtered ? ["Filtered out", `${b.filtered.fixed_structure} wind-farm / platform returns, ${b.filtered.speckle_lt5px} speckle (&lt;5 px)`] : ["Static (both passes)", `${c.static_object || 0}`],
    ["openEO job", esc(b.job_id)],
  ]) + `<div class="note">${esc(b.source)}, replayed. Click a ship on the map for its 10 m radar chip.</div>`;
  if (animate) toast(`Sentinel-1 picture in: ${b.n} ships, ${c.dark_candidate || 0} without AIS`, "#38bdf8");
}

function updateDets() {
  const s1 = STATE.S1 && STATE.S1.status === "arrived" ? STATE.S1.body : null;
  if (!s1 || !map.getSource("dets")) return;
  const r = STATE.RESULT ? STATE.RESULT.body : null;
  const sus = new Set((r && r.suspects || []).filter(x => x.dark).map(x => x.id));
  map.getSource("dets").setData(FC(s1.detections.map(d => pt(d.lon, d.lat, { ...d, suspect: sus.has(d.id), json: JSON.stringify(d) }))));
}

function renderResult(r, animate) {
  const level = r ? r.level : "standby";
  const pill = $("#alertPill"); pill.className = "lvl " + level; pill.textContent = { standby: "STANDBY", watch: "WATCH", low: "LOW", medium: "ELEVATED", high: "ALERT" }[level] || level.toUpperCase();
  const hl = $("#headline"); hl.className = "headline " + level;
  $(".hl-level", hl).textContent = ({ standby: "STANDBY", watch: "INTERFERENCE DETECTED", low: "NO SHIP-BORNE SOURCE FOUND", medium: "LEADS FOUND", high: "LIKELY SOURCE IDENTIFIED" }[level] || level);
  $("#assessTime").textContent = STATE.RESULT ? "updated " + (STATE.RESULT.updated || "").slice(11, 19) + " UTC" : "";
  $(".hl-text", hl).textContent = r ? r.headline : "Waiting for a Falco interference event";
  ["falco", "ais", "s1"].forEach(k => $(`#checks [data-k=${k}]`).classList.toggle("on", !!(r && r.have[k])));
  updateDets();
  // suspects
  const list = r ? [...r.suspects, ...r.near.filter(n => n.dark).slice(0, 3)] : [];
  $("#suspectCount").textContent = r && r.suspects.length ? `${r.suspects.length} inside, ${r.suspects.filter(s => s.dark).length} without AIS` : "";
  $("#suspects").innerHTML = list.length ? list.map((s, i) => {
    const inside = r.suspects.includes(s);
    return `<div class="sus ${s.dark ? "dark" : ""} ${i === 0 && s.dark && inside ? "top" : ""}" data-id="${esc(s.id)}">
      ${s.chip ? `<img src="${esc(s.chip)}" alt="">` : `<div class="noimg">no chip</div>`}
      <div class="sus-body">
        <div class="sus-top"><span><span class="rank">#${i + 1}</span><span class="sus-id">${esc(s.id)}</span></span>
          <span class="sc">${s.dark ? "score " + s.score.toFixed(2) : ""}</span></div>
        <div class="sus-meta">${s.lat.toFixed(4)}°N ${s.lon.toFixed(4)}°E · ${s.extent_m} m · VV ${s.peak_vv_db} dB</div>
        <div class="sus-meta">${inside ? `${s.dist_km} km from centre, ${s.norm_dist} of area radius` : `<span style="color:var(--amber)">outside area, ${s.dist_km} km from centre</span>`} · ${s.dark ? '<span style="color:var(--red)">no AIS</span>' : "AIS"}</div>
        ${s.possible_identity ? `<div class="ident">Possible match: ${esc(s.possible_identity.id)} ${esc(s.possible_identity.type)}${s.possible_identity.length_m ? " " + s.possible_identity.length_m + " m" : ""}, AIS off ${esc(s.possible_identity.ais_off)} UTC, last position ${s.possible_identity.dist_km} km away</div>` : ""}
        ${s.ais ? `<div class="ident ok">AIS: ${esc(s.ais.name)} · ${esc(s.ais.type)}</div>` : ""}
      </div></div>`;
  }).join("") : `<div class="empty">${r && r.have.falco && r.have.s1 ? "No radar target inside or near the ellipse." : "Leads appear once the ellipse and radar data are in."}</div>`;
  document.querySelectorAll(".sus").forEach(el => el.onclick = () => {
    const s = list.find(x => x.id === el.dataset.id); map.flyTo({ center: [s.lon, s.lat], zoom: 11.5, speed: .9 }); openChip(s);
  });
  // went dark
  const dk = r ? r.dark_near_ellipse : [];
  $("#darkList").innerHTML = dk.length ? dk.map(d => `<div class="darkrow" data-lat="${d.at[0]}" data-lon="${d.at[1]}"><span><span class="mono">${esc(d.id)}</span> ${esc(d.type)}${d.length_m ? ", " + d.length_m + " m" : ""}<br><span class="muted">${esc(d.text)}</span></span><span class="mono">${d.dist_km} km</span></div>`).join("")
    : `<div class="empty">${r && r.have.falco && r.have.ais ? "No AIS switch-offs near the ellipse." : "Needs the ellipse and AIS history."}</div>`;
  document.querySelectorAll(".darkrow").forEach(el => el.onclick = () => { tNow = 1080; drawAis(); map.flyTo({ center: [+el.dataset.lon, +el.dataset.lat], zoom: 10.5 }); });
  if (animate && r && r.level === "high") toast("Likely source identified", "#e0525e");
}

let lastLogKey = "";
function renderLog(logs) {
  const key = logs.length ? logs[0].ts : "";
  if (key === lastLogKey) return; lastLogKey = key;
  $("#log").innerHTML = logs.slice(0, 40).map(l => `<div><time>${esc(l.ts.slice(11, 19))}</time><span class="src">${esc(l.source)}</span><span class="${esc(l.level)}">${esc(l.msg)}</span></div>`).join("") || '<div class="empty">No activity yet.</div>';
}

function openChip(d) {
  if (!d.chip) return;
  $("#chipImg").src = d.chip;
  $("#chipCap").textContent = `${d.id} · Sentinel-1 VV 10 m, 3×3 km chip · ${d.extent_m} m object · ${d.lat.toFixed(4)}N ${d.lon.toFixed(4)}E`;
  $("#chipModal").classList.remove("hidden");
}
$("#chipModal").onclick = () => $("#chipModal").classList.add("hidden");

function toast(msg) {
  const d = new Date();
  $("#ticker").textContent = `${d.toISOString().slice(11, 19)} UTC  ${msg}`;
}

// ---------------------------------------------------------------- controls
$("#falcoPreset").onchange = e => {
  map.getCanvas().classList.toggle("pick", e.target.value === "custom");
  if (e.target.value === "custom") toast("Click on the map to place the emitter", "#c46fd6");
  else map.getSource("custom").setData(FC());
};
$("#btnFalco").onclick = async () => {
  const p = $("#falcoPreset").value, body = { preset: p === "custom" ? SC.default_preset : p };
  if (p === "custom") { if (!customPt) return toast("Click the map first to place the emitter", "#fbbf24"); Object.assign(body, customPt, { kind: SC.event.reported_kind || "spoofing" }); }
  await post("/falco", body); poll();
};
$("#btnAis").onclick = async () => { await post("/ais", { source: $("#aisSource").value }); poll(); };
$("#btnS1").onclick = async () => { await post("/sentinel", { pass: $("#s1Pass").value }); poll(); };
$("#reset").onclick = async () => { if (playing) play(); await post("/reset"); customPt = null; map.getSource("custom").setData(FC()); if (SC) map.flyTo({ center: SC.view.center, zoom: SC.view.zoom }); poll(); };
$("#runAll").onclick = async () => {
  const b = $("#runAll"); b.disabled = true;
  await post("/reset"); await new Promise(r => setTimeout(r, 900)); poll();
  toast(`Scenario: ${SC.label}. Falco event ${SC.falco_time.slice(11, 16)} UTC`, "#c46fd6");
  if (typeof falcoMode !== "undefined" && falcoMode === "udp") toast("Hardware mode: the Falco event will come from the UDP bridge", "#34d399");
  else await post("/falco", { preset: $("#falcoPreset").value === "custom" ? SC.default_preset : $("#falcoPreset").value });
  setTimeout(() => post("/sentinel", { pass: SC.default_pass }), 2500);
  setTimeout(() => post("/ais", { source: "gfw_replay", delay_s: 4 }), 4500);
  setTimeout(() => { b.disabled = false; }, 15000);
};
["lyrRadar", "lyrTracks", "lyrGfw"].forEach(id => $("#" + id).onchange = e => {
  const v = e.target.checked ? "visible" : "none";
  const layers = { lyrRadar: ["radar"], lyrTracks: ["trails", "vessels", "darkev-ring", "darkev-lbl"], lyrGfw: ["gfw"] }[id];
  layers.forEach(l => map.getLayer(l) && map.setLayoutProperty(l, "visibility", v));
});

// ---------------------------------------------------------------- Falco hardware link (UDP bridge)
let falcoMode = "sim";
try { falcoMode = localStorage.getItem("falcoMode") || "sim"; } catch {}
function setMode(m) {
  falcoMode = m;
  try { localStorage.setItem("falcoMode", m); } catch {}
  document.querySelectorAll("#falcoMode button").forEach(b => b.classList.toggle("on", b.dataset.m === m));
  $("#simControls").classList.toggle("hidden", m !== "sim");
  $("#udpPanel").classList.toggle("hidden", m !== "udp");
  $("#card-FALCO .card-sub").innerHTML = m === "udp" ? "Falco hardware → UDP → laptop bridge → API → IoT Core" : "IoT Core topic <code>falco/events</code> → classify + Doppler fit";
}
document.querySelectorAll("#falcoMode button").forEach(b => b.onclick = () => setMode(b.dataset.m));
setMode(falcoMode);

let lastEventSeen = null;
function renderLink(br, serverNow) {
  const pill = $("#linkPill"), dot = $("#linkDot"), b = br && br.body;
  const age = b && serverNow ? serverNow - b.server_seen : 1e9;
  const st = age < 12 ? "on" : age < 60 ? "stale" : "off";
  pill.className = "ind " + (st === "off" ? "" : st);
  pill.querySelector(".ldot").className = "ldot " + (st === "off" ? "" : st);
  dot.className = "ldot " + (st === "off" ? "" : st);
  if (!b || st === "off") {
    $("#linkText").textContent = "Bridge offline";
    $("#linkMeta").innerHTML = "Start <code>aws-cloud/ground-bridge/falco_udp_bridge.py</code> on the laptop next to Falco";
    $("#liveChart").innerHTML = ""; $("#linkLast").textContent = "";
    return;
  }
  const rxAge = b.last_rx ? (Date.parse(b.sent_utc) - Date.parse(b.last_rx)) / 1000 : null;
  $("#linkText").textContent = st === "on" ? (rxAge !== null && rxAge < 5 ? "Live · Falco streaming" : "Bridge online · no data from Falco") : "Link stale";
  $("#linkMeta").innerHTML = `${esc(b.bridge_id)} · udp ${esc(b.listen)}${b.falco_addr ? " ← " + esc(b.falco_addr) : ""}<br>${b.valid} valid of ${b.packets_rx} rx · seq ${b.last_seq ?? "–"} · ${b.events_tx} event(s) forwarded · area mode ${esc(b.area_mode || "")}`;
  // live link chart: packets per second (expect 20), lost/bad packets, spoofing flag
  const S = b.status || [];
  if (S.length > 1) {
    const n = S.length, X = i => 2 + i * 296 / (n - 1), Y = v => 50 - Math.min(v, 25) / 25 * 42;
    const flag = S.map((x, i) => x.detected ? `<rect x="${X(i) - 296 / (n - 1) / 2}" y="6" width="${296 / (n - 1) + .5}" height="46" fill="rgba(196,111,214,.16)"/>` : "").join("");
    const loss = S.map((x, i) => (x.lost + x.bad) ? `<rect x="${X(i) - 1}" y="${Y(x.lost + x.bad)}" width="2" height="${50 - Y(x.lost + x.bad)}" fill="#e0525e"/>` : "").join("");
    const last = S[n - 1];
    $("#liveChart").innerHTML = `${flag}<line x1="0" x2="300" y1="${Y(20)}" y2="${Y(20)}" stroke="#2f3a4a" stroke-dasharray="2 2"/>
      <polyline fill="none" stroke="#4ea1d3" stroke-width="1.3" points="${S.map((x, i) => `${X(i)},${Y(x.pkts)}`).join(" ")}"/>${loss}
      <text x="4" y="10" fill="#4ea1d3" font-size="9" font-family="IBM Plex Mono">${last.pkts} pkt/s</text>
      <text x="70" y="10" fill="#e0525e" font-size="9" font-family="IBM Plex Mono">lost ${b.lost} (${b.loss_pct}%) · CRC err ${b.crc_err}</text>
      <text x="232" y="10" fill="${b.detected ? "#c46fd6" : "#8a96a8"}" font-size="9" font-family="IBM Plex Mono">${b.detected ? "SPOOFING" : "clear"}</text>`;
  }
  const le = b.last_event;
  $("#linkLast").textContent = le ? `Last forwarded: ${le.id} at ${le.rx_utc.slice(11, 19)} UTC · ${le.accepted ? "accepted" : "rejected"} by cloud` : "Forwarding starts when the board flags spoofing.";
  if (le && le.id !== lastEventSeen) {
    if (lastEventSeen !== null) toast(`Falco hardware event ${le.id} received over UDP`, "#34d399");
    lastEventSeen = le.id;
  }
}

$("#scenarioSel").onchange = async e => {
  if (playing) play();
  await post("/scenario", { id: e.target.value }); customPt = null;
  map.getSource("custom") && map.getSource("custom").setData(FC()); poll();
};
