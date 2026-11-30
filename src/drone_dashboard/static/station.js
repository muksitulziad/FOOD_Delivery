"use strict";

const byId = id => document.getElementById(id);
const buttons = [...document.querySelectorAll("[data-command]")];
const colors = {home: "#93cbfa", restaurant: "#ffc179", customer: "#c5aaff", drone: "#b8f57a"};
const labels = {home: "Home", restaurant: "Restaurant", customer: "Customer"};
const canvas = byId("map");
const finite = Number.isFinite;
let snapshot = {};
let lastUpdate = 0;
let streamOpen = false;
let pending = false;
let lastNotice = null;
let previousLogs = "";

function format(value, digits = 1) {
  return finite(value) ? value.toFixed(digits) : "—";
}

function humanize(value) {
  if (!value) return "—";
  const words = value.toLowerCase().replaceAll("_", " ");
  return words[0].toUpperCase() + words.slice(1);
}

function updateConnection() {
  const feed = streamOpen && performance.now() - lastUpdate < 5500;
  const live = feed && snapshot.connected === true;
  byId("connection").textContent = live ? "Drone connected" : feed ? "Drone disconnected" : "Telemetry offline";
  byId("connection").classList.toggle("live", live);
  for (const button of buttons) button.disabled = pending || !live;
  return live;
}

function drawMap() {
  const box = canvas.getBoundingClientRect();
  if (!box.width || !box.height) return;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const w = box.width, h = box.height;
  const px = Math.round(w * ratio), py = Math.round(h * ratio);
  if (canvas.width !== px || canvas.height !== py) {
    canvas.width = px;
    canvas.height = py;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const size = snapshot.world_size;
  const zones = snapshot.zones || {};
  const valid = p => Array.isArray(p) && p.length >= 2 && p.slice(0, 2).every(finite);
  const ready = finite(size) && size > 0 && Object.keys(labels).every(key => valid(zones[key]));
  byId("map-empty").hidden = ready;
  if (!ready) return;

  const scale = (Math.min(w, h) - 60) / size;
  const project = p => [w / 2 + p[0] * scale, h / 2 - p[1] * scale];
  const spacing = 10 ** Math.floor(Math.log10(size / 5));
  const step = spacing * scale;
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#27353d";
  ctx.beginPath();
  for (let x = (w / 2) % step; x < w; x += step) { ctx.moveTo(x, 0); ctx.lineTo(x, h); }
  for (let y = (h / 2) % step; y < h; y += step) { ctx.moveTo(0, y); ctx.lineTo(w, y); }
  ctx.stroke();
  ctx.strokeStyle = "#51636e";
  ctx.setLineDash([3, 5]);
  ctx.strokeRect((w - size * scale) / 2, (h - size * scale) / 2, size * scale, size * scale);
  ctx.setLineDash([]);
  ctx.font = '12px "IBM Plex Mono", Consolas, monospace';
  ctx.fillStyle = "#acbbc3";
  ctx.fillText("↑ N", 16, 24);
  ctx.fillText(format(spacing, 0) + " m / grid", 16, h - 13);

  for (const [key, label] of Object.entries(labels)) {
    const [x, y] = project(zones[key]);
    ctx.fillStyle = colors[key];
    ctx.save();
    ctx.translate(x, y);
    if (key === "restaurant") {
      ctx.beginPath(); ctx.arc(0, 0, 5, 0, Math.PI * 2); ctx.fill();
    } else if (key === "home") {
      ctx.strokeStyle = colors[key]; ctx.lineWidth = 2; ctx.strokeRect(-5, -5, 10, 10);
    } else {
      ctx.rotate(Math.PI / 4); ctx.fillRect(-4, -4, 8, 8);
    }
    ctx.restore();
    const labelX = Math.min(x + 9, w - ctx.measureText(label).width - 6);
    ctx.lineWidth = 4; ctx.strokeStyle = "#162127";
    ctx.strokeText(label, labelX, y - 7);
    ctx.fillText(label, labelX, y - 7);
  }
  if (updateConnection() && valid(snapshot.position)) {
    const [x, y] = project(snapshot.position);
    ctx.fillStyle = colors.drone; ctx.strokeStyle = colors.drone;
    ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(x, y, 10, 0, 2 * Math.PI); ctx.stroke();
    ctx.beginPath(); ctx.arc(x, y, 4, 0, 2 * Math.PI); ctx.fill();
  }
  canvas.setAttribute("aria-label", "Mission map. " + Object.entries(labels).map(
    ([key, label]) => label + " at " + zones[key].slice(0, 2).join(", ") + " metres east and north."
  ).join(" "));
}

function render(data) {
  snapshot = data;
  lastUpdate = performance.now();
  updateConnection();
  for (const key of ["altitude", "speed", "battery"]) byId(key).textContent = format(data[key]);
  byId("deliveries").textContent = format(data.deliveries, 0);
  byId("position").textContent = Array.isArray(data.position) ? data.position.map(x => format(x)).join(" / ") + " m" : "—";
  byId("package").textContent = humanize(data.package);
  byId("charging").textContent = typeof data.charging === "boolean" ? (data.charging ? "Active" : "Inactive") : "—";
  byId("state").textContent = data.state ? humanize(data.state) : "Awaiting mission state";
  byId("progress-value").textContent = finite(data.progress) ? format(data.progress, 0) + "%" : "—";
  if (finite(data.progress)) byId("progress").value = data.progress;
  else byId("progress").removeAttribute("value");
  const logs = Array.isArray(data.logs) ? data.logs : [];
  const logKey = JSON.stringify(logs);
  if (logKey !== previousLogs) {
    previousLogs = logKey;
    byId("logs").replaceChildren(...logs.slice().reverse().map(line => {
      const item = document.createElement("li");
      item.textContent = line;
      return item;
    }));
    byId("no-logs").hidden = logs.length > 0;
  }
  if (!data.notification) {
    lastNotice = null;
    byId("notification").hidden = true;
  } else if (data.notification.id !== lastNotice) {
    lastNotice = data.notification.id;
    byId("notice-text").textContent = data.notification.text;
    byId("notification").hidden = false;
  }
  drawMap();
}

for (const button of buttons) {
  button.addEventListener("click", async () => {
    if (pending || !updateConnection()) return;
    pending = true;
    updateConnection();
    const result = byId("result");
    result.hidden = false;
    result.textContent = "Sending command…";
    try {
      const response = await fetch("/api/" + button.dataset.command, {method: "POST"});
      const body = await response.json();
      result.textContent = response.ok ? body.message : (body.detail || body.message || "Command rejected");
    } catch {
      result.textContent = "Command response unavailable. Check the mission log.";
    } finally {
      pending = false;
      updateConnection();
    }
  });
}

byId("dismiss").addEventListener("click", () => { byId("notification").hidden = true; });
new ResizeObserver(drawMap).observe(canvas);
setInterval(() => { if (!updateConnection()) drawMap(); }, 2000);

let retry = 500;
function connect() {
  const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  ws.onopen = () => { streamOpen = true; retry = 500; };
  ws.onmessage = event => {
    try { render(JSON.parse(event.data)); } catch { ws.close(); }
  };
  ws.onclose = () => {
    streamOpen = false;
    updateConnection();
    drawMap();
    setTimeout(connect, retry);
    retry = Math.min(retry * 2, 5000);
  };
}

fetch("/api/status").then(response => response.ok ? response.json() : null)
  .then(data => { if (data && lastUpdate === 0) render(data); }).catch(() => {});
connect();
