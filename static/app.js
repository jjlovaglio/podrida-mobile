let statusData = null;
let deferredPrompt = null;

async function api(url, method = "GET", body = null) {
  const options = { method, headers: {} };

  if (body) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  const res = await fetch(url, options);
  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.error || "Error");
  }

  return data;
}

async function loadStatus() {
  statusData = await api("/api/status");
  render();
}
async function instalarApp() {
  if (!deferredPrompt) {
    alert("La instalación no está disponible todavía en este navegador.");
    return;
  }

  deferredPrompt.prompt();
  const result = await deferredPrompt.userChoice;

  if (result.outcome === "accepted") {
    console.log("PWA instalada");
  }

  deferredPrompt = null;
  renderTop();
}
function render() {
  renderTop();
  renderMain();
  renderResumen();
  renderHistorial();
}

function renderTop() {
  const el = document.getElementById("top-actions");
  const jornada = statusData.jornada;

  if (!jornada) {
    el.innerHTML = `
      <h2>📅 Jornada</h2>
      <div class="row">
        <button onclick="crearJornada()">Crear jornada de hoy</button>
        ${deferredPrompt ? `<button class="install" onclick="instalarApp()">Instalar app</button>` : ""}
      </div>
    `;
    return;
  }

  el.innerHTML = `
    <h2>📅 Jornada activa</h2>
    <p><strong>ID:</strong> ${jornada.id} | <strong>Fecha:</strong> ${jornada.fecha}</p>
    <div class="row">
      <button onclick="exportarCSV()">Exportar resumen CSV</button>
      ${deferredPrompt ? `<button class="install" onclick="instalarApp()">Instalar app</button>` : ""}
      <button onclick="cerrarJornada()" class="danger">Cerrar jornada</button>
    </div>
  `;
}

function renderMain() {
  const el = document.getElementById("main-panel");
  const jornada = statusData.jornada;
  const estado = statusData.estado;
  const derived = statusData.derived || {};

  if (!jornada) {
    el.innerHTML = `<h2>🎯 Inicio</h2><p>Crea una jornada para empezar.</p>`;
    return;
  }

  if (!estado || estado.modo === "SETUP") {
    el.innerHTML = setupHtml(estado);
    renderJugadoresInputs();
    return;
  }

  const partida = estado.partida;
  const ronda = derived.partida;
  const jugadorActual = derived.prompt?.jugador || null;

  if (estado.modo === "PARTIDA_EN_CURSO" && partida.modo === "PEDIDOS") {
    const prompt = derived.prompt;
    const maxValor = ronda.cartas;

    el.innerHTML = `
      ${cabeceraEstadoHtml(partida, ronda, jugadorActual)}
      <h3>📝 Pedidos</h3>
      <p><strong>${prompt.jugador}</strong> → ¿Cuántas pedís?</p>
      ${prompt.restriccion ? `<p class="warning">${prompt.restriccion}</p>` : ""}
      ${renderNumberPad(maxValor, "enviarPedidoValor")}
      ${tablaPartidaCompletaHtml(partida, false)}
    `;
    return;
  }

  if (estado.modo === "PARTIDA_EN_CURSO" && partida.modo === "CUMPLE") {
    const prompt = derived.prompt;
    el.innerHTML = `
      ${cabeceraEstadoHtml(partida, ronda, jugadorActual)}
      <h3>✅ Cumplidos</h3>
      <p><strong>${prompt.jugador}</strong> tenía que hacer <strong>${prompt.pedido}</strong></p>
      <div class="row">
        <button onclick="cumple('s')">Cumple</button>
        <button onclick="marcarNoCumple()">No cumple</button>
        <button class="danger" onclick="mostrarRenuncia()">Renuncia</button>
      </div>
      <div id="subpanel"></div>
      ${tablaPartidaCompletaHtml(partida, false)}
    `;
    return;
  }

  if (estado.modo === "PARTIDA_EN_CURSO" && partida.modo === "MASOMENOS") {
    const prompt = derived.prompt;
    const maxValor = ronda.cartas;

    el.innerHTML = `
      ${cabeceraEstadoHtml(partida, ronda, jugadorActual)}
      <h3>❌ No cumple</h3>
      <p><strong>${prompt.jugador}</strong> tenía que hacer <strong>${prompt.pedido}</strong></p>
      <p>¿Cuántas hizo?</p>
      ${renderNumberPad(maxValor, "enviarMasOMenosValor")}
      ${tablaPartidaCompletaHtml(partida, false)}
    `;
    return;
  }

  if (estado.modo === "PARTIDA_EN_CURSO" && partida.modo === "RONDA_REVISION") {
    el.innerHTML = `
      ${cabeceraEstadoHtml(partida, ronda, jugadorActual)}
      <h3>📊 Revisión de ronda</h3>
      ${tablaPartidaCompletaHtml(partida, false)}
      <div class="row">
        <button onclick="confirmarRonda(true)">Puntajes OK</button>
        <button class="danger" onclick="confirmarRonda(false)">Rehacer ronda completa</button>
      </div>
    `;
    return;
  }

  if (estado.modo === "PARTIDA_EN_CURSO" && partida.modo === "USD_FINAL") {
    el.innerHTML = `
      ${cabeceraEstadoHtml(partida, ronda, jugadorActual)}
      <h2>🏁 Fin de la partida</h2>
      ${tablaPartidaCompletaHtml(partida, false)}
      <p>Ingresa la cotización del USD.</p>
      <form onsubmit="finalizarPartida(event)">
        <input id="usdInput" type="number" inputmode="decimal" min="0.01" step="0.01" required autofocus />
        <button type="submit">Cerrar partida</button>
      </form>
      ${tablaFinalHtml(partida)}
    `;
    return;
  }

  if (estado.modo === "POST_PARTIDA") {
    const p = estado.partida;
    el.innerHTML = `
      <h2>🏆 Partida ${p.numero_partida} finalizada</h2>
      <p><strong>Ganó:</strong> ${p.jugadores[p.ganador_idx]}</p>
      ${tablaPartidaCompletaHtml(p, true)}
      ${tablaResultadoEconomicoHtml(p)}
      <h3>¿Se mantienen los jugadores?</h3>
      <div class="row">
        <button onclick="siguientePartida(true)">Sí, mismos jugadores</button>
        <button onclick="siguientePartida(false)">No, cambian</button>
      </div>
    `;
    return;
  }

  el.innerHTML = `<p>Estado no reconocido.</p>`;
}

function renderResumen() {
  const el = document.getElementById("resumen-panel");
  const resumen = statusData.resumen_dia || [];
  const jornada = statusData.jornada;

  if (!jornada) {
    el.innerHTML = `<h2>📊 Resumen del día</h2><p>Sin jornada activa.</p>`;
    return;
  }

  if (resumen.length === 0) {
    el.innerHTML = `<h2>📊 Resumen del día</h2><p>Todavía no hay partidas cerradas hoy.</p>`;
    return;
  }

  let html = `<h2>📊 Resumen del día</h2>`;
  html += `
    <table>
      <thead>
        <tr>
          <th>Jugador</th>
          <th>Victorias</th>
          <th>Puntos</th>
          <th>Pesos</th>
          <th>USD</th>
        </tr>
      </thead>
      <tbody>
  `;

  for (const row of resumen) {
    html += `
      <tr>
        <td>${row.jugador}</td>
        <td>${row.victorias}</td>
        <td>${row.puntos}</td>
        <td class="${moneyClass(row.pesos)}">${Number(row.pesos).toFixed(2)}</td>
        <td class="${moneyClass(row.dolares)}">${Number(row.dolares).toFixed(2)}</td>
      </tr>
    `;
  }

  html += `</tbody></table>`;
  el.innerHTML = html;
}

function renderHistorial() {
  const el = document.getElementById("historial-panel");
  const historial = statusData.historial || [];

  let html = `<h2>🗂️ Historial</h2>`;
  if (historial.length === 0) {
    html += `<p>No hay jornadas guardadas.</p>`;
    el.innerHTML = html;
    return;
  }

  html += `<ul class="history-list">`;
  for (const h of historial) {
    html += `
      <li>
        <strong>Jornada ${h.id}</strong> - ${h.fecha} - ${h.cantidad_partidas} partidas
        <button onclick="verDetalleJornada(${h.id})">Ver detalle</button>
      </li>
    `;
  }
  html += `</ul><div id="detalle-jornada"></div>`;
  el.innerHTML = html;
}

function setupHtml(estado) {
  const siguienteNumero = ((estado && estado.numero_partida) || 0) + 1;
  return `
    <h2>🎮 Nueva partida</h2>
    <p><strong>Partida #${siguienteNumero}</strong></p>

    <form onsubmit="crearPartida(event)">
      <label>Cantidad de jugadores</label>
      <select id="x_jugadores" onchange="renderJugadoresInputs()">
        <option value="4">4</option>
        <option value="5">5</option>
      </select>

      <div id="jugadores-inputs"></div>

      <button type="submit">Comenzar partida</button>
    </form>
  `;
}

function renderJugadoresInputs() {
  const select = document.getElementById("x_jugadores");
  const wrap = document.getElementById("jugadores-inputs");
  if (!select || !wrap) return;

  const x = parseInt(select.value);
  let html = "";

  for (let i = 0; i < x; i++) {
    html += `
      <div class="field">
        <label id="label-j${i}">${i === 0 ? "¿Quién reparte?" : "Jugador"}</label>
        <input type="text" id="jugador_${i}" required oninput="actualizarLabelsJugadores()" />
      </div>
    `;
  }

  wrap.innerHTML = html;
  actualizarLabelsJugadores();
}

function actualizarLabelsJugadores() {
  const select = document.getElementById("x_jugadores");
  if (!select) return;
  const x = parseInt(select.value);

  for (let i = 0; i < x; i++) {
    const label = document.getElementById(`label-j${i}`);
    if (!label) continue;

    if (i === 0) {
      label.textContent = "¿Quién reparte?";
    } else {
      const prev = document.getElementById(`jugador_${i - 1}`);
      const prevName = prev?.value || `jugador ${i}`;
      label.textContent = `¿Quién está a la derecha de ${prevName}?`;
    }
  }
}

function cabeceraEstadoHtml(partida, ronda, jugadorActual) {
  return `
    <div class="status-bar">
      <div class="status-chip active-chip">Ronda ${ronda.ronda_numero}/${partida.x_rondas}</div>
      <div class="status-chip dealer-chip">🎴 Reparte: ${ronda.repartidor}</div>
      <div class="status-chip player-chip">👉 Turno: ${jugadorActual || "-"}</div>
      <div class="status-chip cards-chip">🃏 Cartas: ${ronda.cartas}</div>
    </div>
  `;
}

function tablaPartidaCompletaHtml(partida, finalizada = false) {
  let html = `<div class="table-wrap"><table class="tabla-partida">`;

  html += `<thead>`;
  html += `<tr>`;
  html += `<th rowspan="2">Ronda</th>`;
  html += `<th rowspan="2">Cartas</th>`;
  for (let i = 0; i < partida.x_jugadores; i++) {
    html += `<th colspan="2" class="player-group">${partida.jugadores[i]}</th>`;
  }
  html += `</tr>`;

  html += `<tr>`;
  for (let i = 0; i < partida.x_jugadores; i++) {
    html += `<th class="sub-header">P/B</th>`;
    html += `<th class="sub-header">Puntaje</th>`;
  }
  html += `</tr>`;
  html += `</thead>`;

  html += `<tbody>`;

  for (let r = 0; r < partida.x_rondas; r++) {
    const esActual = !finalizada && r === partida.n;
    html += `<tr class="${esActual ? "current-row" : ""}">`;
    html += `<td>${r + 1}</td>`;
    html += `<td>${partida.rondas[r]}</td>`;

    for (let j = 0; j < partida.x_jugadores; j++) {
      html += `<td>${formatPBCell(partida, r, j, finalizada)}</td>`;
      html += `<td>${formatPuntajeCell(partida, r, j, finalizada)}</td>`;
    }

    html += `</tr>`;
  }

  html += `</tbody></table></div>`;
  return html;
}

function formatPBCell(partida, r, j, finalizada = false) {
  const visible = finalizada || r <= partida.n;
  if (!visible) return "";

  const pedido = partida.pedidos[r][j];
  const bazas = partida.bazas[r][j];

  if (pedido === 0 && bazas === 0 && r === partida.n && !finalizada) return "";
  return `${pedido}/${bazas}`;
}

function formatPuntajeCell(partida, r, j, finalizada = false) {
  const visible = finalizada || r <= partida.n;
  if (!visible) return "";
  return partida.puntajes[r][j];
}

function tablaFinalHtml(partida) {
  const idx = partida.x_rondas - 1;
  let html = `
    <table>
      <thead>
        <tr>
          <th>Jugador</th>
          <th>Puntaje final</th>
        </tr>
      </thead>
      <tbody>
  `;

  for (let i = 0; i < partida.x_jugadores; i++) {
    html += `
      <tr>
        <td>${partida.jugadores[i]}</td>
        <td>${partida.puntajes[idx][i]}</td>
      </tr>
    `;
  }

  html += `</tbody></table>`;
  return html;
}

function tablaResultadoEconomicoHtml(partida) {
  const idx = partida.puntajes.length - 1;
  let html = `
    <h3>💰 Resultado económico</h3>
    <table>
      <thead>
        <tr>
          <th>Jugador</th>
          <th>Puntaje final</th>
          <th>Pesos</th>
          <th>USD</th>
        </tr>
      </thead>
      <tbody>
  `;

  for (let i = 0; i < partida.x_jugadores; i++) {
    html += `
      <tr>
        <td>${partida.jugadores[i]}</td>
        <td>${partida.puntajes[idx][i]}</td>
        <td class="${moneyClass(partida.pesos_resultado[i])}">${Number(partida.pesos_resultado[i]).toFixed(2)}</td>
        <td class="${moneyClass(partida.dolares_resultado[i])}">${Number(partida.dolares_resultado[i]).toFixed(2)}</td>
      </tr>
    `;
  }

  html += `</tbody></table>`;
  return html;
}

function renderNumberPad(maxValue, actionName) {
  const rows = [
    [1, 2, 3],
    [4, 5, 6],
    [7, 8, 9],
    [0, 10]
  ];

  let html = `<div class="number-pad">`;

  for (const row of rows) {
    const visible = row.filter(n => n <= maxValue);
    if (visible.length === 0) continue;

    html += `<div class="number-pad-row">`;
    for (const n of visible) {
      html += `
        <button type="button" class="pad-btn" onclick="${actionName}(${n})">
          ${n}
        </button>
      `;
    }
    html += `</div>`;
  }

  html += `</div>`;
  return html;
}

function moneyClass(value) {
  const n = Number(value);
  if (n > 0) return "money-positive";
  if (n < 0) return "money-negative";
  return "";
}

async function crearJornada() {
  try {
    await api("/api/jornada/nueva", "POST");
    await loadStatus();
  } catch (e) {
    alert(e.message);
  }
}

async function cerrarJornada() {
  if (!confirm("¿Cerrar jornada?")) return;
  try {
    await api("/api/jornada/cerrar", "POST");
    await loadStatus();
  } catch (e) {
    alert(e.message);
  }
}

function exportarCSV() {
  window.location.href = "/api/export/resumen.csv";
}

async function crearPartida(ev) {
  ev.preventDefault();
  try {
    const x = parseInt(document.getElementById("x_jugadores").value);
    const jugadores = [];
    for (let i = 0; i < x; i++) {
      jugadores.push(document.getElementById(`jugador_${i}`).value.trim());
    }
    await api("/api/partida/nueva", "POST", { x_jugadores: x, jugadores });
    await loadStatus();
  } catch (e) {
    alert(e.message);
  }
}

async function enviarPedidoValor(pedido) {
  try {
    const res = await api("/api/partida/pedido", "POST", { pedido });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

async function marcarNoCumple() {
  try {
    const res = await api("/api/partida/cumple", "POST", { accion: "n" });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

function mostrarRenuncia() {
  const jugadores = statusData.estado.partida.jugadores;
  const sub = document.getElementById("subpanel");
  let options = "";
  jugadores.forEach((j, i) => {
    options += `<option value="${i}">${j}</option>`;
  });

  sub.innerHTML = `
    <form onsubmit="enviarRenuncia(event)">
      <label>¿Quién renunció?</label>
      <select id="renu_idx">${options}</select>
      <button type="submit" class="danger">Confirmar renuncia</button>
    </form>
  `;
}

async function cumple(accion) {
  try {
    const res = await api("/api/partida/cumple", "POST", { accion });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

async function enviarMasOMenosValor(hizo) {
  try {
    const res = await api("/api/partida/cumple", "POST", { hizo });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

async function enviarRenuncia(ev) {
  ev.preventDefault();
  try {
    const renu_idx = parseInt(document.getElementById("renu_idx").value);
    const res = await api("/api/partida/cumple", "POST", { accion: "ren", renu_idx });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

async function confirmarRonda(ok) {
  try {
    const res = await api("/api/partida/ronda_ok", "POST", { ok });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

async function finalizarPartida(ev) {
  ev.preventDefault();
  try {
    const usd = parseFloat(document.getElementById("usdInput").value);
    const res = await api("/api/partida/finalizar", "POST", { usd });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

async function siguientePartida(mantienen) {
  try {
    const res = await api("/api/partida/siguiente", "POST", { mantienen });
    await loadStatus();
    if (res.warning) alert(res.warning);
  } catch (e) {
    alert(e.message);
  }
}

async function verDetalleJornada(jornadaId) {
  try {
    const data = await api(`/api/historial/${jornadaId}`);
    const wrap = document.getElementById("detalle-jornada");
    let html = `<h3>Detalle jornada ${jornadaId}</h3>`;

    if (!data.partidas.length) {
      html += `<p>Sin partidas.</p>`;
      wrap.innerHTML = html;
      return;
    }

    for (const p of data.partidas) {
      html += `
        <div class="card inner">
          <h4>Partida ${p.numero_partida}</h4>
          <p><strong>Jugadores:</strong> ${p.jugadores.join(" | ")}</p>
          <p><strong>Ganador:</strong> ${p.jugadores[p.ganador_idx]}</p>
          ${tablaResultadoEconomicoHtml(p)}
        </div>
      `;
    }

    wrap.innerHTML = html;
  } catch (e) {
    alert(e.message);
  }
}

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredPrompt = e;
  renderTop();
});

window.addEventListener("appinstalled", () => {
  deferredPrompt = null;
  renderTop();
});

document.addEventListener("DOMContentLoaded", async () => {
  if ("serviceWorker" in navigator) {
    try {
      await navigator.serviceWorker.register("/static/sw.js");
      console.log("Service Worker registrado");
    } catch (err) {
      console.error("Error registrando Service Worker", err);
    }
  }

  await loadStatus();
});