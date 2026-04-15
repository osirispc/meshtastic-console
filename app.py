from flask import Flask, render_template_string, request, redirect, url_for, jsonify
from meshtastic.serial_interface import SerialInterface
from datetime import datetime
import threading
import time

PORT = "/dev/ttyUSB0"
WEB_PORT = 8420
MAX_MESSAGES = 50
MAX_EVENTS = 100

app = Flask(__name__)

iface = None
iface_lock = threading.Lock()

recent_messages = []
recent_events = []


HTML = r"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Meshtastic Cyberdeck Console</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">

  <link
    rel="stylesheet"
    href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
    crossorigin=""
  />

  <style>
    :root {
      --bg: #07110a;
      --bg2: #0b1710;
      --panel: rgba(10, 22, 14, 0.86);
      --line: #1e4b2b;
      --line-soft: #15331d;
      --text: #8df5a6;
      --text-strong: #cffff0;
      --text-dim: #6ca47a;
      --warn: #ffd166;
      --good: #75ff9b;
      --bad: #ff7a7a;
      --accent: #4dff88;
      --shadow: 0 0 22px rgba(77, 255, 136, 0.08);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      padding: 0;
      background:
        radial-gradient(circle at top, rgba(34, 70, 46, 0.12), transparent 40%),
        linear-gradient(180deg, #050905 0%, #07110a 45%, #050905 100%);
      color: var(--text);
      font-family: "Courier New", Courier, monospace;
      min-height: 100vh;
      position: relative;
      overflow-x: hidden;
    }

    body::before {
      content: "";
      pointer-events: none;
      position: fixed;
      inset: 0;
      background:
        repeating-linear-gradient(
          to bottom,
          rgba(180, 255, 200, 0.025) 0px,
          rgba(180, 255, 200, 0.025) 1px,
          transparent 2px,
          transparent 4px
        );
      opacity: 0.35;
      mix-blend-mode: screen;
    }

    body::after {
      content: "";
      pointer-events: none;
      position: fixed;
      inset: 0;
      box-shadow: inset 0 0 180px rgba(0, 0, 0, 0.55);
    }

    .wrap {
      width: min(1500px, calc(100% - 32px));
      margin: 18px auto 40px;
      position: relative;
      z-index: 1;
    }

    .topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      padding: 12px 16px;
      margin-bottom: 16px;
      border: 1px solid var(--line);
      background: linear-gradient(180deg, rgba(9, 20, 12, 0.96), rgba(8, 16, 10, 0.92));
      box-shadow: var(--shadow);
    }

    .titleblock h1 {
      margin: 0;
      font-size: 28px;
      letter-spacing: 2px;
      color: var(--text-strong);
      text-shadow: 0 0 8px rgba(141, 245, 166, 0.18);
    }

    .titleblock .sub {
      margin-top: 6px;
      color: var(--text-dim);
      font-size: 13px;
      letter-spacing: 1px;
    }

    .statuslamp {
      display: inline-flex;
      align-items: center;
      gap: 10px;
      color: var(--text-strong);
      font-size: 13px;
      white-space: nowrap;
    }

    .lamp {
      width: 11px;
      height: 11px;
      border-radius: 50%;
      background: var(--good);
      box-shadow: 0 0 12px rgba(117, 255, 155, 0.75);
      border: 1px solid rgba(255,255,255,0.2);
    }

    .grid {
      display: grid;
      grid-template-columns: repeat(12, 1fr);
      gap: 16px;
    }

    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      box-shadow: var(--shadow);
      padding: 14px;
      min-width: 0;
    }

    .panel h2 {
      margin: 0 0 12px;
      font-size: 16px;
      color: var(--text-strong);
      letter-spacing: 1px;
    }

    .cards {
      grid-column: span 12;
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 16px;
    }

    .card {
      padding: 14px;
      border: 1px solid var(--line);
      background: linear-gradient(180deg, rgba(10, 18, 12, 0.92), rgba(8, 14, 10, 0.86));
      min-height: 90px;
    }

    .label {
      color: var(--text-dim);
      font-size: 12px;
      letter-spacing: 1px;
      text-transform: uppercase;
      margin-bottom: 10px;
    }

    .value {
      font-size: 24px;
      color: var(--text-strong);
      font-weight: bold;
    }

    .tiny {
      margin-top: 8px;
      font-size: 12px;
      color: var(--text-dim);
    }

    .left {
      grid-column: span 7;
    }

    .right {
      grid-column: span 5;
    }

    .messages {
      grid-column: span 12;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }

    th, td {
      border: 1px solid var(--line-soft);
      padding: 8px;
      text-align: left;
      vertical-align: top;
    }

    th {
      background: rgba(16, 34, 21, 0.95);
      color: var(--text-strong);
      position: sticky;
      top: 0;
      z-index: 2;
    }

    tr:nth-child(even) {
      background: rgba(8, 14, 10, 0.5);
    }

    .table-wrap {
      max-height: 520px;
      overflow: auto;
      border: 1px solid var(--line-soft);
    }

    .feed {
      max-height: 310px;
      overflow: auto;
      border: 1px solid var(--line-soft);
      background: rgba(5, 10, 7, 0.55);
      padding: 10px;
    }

    .feed-item {
      padding: 8px 0;
      border-bottom: 1px solid rgba(30, 75, 43, 0.55);
    }

    .feed-item:last-child {
      border-bottom: none;
    }

    .feed-time {
      color: var(--text-dim);
      font-size: 12px;
      margin-bottom: 4px;
    }

    .feed-main {
      color: var(--text-strong);
      word-break: break-word;
    }

    .feed-sub {
      color: var(--text-dim);
      font-size: 12px;
      margin-top: 3px;
      word-break: break-word;
    }

    .send-form {
      display: grid;
      gap: 10px;
    }

    .send-form label {
      font-size: 12px;
      color: var(--text-dim);
      text-transform: uppercase;
      letter-spacing: 1px;
    }

    .send-form input,
    .send-form select,
    .send-form textarea {
      width: 100%;
      padding: 10px;
      background: rgba(6, 12, 8, 0.95);
      border: 1px solid var(--line);
      color: var(--text-strong);
      font-family: inherit;
      font-size: 13px;
    }

    .send-form textarea {
      min-height: 96px;
      resize: vertical;
    }

    .btn {
      padding: 12px 14px;
      border: 1px solid var(--accent);
      background: linear-gradient(180deg, rgba(13, 39, 19, 0.96), rgba(8, 25, 12, 0.96));
      color: var(--text-strong);
      font-family: inherit;
      font-size: 13px;
      letter-spacing: 1px;
      cursor: pointer;
      text-transform: uppercase;
    }

    .btn:hover {
      filter: brightness(1.1);
    }

    .footer-note {
      margin-top: 10px;
      color: var(--text-dim);
      font-size: 12px;
      line-height: 1.5;
    }

    #map {
      width: 100%;
      height: 430px;
      border: 1px solid var(--line-soft);
      background: #081008;
    }

    .leaflet-popup-content-wrapper,
    .leaflet-popup-tip {
      background: #0d1710;
      color: #cffff0;
      border: 1px solid #24552f;
      box-shadow: 0 0 18px rgba(77,255,136,0.12);
    }

    .map-note {
      margin-top: 10px;
      color: var(--text-dim);
      font-size: 12px;
      line-height: 1.5;
    }

    @media (max-width: 1100px) {
      .cards {
        grid-template-columns: repeat(2, 1fr);
      }
      .left, .right, .messages {
        grid-column: span 12;
      }
    }

    @media (max-width: 700px) {
      .cards {
        grid-template-columns: 1fr;
      }
      .topbar {
        flex-direction: column;
        align-items: flex-start;
      }
      .value {
        font-size: 20px;
      }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <div class="titleblock">
        <h1>MESHTASTIC CYBERDECK CONSOLE</h1>
        <div class="sub" id="subline">
          RADIO LINK {{ "ONLINE" if connected else "OFFLINE" }} :: PORT {{ port }} :: REFRESH {{ refreshed }}
        </div>
      </div>
      <div class="statuslamp">
        <span class="lamp"></span>
        <span id="radio-status">{{ "CONNECTED TO RADIO" if connected else "RADIO OFFLINE" }}</span>
      </div>
    </div>

    <div class="cards">
      <div class="card">
        <div class="label">Known Nodes</div>
        <div class="value" id="stat-total-nodes">{{ stats.total_nodes }}</div>
        <div class="tiny">Known in local node database</div>
      </div>
      <div class="card">
        <div class="label">Direct Nodes</div>
        <div class="value" id="stat-direct-nodes">{{ stats.direct_nodes }}</div>
        <div class="tiny">0 hops away</div>
      </div>
      <div class="card">
        <div class="label">Strongest Signal</div>
        <div class="value" id="stat-best-snr">{{ stats.best_snr }}</div>
        <div class="tiny">Best reported SNR</div>
      </div>
      <div class="card">
        <div class="label">Mapped Nodes</div>
        <div class="value" id="stat-mapped-nodes">{{ stats.mapped_nodes }}</div>
        <div class="tiny">Nodes with coordinates</div>
      </div>
      <div class="card">
        <div class="label">Recent Messages</div>
        <div class="value" id="stat-recent-messages">{{ stats.recent_messages }}</div>
        <div class="tiny">In rolling local memory</div>
      </div>
    </div>

    <div class="grid" style="margin-top:16px;">
      <div class="panel left">
        <h2>TACTICAL MAP</h2>
        <div id="map"></div>
        <div class="map-note">
          Nodes with valid coordinates are plotted here. Some mesh nodes do not publish position, and some positions may be stale.
        </div>
      </div>

      <div class="panel right">
        <h2>TRANSMIT</h2>
        <form class="send-form" method="post" action="/send">
          <div>
            <label for="destination">Destination</label>
            <select name="destination" id="destination">
              <option value="broadcast">Broadcast to channel</option>
              {% for n in sendable_nodes %}
              <option value="{{ n.id }}">{{ n.name }} ({{ n.short }})</option>
              {% endfor %}
            </select>
          </div>

          <div>
            <label for="message">Message</label>
            <textarea name="message" id="message" placeholder="Type transmission..."></textarea>
          </div>

          <button class="btn" type="submit">Transmit</button>
        </form>

        <div class="footer-note">
          Broadcast uses the current primary channel. Direct messages target a known node ID.
        </div>

        <h2 style="margin-top:18px;">SYSTEM EVENTS</h2>
        <div class="feed" id="events-feed">
          {% if events %}
            {% for e in events %}
            <div class="feed-item">
              <div class="feed-time">{{ e.time }}</div>
              <div class="feed-main">{{ e.title }}</div>
              {% if e.detail %}
              <div class="feed-sub">{{ e.detail }}</div>
              {% endif %}
            </div>
            {% endfor %}
          {% else %}
            <div class="feed-item">
              <div class="feed-main">No recent events in memory.</div>
            </div>
          {% endif %}
        </div>
      </div>

      <div class="panel messages">
        <h2>NODE GRID</h2>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Short</th>
                <th>ID</th>
                <th>Model</th>
                <th>SNR</th>
                <th>Hops</th>
                <th>Latitude</th>
                <th>Longitude</th>
                <th>Last Heard</th>
              </tr>
            </thead>
            <tbody id="nodes-body">
              {% for n in nodes %}
              <tr>
                <td>{{ n.name }}</td>
                <td>{{ n.short }}</td>
                <td>{{ n.id }}</td>
                <td>{{ n.model }}</td>
                <td>{{ n.snr }}</td>
                <td>{{ n.hops }}</td>
                <td>{{ n.lat_display }}</td>
                <td>{{ n.lon_display }}</td>
                <td>{{ n.last_heard }}</td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel messages">
        <h2>RECENT MESSAGE TRAFFIC</h2>
        <div class="feed" id="messages-feed">
          {% if messages %}
            {% for m in messages %}
            <div class="feed-item">
              <div class="feed-time">{{ m.time }}</div>
              <div class="feed-main">{{ m.text }}</div>
              <div class="feed-sub">From: {{ m.from_name }} | Channel: {{ m.channel }} | Type: {{ m.kind }}</div>
            </div>
            {% endfor %}
          {% else %}
            <div class="feed-item">
              <div class="feed-main">No messages captured yet in this web session.</div>
              <div class="feed-sub">Keep the console running and incoming traffic will appear here.</div>
            </div>
          {% endif %}
        </div>
      </div>
    </div>
  </div>

  <script
    src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
    crossorigin=""
  ></script>

  <script>
    const initialMapNodes = {{ map_nodes | tojson }};
    const defaultCenter = [41.4993, -81.6944];
    const map = L.map('map', {
      zoomControl: true
    }).setView(defaultCenter, 10);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19
    }).addTo(map);

    let mapLayerGroup = L.layerGroup().addTo(map);
    let hasFitBounds = false;

    function markerColor(hops) {
      if (hops === 0) return '#75ff9b';
      if (hops === 1) return '#b4ff6a';
      if (hops === 2) return '#ffd166';
      return '#ff8c69';
    }

    function renderMap(nodes, preserveView = true) {
      const currentCenter = map.getCenter();
      const currentZoom = map.getZoom();

      mapLayerGroup.clearLayers();

      const bounds = [];

      nodes.forEach(node => {
        if (typeof node.lat === 'number' && typeof node.lon === 'number') {
          const color = markerColor(node.hops);
          const marker = L.circleMarker([node.lat, node.lon], {
            radius: 7,
            color: color,
            fillColor: color,
            fillOpacity: 0.75,
            weight: 1
          });

          const snr = node.snr === null || node.snr === undefined ? 'N/A' : node.snr;
          const hops = node.hops === null || node.hops === undefined ? 'N/A' : node.hops;

          marker.bindPopup(`
            <div style="font-family: monospace; min-width: 180px;">
              <div style="font-weight: bold; margin-bottom: 6px;">${node.name || 'Unknown Node'}</div>
              <div>ID: ${node.id || 'N/A'}</div>
              <div>Model: ${node.model || 'N/A'}</div>
              <div>SNR: ${snr}</div>
              <div>Hops: ${hops}</div>
              <div>Last Heard: ${node.last_heard || 'N/A'}</div>
              <div>Lat: ${node.lat}</div>
              <div>Lon: ${node.lon}</div>
            </div>
          `);

          marker.addTo(mapLayerGroup);
          bounds.push([node.lat, node.lon]);
        }
      });

      if (!hasFitBounds && bounds.length > 0) {
        map.fitBounds(bounds, { padding: [30, 30] });
        hasFitBounds = true;
      } else if (preserveView) {
        map.setView(currentCenter, currentZoom, { animate: false });
      }
    }

    function escapeHtml(value) {
      return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
    }

    function renderNodesTable(nodes) {
      const tbody = document.getElementById('nodes-body');
      tbody.innerHTML = nodes.map(n => `
        <tr>
          <td>${escapeHtml(n.name)}</td>
          <td>${escapeHtml(n.short)}</td>
          <td>${escapeHtml(n.id)}</td>
          <td>${escapeHtml(n.model)}</td>
          <td>${escapeHtml(n.snr)}</td>
          <td>${escapeHtml(n.hops)}</td>
          <td>${escapeHtml(n.lat_display)}</td>
          <td>${escapeHtml(n.lon_display)}</td>
          <td>${escapeHtml(n.last_heard)}</td>
        </tr>
      `).join("");
    }

    function renderMessages(messages) {
      const container = document.getElementById('messages-feed');
      if (!messages.length) {
        container.innerHTML = `
          <div class="feed-item">
            <div class="feed-main">No messages captured yet in this web session.</div>
            <div class="feed-sub">Keep the console running and incoming traffic will appear here.</div>
          </div>
        `;
        return;
      }

      container.innerHTML = messages.map(m => `
        <div class="feed-item">
          <div class="feed-time">${escapeHtml(m.time)}</div>
          <div class="feed-main">${escapeHtml(m.text)}</div>
          <div class="feed-sub">From: ${escapeHtml(m.from_name)} | Channel: ${escapeHtml(m.channel)} | Type: ${escapeHtml(m.kind)}</div>
        </div>
      `).join("");
    }

    function renderEvents(events) {
      const container = document.getElementById('events-feed');
      if (!events.length) {
        container.innerHTML = `
          <div class="feed-item">
            <div class="feed-main">No recent events in memory.</div>
          </div>
        `;
        return;
      }

      container.innerHTML = events.map(e => `
        <div class="feed-item">
          <div class="feed-time">${escapeHtml(e.time)}</div>
          <div class="feed-main">${escapeHtml(e.title)}</div>
          ${e.detail ? `<div class="feed-sub">${escapeHtml(e.detail)}</div>` : ""}
        </div>
      `).join("");
    }

    function renderDestinationOptions(sendableNodes) {
      const select = document.getElementById('destination');
      const currentValue = select.value;

      const options = [
        `<option value="broadcast">Broadcast to channel</option>`,
        ...sendableNodes.map(n =>
          `<option value="${escapeHtml(n.id)}">${escapeHtml(n.name)} (${escapeHtml(n.short)})</option>`
        )
      ];

      select.innerHTML = options.join("");

      const found = Array.from(select.options).some(o => o.value === currentValue);
      if (found) {
        select.value = currentValue;
      } else {
        select.value = "broadcast";
      }
    }

    function updateStats(stats) {
      document.getElementById('stat-total-nodes').textContent = stats.total_nodes;
      document.getElementById('stat-direct-nodes').textContent = stats.direct_nodes;
      document.getElementById('stat-best-snr').textContent = stats.best_snr;
      document.getElementById('stat-mapped-nodes').textContent = stats.mapped_nodes;
      document.getElementById('stat-recent-messages').textContent = stats.recent_messages;
    }

    function updateHeader(state) {
      document.getElementById('subline').textContent =
        `RADIO LINK ${state.connected ? 'ONLINE' : 'OFFLINE'} :: PORT ${state.port} :: REFRESH ${state.refreshed}`;
      document.getElementById('radio-status').textContent =
        state.connected ? 'CONNECTED TO RADIO' : 'RADIO OFFLINE';
    }

    async function refreshState() {
      try {
        const response = await fetch('/api/state', { cache: 'no-store' });
        if (!response.ok) return;
        const state = await response.json();

        updateHeader(state);
        updateStats(state.stats);
        renderNodesTable(state.nodes);
        renderMessages(state.messages);
        renderEvents(state.events);
        renderDestinationOptions(state.sendable_nodes);
        renderMap(state.map_nodes, true);
      } catch (err) {
        console.error('Refresh failed', err);
      }
    }

    renderMap(initialMapNodes, false);
    setInterval(refreshState, 10000);
  </script>
</body>
</html>
"""


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def add_event(title, detail=""):
    recent_events.insert(0, {
        "time": now_str(),
        "title": title,
        "detail": detail,
    })
    del recent_events[MAX_EVENTS:]


def add_message(text, from_name="UNKNOWN", channel="N/A", kind="TEXT"):
    recent_messages.insert(0, {
        "time": now_str(),
        "text": text,
        "from_name": from_name,
        "channel": channel,
        "kind": kind,
    })
    del recent_messages[MAX_MESSAGES:]


def safe_datetime(ts):
    if not ts:
        return "N/A"
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(ts)


def get_iface():
    global iface
    with iface_lock:
        if iface is None:
            add_event("RADIO LINK", f"Opening serial interface on {PORT}")
            iface = SerialInterface(PORT)
            add_event("RADIO LINK", "Serial interface connected")
        return iface


def packet_handler(packet, interface):
    try:
        from_id = packet.get("fromId", "UNKNOWN")
        decoded = packet.get("decoded", {}) or {}
        portnum = decoded.get("portnum", "UNKNOWN")
        text = decoded.get("text")

        from_name = from_id
        try:
            node = interface.nodesByNum.get(packet.get("from"))
            if node:
                user = node.get("user", {})
                from_name = user.get("longName") or user.get("shortName") or from_id
        except Exception:
            pass

        if text:
            add_message(
                text=text,
                from_name=from_name,
                channel=str(packet.get("channel", 0)),
                kind=str(portnum),
            )
            add_event("MESSAGE RECEIVED", f"{from_name}: {text}")
        elif portnum == "TELEMETRY_APP":
            add_event("TELEMETRY", f"Telemetry received from {from_name}")
        elif portnum == "POSITION_APP":
            add_event("POSITION", f"Position update received from {from_name}")
        elif portnum == "NODEINFO_APP":
            add_event("NODE INFO", f"Node update received from {from_name}")
    except Exception as exc:
        add_event("HANDLER WARNING", str(exc))


def ensure_listener():
    try:
        interface = get_iface()
        interface.packetReceived = packet_handler
    except Exception as exc:
        add_event("LISTENER ERROR", str(exc))


def background_health():
    while True:
        try:
            get_iface()
        except Exception as exc:
            add_event("RADIO ERROR", str(exc))
        time.sleep(30)


def build_state():
    connected = False
    rows = []
    sendable = []
    map_nodes = []

    try:
        interface = get_iface()
        connected = True

        for _, node in interface.nodes.items():
            user = node.get("user", {})
            node_id = user.get("id", "N/A")
            long_name = user.get("longName", "N/A")
            short_name = user.get("shortName", "N/A")
            model = user.get("hwModel", "N/A")
            snr = node.get("snr", "N/A")
            hops = node.get("hopsAway", "N/A")
            last_heard = safe_datetime(node.get("lastHeard"))

            position = node.get("position", {}) or {}
            lat = position.get("latitude")
            lon = position.get("longitude")

            row = {
                "name": long_name,
                "short": short_name,
                "id": node_id,
                "model": model,
                "snr": snr,
                "hops": hops,
                "last_heard": last_heard,
                "lat": lat,
                "lon": lon,
                "lat_display": f"{lat:.6f}" if isinstance(lat, (int, float)) else "N/A",
                "lon_display": f"{lon:.6f}" if isinstance(lon, (int, float)) else "N/A",
            }
            rows.append(row)

            if node_id != "N/A":
                sendable.append({
                    "id": node_id,
                    "name": long_name,
                    "short": short_name,
                })

            if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                map_nodes.append({
                    "name": long_name,
                    "short": short_name,
                    "id": node_id,
                    "model": model,
                    "snr": snr if isinstance(snr, (int, float)) else None,
                    "hops": hops if isinstance(hops, int) else None,
                    "last_heard": last_heard,
                    "lat": lat,
                    "lon": lon,
                })

    except Exception as exc:
        add_event("STATE ERROR", str(exc))

    rows.sort(key=lambda x: (x["name"] or "").lower())
    sendable.sort(key=lambda x: (x["name"] or "").lower())
    map_nodes.sort(key=lambda x: (x["name"] or "").lower())

    direct_nodes = sum(1 for r in rows if r["hops"] == 0)
    mapped_nodes = len(map_nodes)

    best_snr_value = None
    for r in rows:
        if isinstance(r["snr"], (int, float)):
            if best_snr_value is None or r["snr"] > best_snr_value:
                best_snr_value = r["snr"]

    best_snr = f"{best_snr_value} dB" if best_snr_value is not None else "N/A"

    stats = {
        "total_nodes": len(rows),
        "direct_nodes": direct_nodes,
        "best_snr": best_snr,
        "mapped_nodes": mapped_nodes,
        "recent_messages": len(recent_messages),
    }

    return {
        "port": PORT,
        "connected": connected,
        "refreshed": now_str(),
        "nodes": rows,
        "sendable_nodes": sendable,
        "messages": recent_messages[:],
        "events": recent_events[:20],
        "stats": stats,
        "map_nodes": map_nodes,
    }


@app.route("/")
def index():
    state = build_state()
    return render_template_string(HTML, **state)


@app.route("/api/state")
def api_state():
    return jsonify(build_state())


@app.route("/send", methods=["POST"])
def send_message():
    destination = (request.form.get("destination") or "").strip()
    message = (request.form.get("message") or "").strip()

    if not message:
        add_event("TRANSMIT ABORTED", "Empty message body")
        return redirect(url_for("index"))

    try:
        interface = get_iface()

        if destination == "broadcast" or not destination:
            interface.sendText(message)
            add_event("TRANSMIT OK", f"Broadcast: {message}")
            add_message(
                text=message,
                from_name="CYBERDECK",
                channel="0",
                kind="OUTBOUND_BROADCAST",
            )
        else:
            interface.sendText(message, destinationId=destination)
            add_event("TRANSMIT OK", f"Direct to {destination}: {message}")
            add_message(
                text=message,
                from_name="CYBERDECK",
                channel="DM",
                kind=f"OUTBOUND_DIRECT:{destination}",
            )

    except Exception as exc:
        add_event("TRANSMIT ERROR", str(exc))

    return redirect(url_for("index"))


if __name__ == "__main__":
    ensure_listener()

    health_thread = threading.Thread(target=background_health, daemon=True)
    health_thread.start()

    app.run(host="0.0.0.0", port=WEB_PORT, debug=False)