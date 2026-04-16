from flask import Flask, render_template_string, request, redirect, url_for, jsonify
from meshtastic.serial_interface import SerialInterface
from datetime import datetime
import threading
import time
import sqlite3
from pathlib import Path

PORT = "/dev/ttyUSB0"
WEB_PORT = 8420
MAX_MESSAGES = 50
MAX_EVENTS = 100
DB_PATH = Path("/home/osirisortiz/projects/meshtastic-console/meshtastic_console.db")
SIGHTING_MIN_SECONDS = 900  # 15 minutes
SNR_CHANGE_THRESHOLD = 3.0

app = Flask(__name__)

iface = None
iface_lock = threading.Lock()
db_lock = threading.Lock()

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
      --panel: rgba(10, 22, 14, 0.86);
      --line: #1e4b2b;
      --line-soft: #15331d;
      --text: #8df5a6;
      --text-strong: #cffff0;
      --text-dim: #6ca47a;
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
      width: min(1550px, calc(100% - 32px));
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
      background: var(--accent);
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
      grid-template-columns: repeat(8, 1fr);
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

    .left { grid-column: span 7; }
    .right { grid-column: span 5; }
    .messages { grid-column: span 12; }
    .half { grid-column: span 6; }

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
      max-height: 320px;
      overflow: auto;
      border: 1px solid var(--line-soft);
      background: rgba(5, 10, 7, 0.55);
      padding: 10px;
    }

    .feed-item {
      padding: 8px 0;
      border-bottom: 1px solid rgba(30, 75, 43, 0.55);
    }

    .feed-item:last-child { border-bottom: none; }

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

    .map-note, .footer-note {
      margin-top: 10px;
      color: var(--text-dim);
      font-size: 12px;
      line-height: 1.5;
    }

    @media (max-width: 1300px) {
      .cards { grid-template-columns: repeat(4, 1fr); }
      .left, .right, .messages, .half { grid-column: span 12; }
    }

    @media (max-width: 700px) {
      .cards { grid-template-columns: 1fr; }
      .topbar { flex-direction: column; align-items: flex-start; }
      .value { font-size: 20px; }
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
        <div class="tiny">Rolling session memory</div>
      </div>
      <div class="card">
        <div class="label">Message Archive</div>
        <div class="value" id="stat-archived-messages">{{ stats.archived_messages }}</div>
        <div class="tiny">Saved to persistent DB</div>
      </div>
      <div class="card">
        <div class="label">Event Archive</div>
        <div class="value" id="stat-archived-events">{{ stats.archived_events }}</div>
        <div class="tiny">Persistent system events</div>
      </div>
      <div class="card">
        <div class="label">Node Sightings</div>
        <div class="value" id="stat-archived-sightings">{{ stats.archived_sightings }}</div>
        <div class="tiny">Meaningful saved sightings</div>
      </div>
    </div>

    <div class="grid" style="margin-top:16px;">
      <div class="panel left">
        <h2>TACTICAL MAP</h2>
        <div id="map"></div>
        <div class="map-note">
          Nodes with valid coordinates are plotted here. Some mesh nodes do not publish position, and some positions may be stale.
        </div>
        <div style="margin-top:10px;">
          <button id="toggle-autocenter" class="btn" type="button" style="padding:8px 12px;">
            AUTO-CENTER: OFF
         </button>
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
        <div class="feed" id="events-feed"></div>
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
            <tbody id="nodes-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel half">
        <h2>RECENT MESSAGE TRAFFIC</h2>
        <div class="feed" id="messages-feed"></div>
      </div>

      <div class="panel half">
        <h2>PERSISTENT MESSAGE HISTORY</h2>
        <div class="feed" id="history-feed"></div>
      </div>

      <div class="panel half">
        <h2>PERSISTENT EVENT ARCHIVE</h2>
        <div class="feed" id="event-history-feed"></div>
      </div>

      <div class="panel half">
        <h2>PERSISTENT NODE SIGHTINGS</h2>
        <div class="feed" id="sightings-feed"></div>
      </div>
    </div>
  </div>

  <script
    src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
    crossorigin=""
  ></script>

  <script>
    const initialState = {{ initial_state | tojson }};
    const defaultCenter = [41.4993, -81.6944];
    const map = L.map('map', { zoomControl: true }).setView(defaultCenter, 10);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19
    }).addTo(map);

    let mapLayerGroup = L.layerGroup().addTo(map);
    let hasFitBounds = false;
    let highlightedNodeId = null;
    let highlightUntil = 0;
    let autoCenterOnMessage = false;

    function markerColor(hops) {
      if (hops === 0) return '#75ff9b';
      if (hops === 1) return '#b4ff6a';
      if (hops === 2) return '#ffd166';
      return '#ff8c69';
    }

    function escapeHtml(value) {
      return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
    }

    function renderMap(nodes, preserveView = true) {
      const currentCenter = map.getCenter();
      const currentZoom = map.getZoom();
      mapLayerGroup.clearLayers();
      const bounds = [];
      const now = Date.now();

      nodes.forEach(node => {
        if (typeof node.lat === 'number' && typeof node.lon === 'number') {
          const baseColor = markerColor(node.hops);
          const isHighlighted =
            highlightedNodeId &&
            node.id === highlightedNodeId &&
            now < highlightUntil;

          const pulsePhase = isHighlighted ? Math.sin(Date.now() / 180) : 0;
          const pulseRadius = isHighlighted ? (11 + ((pulsePhase + 1) * 2.5)) : 7;
          const pulseOpacity = isHighlighted ? (0.70 + ((pulsePhase + 1) * 0.10)) : 0.75;

          const marker = L.circleMarker([node.lat, node.lon], {
            radius: pulseRadius,
            color: isHighlighted ? '#ffffff' : baseColor,
            fillColor: isHighlighted ? '#ff4d4d' : baseColor,
            fillOpacity: pulseOpacity,
            weight: isHighlighted ? 3 : 1
          });

          const snr = node.snr === null || node.snr === undefined ? 'N/A' : node.snr;
          const hops = node.hops === null || node.hops === undefined ? 'N/A' : node.hops;

          marker.bindPopup(`
            <div style="font-family: monospace; min-width: 180px;">
              <div style="font-weight: bold; margin-bottom: 6px;">${escapeHtml(node.name || 'Unknown Node')}</div>
              <div>ID: ${escapeHtml(node.id || 'N/A')}</div>
              <div>Model: ${escapeHtml(node.model || 'N/A')}</div>
              <div>SNR: ${escapeHtml(snr)}</div>
              <div>Hops: ${escapeHtml(hops)}</div>
              <div>Last Heard: ${escapeHtml(node.last_heard || 'N/A')}</div>
              <div>Lat: ${escapeHtml(node.lat)}</div>
              <div>Lon: ${escapeHtml(node.lon)}</div>
              ${isHighlighted ? `<div style="margin-top:6px;color:#ff9b9b;font-weight:bold;">RECENT TRANSMITTER</div>` : ``}
            </div>
          `);

          marker.addTo(mapLayerGroup);

          if (isHighlighted) {
            marker.openPopup();
          }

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

    function renderFeed(containerId, items, emptyMain, emptySub, formatFn) {
      const container = document.getElementById(containerId);
      if (!items.length) {
        container.innerHTML = `
          <div class="feed-item">
            <div class="feed-main">${escapeHtml(emptyMain)}</div>
            ${emptySub ? `<div class="feed-sub">${escapeHtml(emptySub)}</div>` : ""}
          </div>
        `;
        return;
      }
      container.innerHTML = items.map(formatFn).join("");
    }

    function renderMessages(messages) {
      renderFeed(
        'messages-feed',
        messages,
        'No messages captured yet in this web session.',
        'Keep the console running and incoming traffic will appear here.',
        m => `
          <div class="feed-item">
            <div class="feed-time">${escapeHtml(m.time)}</div>
            <div class="feed-main">${escapeHtml(m.text)}</div>
            <div class="feed-sub">From: ${escapeHtml(m.from_name)} | Channel: ${escapeHtml(m.channel)} | Type: ${escapeHtml(m.kind)}</div>
          </div>
        `
      );
    }

    function renderHistory(history) {
      renderFeed(
        'history-feed',
        history,
        'No persistent history yet.',
        'Traffic saved to the local database will appear here.',
        m => `
          <div class="feed-item">
            <div class="feed-time">${escapeHtml(m.created_at)}</div>
            <div class="feed-main">${escapeHtml(m.text)}</div>
            <div class="feed-sub">From: ${escapeHtml(m.from_name)} | Channel: ${escapeHtml(m.channel)} | Type: ${escapeHtml(m.kind)}</div>
          </div>
        `
      );
    }

    function renderEvents(events) {
      renderFeed(
        'events-feed',
        events,
        'No recent events in memory.',
        '',
        e => `
          <div class="feed-item">
            <div class="feed-time">${escapeHtml(e.time)}</div>
            <div class="feed-main">${escapeHtml(e.title)}</div>
            ${e.detail ? `<div class="feed-sub">${escapeHtml(e.detail)}</div>` : ""}
          </div>
        `
      );
    }

    function renderEventHistory(events) {
      renderFeed(
        'event-history-feed',
        events,
        'No persistent event history yet.',
        '',
        e => `
          <div class="feed-item">
            <div class="feed-time">${escapeHtml(e.created_at)}</div>
            <div class="feed-main">${escapeHtml(e.title)}</div>
            ${e.detail ? `<div class="feed-sub">${escapeHtml(e.detail)}</div>` : ""}
          </div>
        `
      );
    }

    function renderSightings(sightings) {
      renderFeed(
        'sightings-feed',
        sightings,
        'No node sightings archived yet.',
        'Sightings are recorded when the console observes meaningful node changes.',
        s => `
          <div class="feed-item">
            <div class="feed-time">${escapeHtml(s.seen_at)}</div>
            <div class="feed-main">${escapeHtml(s.long_name)} (${escapeHtml(s.short_name)})</div>
            <div class="feed-sub">
              ID: ${escapeHtml(s.node_id)} |
              Model: ${escapeHtml(s.model)} |
              SNR: ${escapeHtml(s.snr)} |
              Hops: ${escapeHtml(s.hops)} |
              Lat: ${escapeHtml(s.latitude)} |
              Lon: ${escapeHtml(s.longitude)} |
              Last Heard: ${escapeHtml(s.last_heard)}
            </div>
          </div>
        `
      );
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
      select.value = found ? currentValue : "broadcast";
    }

    function updateStats(stats) {
      document.getElementById('stat-total-nodes').textContent = stats.total_nodes;
      document.getElementById('stat-direct-nodes').textContent = stats.direct_nodes;
      document.getElementById('stat-best-snr').textContent = stats.best_snr;
      document.getElementById('stat-mapped-nodes').textContent = stats.mapped_nodes;
      document.getElementById('stat-recent-messages').textContent = stats.recent_messages;
      document.getElementById('stat-archived-messages').textContent = stats.archived_messages;
      document.getElementById('stat-archived-events').textContent = stats.archived_events;
      document.getElementById('stat-archived-sightings').textContent = stats.archived_sightings;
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
        renderHistory(state.history_messages);
        renderEvents(state.events);
        renderEventHistory(state.history_events);
        renderSightings(state.history_sightings);
        renderDestinationOptions(state.sendable_nodes);
        renderMap(state.map_nodes, true);
      } catch (err) {
        console.error('Refresh failed', err);
      }
    }

    async function refreshLive() {
      try {
        const response = await fetch('/api/live', { cache: 'no-store' });
        if (!response.ok) return;
        const live = await response.json();

        renderMessages(live.messages);
        renderHistory(live.history_messages);
        renderEvents(live.events);
        renderEventHistory(live.history_events);

  if (live.latest_inbound_from_id) {
    highlightedNodeId = live.latest_inbound_from_id;
    highlightUntil = Date.now() + 15000;

    if (autoCenterOnMessage) {
      const stateResponse = await fetch('/api/state', { cache: 'no-store' });
      if (stateResponse.ok) {
        const state = await stateResponse.json();
        const targetNode = (state.map_nodes || []).find(n => n.id === highlightedNodeId);
        if (targetNode && typeof targetNode.lat === 'number' && typeof targetNode.lon === 'number') {
          map.setView([targetNode.lat, targetNode.lon], Math.max(map.getZoom(), 11), { animate: true });
        }
        updateHeader(state);
        updateStats(state.stats);
        renderNodesTable(state.nodes);
        renderHistory(state.history_messages);
        renderSightings(state.history_sightings);
        renderDestinationOptions(state.sendable_nodes);
        renderMap(state.map_nodes, true);
      }
    } else {
      refreshState();
    }
  }
      } catch (err) {
        console.error('Live refresh failed', err);
      }
    }

    function renderInitial(state) {
      updateHeader(state);
      updateStats(state.stats);
      renderNodesTable(state.nodes);
      renderMessages(state.messages);
      renderHistory(state.history_messages);
      renderEvents(state.events);
      renderEventHistory(state.history_events);
      renderSightings(state.history_sightings);
      renderDestinationOptions(state.sendable_nodes);
      renderMap(state.map_nodes, false);
    }
  const btn = document.getElementById('toggle-autocenter');
  if (btn) {
    btn.addEventListener('click', () => {
      autoCenterOnMessage = !autoCenterOnMessage;
      btn.textContent = `AUTO-CENTER: ${autoCenterOnMessage ? 'ON' : 'OFF'}`;
    });
}

    renderInitial(initialState);
    setInterval(refreshLive, 3000);
    setInterval(refreshState, 10000);
    setInterval(() => {
      if (highlightedNodeId && Date.now() < highlightUntil) {
        refreshState();
      }
    }, 700);
  </script>
</body>
</html>
"""


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db_lock:
        conn = get_db()
        try:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                from_name TEXT NOT NULL,
                channel TEXT NOT NULL,
                kind TEXT NOT NULL,
                text TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                title TEXT NOT NULL,
                detail TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS node_sightings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seen_at TEXT NOT NULL,
                node_id TEXT NOT NULL,
                long_name TEXT NOT NULL,
                short_name TEXT NOT NULL,
                model TEXT NOT NULL,
                snr TEXT NOT NULL,
                hops TEXT NOT NULL,
                latitude TEXT NOT NULL,
                longitude TEXT NOT NULL,
                last_heard TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS node_latest (
                node_id TEXT PRIMARY KEY,
                updated_at TEXT NOT NULL,
                long_name TEXT NOT NULL,
                short_name TEXT NOT NULL,
                model TEXT NOT NULL,
                snr TEXT NOT NULL,
                hops TEXT NOT NULL,
                latitude TEXT NOT NULL,
                longitude TEXT NOT NULL,
                last_heard TEXT NOT NULL
            );
            """)
            conn.commit()
        finally:
            conn.close()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def db_insert_message(from_name, channel, kind, text):
    with db_lock:
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO messages (created_at, from_name, channel, kind, text) VALUES (?, ?, ?, ?, ?)",
                (now_str(), from_name, channel, kind, text),
            )
            conn.commit()
        finally:
            conn.close()


def db_insert_event(title, detail=""):
    with db_lock:
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO events (created_at, title, detail) VALUES (?, ?, ?)",
                (now_str(), title, detail),
            )
            conn.commit()
        finally:
            conn.close()


def parse_dt(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def parse_float(value):
    try:
        if value in (None, "", "N/A"):
            return None
        return float(value)
    except Exception:
        return None


def should_record_sighting(previous, current):
    if previous is None:
        return True

    prev_time = parse_dt(previous.get("updated_at"))
    now_time = datetime.now()
    if prev_time is None:
        return True

    age_seconds = (now_time - prev_time).total_seconds()

    if str(previous.get("hops")) != str(current.get("hops")):
        return True

    if str(previous.get("latitude")) != str(current.get("latitude")):
        return True

    if str(previous.get("longitude")) != str(current.get("longitude")):
        return True

    if str(previous.get("last_heard")) != str(current.get("last_heard")):
        return True

    prev_snr = parse_float(previous.get("snr"))
    curr_snr = parse_float(current.get("snr"))
    if prev_snr is not None and curr_snr is not None:
        if abs(curr_snr - prev_snr) >= SNR_CHANGE_THRESHOLD:
            return True
    elif prev_snr != curr_snr:
        return True

    if age_seconds >= SIGHTING_MIN_SECONDS:
        return True

    return False


def db_upsert_latest_node(node_row):
    with db_lock:
        conn = get_db()
        try:
            conn.execute(
                """
                INSERT INTO node_latest
                (node_id, updated_at, long_name, short_name, model, snr, hops, latitude, longitude, last_heard)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(node_id) DO UPDATE SET
                    updated_at=excluded.updated_at,
                    long_name=excluded.long_name,
                    short_name=excluded.short_name,
                    model=excluded.model,
                    snr=excluded.snr,
                    hops=excluded.hops,
                    latitude=excluded.latitude,
                    longitude=excluded.longitude,
                    last_heard=excluded.last_heard
                """,
                (
                    str(node_row["id"]),
                    now_str(),
                    str(node_row["name"]),
                    str(node_row["short"]),
                    str(node_row["model"]),
                    str(node_row["snr"]),
                    str(node_row["hops"]),
                    str(node_row["lat_display"]),
                    str(node_row["lon_display"]),
                    str(node_row["last_heard"]),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def db_get_latest_node(node_id):
    with db_lock:
        conn = get_db()
        try:
            row = conn.execute(
                """
                SELECT node_id, updated_at, long_name, short_name, model, snr, hops, latitude, longitude, last_heard
                FROM node_latest
                WHERE node_id = ?
                """,
                (node_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def db_insert_node_sighting(node_row):
    with db_lock:
        conn = get_db()
        try:
            conn.execute(
                """
                INSERT INTO node_sightings
                (seen_at, node_id, long_name, short_name, model, snr, hops, latitude, longitude, last_heard)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_str(),
                    str(node_row["id"]),
                    str(node_row["name"]),
                    str(node_row["short"]),
                    str(node_row["model"]),
                    str(node_row["snr"]),
                    str(node_row["hops"]),
                    str(node_row["lat_display"]),
                    str(node_row["lon_display"]),
                    str(node_row["last_heard"]),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def record_node_sighting_if_needed(node_row):
    node_id = str(node_row["id"])
    if node_id in ("", "N/A"):
        return

    previous = db_get_latest_node(node_id)
    current = {
        "hops": str(node_row["hops"]),
        "latitude": str(node_row["lat_display"]),
        "longitude": str(node_row["lon_display"]),
        "last_heard": str(node_row["last_heard"]),
        "snr": str(node_row["snr"]),
    }

    if should_record_sighting(previous, current):
        db_insert_node_sighting(node_row)

    db_upsert_latest_node(node_row)


def db_recent_messages(limit=50):
    with db_lock:
        conn = get_db()
        try:
            rows = conn.execute(
                """
                SELECT created_at, from_name, channel, kind, text
                FROM messages
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()


def db_recent_events(limit=50):
    with db_lock:
        conn = get_db()
        try:
            rows = conn.execute(
                """
                SELECT created_at, title, detail
                FROM events
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()


def db_recent_sightings(limit=50):
    with db_lock:
        conn = get_db()
        try:
            rows = conn.execute(
                """
                SELECT seen_at, node_id, long_name, short_name, model, snr, hops, latitude, longitude, last_heard
                FROM node_sightings
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()


def db_count(table_name):
    allowed = {"messages", "events", "node_sightings"}
    if table_name not in allowed:
        return 0
    with db_lock:
        conn = get_db()
        try:
            row = conn.execute(f"SELECT COUNT(*) AS count FROM {table_name}").fetchone()
            return row["count"] if row else 0
        finally:
            conn.close()


def add_event(title, detail=""):
    entry = {
        "time": now_str(),
        "title": title,
        "detail": detail,
    }
    recent_events.insert(0, entry)
    del recent_events[MAX_EVENTS:]
    db_insert_event(title, detail)


def add_message(text, from_name="UNKNOWN", channel="N/A", kind="TEXT", persist=True, from_id="UNKNOWN"):
    entry = {
        "time": now_str(),
        "text": text,
        "from_name": from_name,
        "from_id": from_id,
        "channel": channel,
        "kind": kind,
    }
    recent_messages.insert(0, entry)
    del recent_messages[MAX_MESSAGES:]
    if persist:
        db_insert_message(from_name, channel, kind, text)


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

        if portnum == "TEXT_MESSAGE_APP":
            if not text:
                try:
                    payload = decoded.get("payload", b"")
                    if isinstance(payload, bytes):
                        text = payload.decode("utf-8", errors="ignore")
                    else:
                        text = str(payload)
                except Exception:
                    text = "<decode error>"

            add_message(
                text=text or "<empty>",
                from_name=from_name,
                from_id=from_id,
                channel=str(packet.get("channel", 0)),
                kind="INBOUND_TEXT",
                persist=True,
            )
            add_event("MESSAGE RECEIVED", f"{from_name}: {text or '<empty>'}")

        elif text:
            add_message(
                text=text,
                from_name=from_name,
                from_id=from_id,
                channel=str(packet.get("channel", 0)),
                kind=str(portnum),
                persist=True,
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

        for row in rows[:25]:
            record_node_sighting_if_needed(row)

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

    history_messages = db_recent_messages(limit=50)
    history_events = db_recent_events(limit=50)
    history_sightings = db_recent_sightings(limit=50)

    stats = {
        "total_nodes": len(rows),
        "direct_nodes": direct_nodes,
        "best_snr": best_snr,
        "mapped_nodes": mapped_nodes,
        "recent_messages": len(recent_messages),
        "archived_messages": db_count("messages"),
        "archived_events": db_count("events"),
        "archived_sightings": db_count("node_sightings"),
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
        "history_messages": history_messages,
        "history_events": history_events,
        "history_sightings": history_sightings,
    }


@app.route("/")
def index():
    state = build_state()
    return render_template_string(HTML, initial_state=state, **state)


@app.route("/api/state")
def api_state():
    return jsonify(build_state())


@app.route("/api/live")
def api_live():
    state = build_state()
    latest_message = state["messages"][0] if state["messages"] else None
    latest_inbound_from_id = None

    if latest_message and str(latest_message.get("kind", "")).startswith("INBOUND"):
        latest_inbound_from_id = latest_message.get("from_id")

    return jsonify({
        "messages": state["messages"],
        "history_messages": state["history_messages"],
        "events": state["events"],
        "history_events": state["history_events"],
        "refreshed": state["refreshed"],
        "latest_inbound_from_id": latest_inbound_from_id,
    })


@app.route("/test_inbound")
def test_inbound():
    state = build_state()
    map_nodes = state.get("map_nodes", [])
    if map_nodes:
        node = map_nodes[0]
        from_name = node.get("name") or "TEST_NODE"
        from_id = node.get("id") or "!TESTNODE"
    else:
        from_name = "TEST_NODE"
        from_id = "!TESTNODE"

    text = "SIMULATED: Cyberdeck, do you copy?"

    add_message(
        text=text,
        from_name=from_name,
        from_id=from_id,
        channel="0",
        kind="INBOUND_TEXT",
        persist=True,
    )
    add_event("MESSAGE RECEIVED", f"{from_name}: {text}")
    return {"status": "ok", "message": text, "from_id": from_id}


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
                from_id="!CYBERDECK",
                channel="0",
                kind="OUTBOUND_BROADCAST",
                persist=True,
            )
        else:
            interface.sendText(message, destinationId=destination)
            add_event("TRANSMIT OK", f"Direct to {destination}: {message}")
            add_message(
                text=message,
                from_name="CYBERDECK",
                from_id="!CYBERDECK",
                channel="DM",
                kind=f"OUTBOUND_DIRECT:{destination}",
                persist=True,
            )

    except Exception as exc:
        add_event("TRANSMIT ERROR", str(exc))

    return redirect(url_for("index"))


if __name__ == "__main__":
    init_db()
    ensure_listener()

    health_thread = threading.Thread(target=background_health, daemon=True)
    health_thread.start()

    app.run(host="0.0.0.0", port=WEB_PORT, debug=False)