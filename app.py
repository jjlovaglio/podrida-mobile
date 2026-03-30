import json
import sqlite3
import csv
import io
from datetime import datetime
from flask import Flask, render_template, request, jsonify, Response

app = Flask(__name__)
DB_FILE = "podrida_mobile.db"


# =========================================================
# DB
# =========================================================

def db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS jornadas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha TEXT NOT NULL,
        activa INTEGER NOT NULL DEFAULT 1
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS estados (
        jornada_id INTEGER PRIMARY KEY,
        data_json TEXT NOT NULL,
        FOREIGN KEY(jornada_id) REFERENCES jornadas(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS partidas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        jornada_id INTEGER NOT NULL,
        numero_partida INTEGER NOT NULL,
        x_jugadores INTEGER NOT NULL,
        jugadores_json TEXT NOT NULL,
        rondas_json TEXT NOT NULL,
        pedidos_json TEXT NOT NULL,
        bazas_json TEXT NOT NULL,
        puntajes_json TEXT NOT NULL,
        ganador_idx INTEGER NOT NULL,
        usd_cotizacion REAL NOT NULL,
        pesos_json TEXT NOT NULL,
        dolares_json TEXT NOT NULL,
        creado_en TEXT NOT NULL,
        FOREIGN KEY(jornada_id) REFERENCES jornadas(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS resumen_jornada (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        jornada_id INTEGER NOT NULL,
        jugador TEXT NOT NULL,
        victorias INTEGER NOT NULL DEFAULT 0,
        puntos INTEGER NOT NULL DEFAULT 0,
        pesos REAL NOT NULL DEFAULT 0,
        dolares REAL NOT NULL DEFAULT 0,
        UNIQUE(jornada_id, jugador),
        FOREIGN KEY(jornada_id) REFERENCES jornadas(id)
    )
    """)

    conn.commit()
    conn.close()


# =========================================================
# JORNADAS
# =========================================================

def get_jornada_activa():
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM jornadas WHERE activa=1 ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def crear_jornada():
    conn = db()
    cur = conn.cursor()
    fecha = datetime.now().strftime("%Y-%m-%d")
    cur.execute("INSERT INTO jornadas (fecha, activa) VALUES (?, 1)", (fecha,))
    jornada_id = cur.lastrowid
    conn.commit()
    conn.close()

    save_estado(jornada_id, {
        "modo": "SETUP",
        "numero_partida": 0,
        "jugadores_base": None,
        "x_jugadores_base": None,
        "ultima_partida_ganador_idx": None,
        "partida": None
    })
    return jornada_id


def cerrar_jornada(jornada_id):
    conn = db()
    cur = conn.cursor()
    cur.execute("UPDATE jornadas SET activa=0 WHERE id=?", (jornada_id,))
    cur.execute("DELETE FROM estados WHERE jornada_id=?", (jornada_id,))
    conn.commit()
    conn.close()


# =========================================================
# ESTADO ACTUAL
# =========================================================

def save_estado(jornada_id, estado):
    conn = db()
    cur = conn.cursor()
    data_json = json.dumps(estado, ensure_ascii=False)

    cur.execute("""
    INSERT INTO estados (jornada_id, data_json)
    VALUES (?, ?)
    ON CONFLICT(jornada_id) DO UPDATE SET data_json=excluded.data_json
    """, (jornada_id, data_json))

    conn.commit()
    conn.close()


def load_estado(jornada_id):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT data_json FROM estados WHERE jornada_id=?", (jornada_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    return json.loads(row["data_json"])


# =========================================================
# RESUMEN / HISTORIAL
# =========================================================

def guardar_partida(jornada_id, partida):
    conn = db()
    cur = conn.cursor()

    cur.execute("""
    INSERT INTO partidas (
        jornada_id, numero_partida, x_jugadores,
        jugadores_json, rondas_json, pedidos_json, bazas_json, puntajes_json,
        ganador_idx, usd_cotizacion, pesos_json, dolares_json, creado_en
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        jornada_id,
        partida["numero_partida"],
        partida["x_jugadores"],
        json.dumps(partida["jugadores"], ensure_ascii=False),
        json.dumps(partida["rondas"]),
        json.dumps(partida["pedidos"]),
        json.dumps(partida["bazas"]),
        json.dumps(partida["puntajes"]),
        partida["ganador_idx"],
        partida["usd_cotizacion"],
        json.dumps(partida["pesos_resultado"]),
        json.dumps(partida["dolares_resultado"]),
        datetime.now().isoformat()
    ))

    conn.commit()
    conn.close()


def actualizar_resumen_jornada(jornada_id, jugadores, puntajes_finales, ganador_idx, pesos_resultado, dolares_resultado):
    conn = db()
    cur = conn.cursor()

    for i, jugador in enumerate(jugadores):
        victorias = 1 if i == ganador_idx else 0
        puntos = puntajes_finales[i]
        pesos = pesos_resultado[i]
        dolares = dolares_resultado[i]

        cur.execute("""
        INSERT INTO resumen_jornada (jornada_id, jugador, victorias, puntos, pesos, dolares)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(jornada_id, jugador)
        DO UPDATE SET
            victorias = victorias + excluded.victorias,
            puntos = puntos + excluded.puntos,
            pesos = pesos + excluded.pesos,
            dolares = dolares + excluded.dolares
        """, (jornada_id, jugador, victorias, puntos, pesos, dolares))

    conn.commit()
    conn.close()


def get_resumen_jornada(jornada_id):
    conn = db()
    cur = conn.cursor()
    cur.execute("""
    SELECT jugador, victorias, puntos, pesos, dolares
    FROM resumen_jornada
    WHERE jornada_id=?
    ORDER BY victorias DESC, puntos ASC
    """, (jornada_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_historial():
    conn = db()
    cur = conn.cursor()
    cur.execute("""
    SELECT j.id, j.fecha, COUNT(p.id) as cantidad_partidas
    FROM jornadas j
    LEFT JOIN partidas p ON p.jornada_id = j.id
    GROUP BY j.id, j.fecha
    ORDER BY j.id DESC
    LIMIT 30
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_detalle_jornada(jornada_id):
    conn = db()
    cur = conn.cursor()
    cur.execute("""
    SELECT *
    FROM partidas
    WHERE jornada_id=?
    ORDER BY numero_partida ASC
    """, (jornada_id,))
    rows = cur.fetchall()
    conn.close()

    partidas = []
    for r in rows:
        partidas.append({
            "id": r["id"],
            "numero_partida": r["numero_partida"],
            "x_jugadores": r["x_jugadores"],
            "jugadores": json.loads(r["jugadores_json"]),
            "rondas": json.loads(r["rondas_json"]),
            "pedidos": json.loads(r["pedidos_json"]),
            "bazas": json.loads(r["bazas_json"]),
            "puntajes": json.loads(r["puntajes_json"]),
            "ganador_idx": r["ganador_idx"],
            "usd_cotizacion": r["usd_cotizacion"],
            "pesos_resultado": json.loads(r["pesos_json"]),
            "dolares_resultado": json.loads(r["dolares_json"]),
        })
    return partidas


# =========================================================
# LÓGICA DEL JUEGO
# =========================================================
def limpiar_desde_ronda(partida, desde_ronda):
    x = partida["x_jugadores"]
    x_rondas = partida["x_rondas"]

    for r in range(desde_ronda, x_rondas):
        partida["pedidos"][r] = [0 for _ in range(x)]
        partida["bazas"][r] = [0 for _ in range(x)]
        partida["puntajes"][r] = [0 for _ in range(x)]

    partida["usd_cotizacion"] = 0.0
    partida["ganador_idx"] = None
    partida["pesos_resultado"] = [0 for _ in range(x)]
    partida["dolares_resultado"] = [0 for _ in range(x)]

    partida["n"] = desde_ronda
    iniciar_ronda(partida)

def rondas_segun_jugadores(x_jugadores):
    if x_jugadores == 4:
        return [2,3,4,5,6,7,8,10,8,7,6,5,4,3,2]
    if x_jugadores == 5:
        return [2,3,4,5,6,7,8,8,8,7,6,5,4,3,2]
    return []


def crear_partida(numero_partida, x_jugadores, jugadores):
    rondas = rondas_segun_jugadores(x_jugadores)
    x_rondas = len(rondas)
    partida = {
        "numero_partida": numero_partida,
        "x_jugadores": x_jugadores,
        "jugadores": jugadores[:],
        "rondas": rondas,
        "x_rondas": x_rondas,
        "pedidos": [[0 for _ in range(x_jugadores)] for _ in range(x_rondas)],
        "puntajes": [[0 for _ in range(x_jugadores)] for _ in range(x_rondas)],
        "bazas": [[0 for _ in range(x_jugadores)] for _ in range(x_rondas)],
        "n": 0,
        "pedido_turno": 0,
        "cumple_turno": 0,
        "jugador_pendiente_idx": None,
        "renuncio": False,
        "renuncio_idx": None,
        "usd_cotizacion": 0.0,
        "ganador_idx": None,
        "pesos_resultado": [0 for _ in range(x_jugadores)],
        "dolares_resultado": [0 for _ in range(x_jugadores)],
        "modo": "PEDIDOS"
    }
    iniciar_ronda(partida)
    return partida


def repartidor_de_ronda(partida):
    return partida["n"] % partida["x_jugadores"]


def orden_ronda(partida):
    rep = repartidor_de_ronda(partida)
    x = partida["x_jugadores"]
    return [(rep + j) % x for j in range(1, x + 1)]


def puntaje_anterior(partida, jugador_idx):
    n = partida["n"]
    if n == 0:
        return 0
    return partida["puntajes"][n - 1][jugador_idx]


def reiniciar_pedidos_de_ronda(partida):
    n = partida["n"]
    x = partida["x_jugadores"]
    partida["pedidos"][n] = [0 for _ in range(x)]
    partida["pedido_turno"] = 0


def reiniciar_cumplidos_de_ronda(partida):
    n = partida["n"]
    x = partida["x_jugadores"]
    partida["bazas"][n] = [0 for _ in range(x)]
    if n == 0:
        partida["puntajes"][n] = [0 for _ in range(x)]
    else:
        partida["puntajes"][n] = partida["puntajes"][n - 1][:]
    partida["cumple_turno"] = 0
    partida["jugador_pendiente_idx"] = None
    partida["renuncio"] = False
    partida["renuncio_idx"] = None


def iniciar_ronda(partida):
    reiniciar_pedidos_de_ronda(partida)
    reiniciar_cumplidos_de_ronda(partida)
    partida["modo"] = "PEDIDOS"


def resumen_ronda_actual(partida):
    n = partida["n"]
    orden = orden_ronda(partida)
    rep_idx = repartidor_de_ronda(partida)
    return {
        "ronda_numero": n + 1,
        "cartas": partida["rondas"][n],
        "repartidor_idx": rep_idx,
        "repartidor": partida["jugadores"][rep_idx],
        "orden_indices": orden,
        "orden_nombres": [partida["jugadores"][i] for i in orden],
        "pedidos": partida["pedidos"][n],
        "bazas": partida["bazas"][n],
        "puntajes": partida["puntajes"][n],
    }


def calcular_resultado_final(partida):
    finales = partida["puntajes"][partida["x_rondas"] - 1]
    menor_puntaje = min(finales)
    ganador_idx = finales.index(menor_puntaje)
    usd = partida["usd_cotizacion"]
    valor_punto_pesos = usd / 20.0

    pesos_resultado = [0 for _ in range(partida["x_jugadores"])]
    dolares_resultado = [0 for _ in range(partida["x_jugadores"])]

    total_ganador_puntos = 0

    for i in range(partida["x_jugadores"]):
        if i != ganador_idx:
            pierde_puntos = finales[i] - menor_puntaje
            pesos_resultado[i] = - pierde_puntos * valor_punto_pesos
            dolares_resultado[i] = - pierde_puntos / 20.0
            total_ganador_puntos += pierde_puntos

    pesos_resultado[ganador_idx] = total_ganador_puntos * valor_punto_pesos
    dolares_resultado[ganador_idx] = total_ganador_puntos / 20.0

    partida["ganador_idx"] = ganador_idx
    partida["pesos_resultado"] = pesos_resultado
    partida["dolares_resultado"] = dolares_resultado


def rotar_jugadores_desde_ganador(jugadores, ganador_idx):
    return jugadores[ganador_idx:] + jugadores[:ganador_idx]


# =========================================================
# VIEW MODEL
# =========================================================

def construir_status():
    jornada = get_jornada_activa()
    if not jornada:
        return {
            "jornada": None,
            "estado": None,
            "resumen_dia": [],
            "historial": get_historial(),
            "derived": {}
        }

    estado = load_estado(jornada["id"])
    resumen = get_resumen_jornada(jornada["id"])
    historial = get_historial()

    derived = {}
    if estado and estado.get("partida"):
        partida = estado["partida"]
        if partida["n"] < partida["x_rondas"]:
            derived["partida"] = resumen_ronda_actual(partida)
        else:
            derived["partida"] = None

        modo = partida.get("modo")
        orden = orden_ronda(partida)

        if modo == "PEDIDOS":
            turno = partida["pedido_turno"]
            idx = orden[turno]
            n = partida["n"]
            cartas = partida["rondas"][n]
            es_repartidor = turno == partida["x_jugadores"] - 1
            restriccion = None
            if es_repartidor:
                difer = sum(partida["pedidos"][n]) - cartas
                if difer > 0:
                    restriccion = "PUEDE PEDIR LO QUE QUIERA"
                elif difer == 0:
                    restriccion = "NO 0"
                else:
                    restriccion = f"NO {-difer}"

            derived["prompt"] = {
                "tipo": "PEDIDOS",
                "jugador_idx": idx,
                "jugador": partida["jugadores"][idx],
                "restriccion": restriccion
            }

        elif modo == "CUMPLE":
            turno = partida["cumple_turno"]
            idx = orden[turno]
            pedido = partida["pedidos"][partida["n"]][idx]
            derived["prompt"] = {
                "tipo": "CUMPLE",
                "jugador_idx": idx,
                "jugador": partida["jugadores"][idx],
                "pedido": pedido
            }

        elif modo == "MASOMENOS":
            idx = partida["jugador_pendiente_idx"]
            pedido = partida["pedidos"][partida["n"]][idx]
            derived["prompt"] = {
                "tipo": "MASOMENOS",
                "jugador_idx": idx,
                "jugador": partida["jugadores"][idx],
                "pedido": pedido
            }

        elif modo == "RONDA_REVISION":
            derived["prompt"] = {"tipo": "RONDA_REVISION"}

        elif modo == "USD_FINAL":
            derived["prompt"] = {"tipo": "USD_FINAL"}

    return {
        "jornada": jornada,
        "estado": estado,
        "resumen_dia": resumen,
        "historial": historial,
        "derived": derived
    }


# =========================================================
# ROUTES HTML
# =========================================================

@app.route("/")
def index():
    return render_template("index.html")


# =========================================================
# API
# =========================================================

@app.route("/api/status")
def api_status():
    return jsonify(construir_status())


@app.route("/api/jornada/nueva", methods=["POST"])
def api_jornada_nueva():
    activa = get_jornada_activa()
    if activa:
        return jsonify({"ok": False, "error": "Ya hay una jornada activa."}), 400

    jornada_id = crear_jornada()
    return jsonify({"ok": True, "jornada_id": jornada_id})


@app.route("/api/jornada/cerrar", methods=["POST"])
def api_jornada_cerrar():
    jornada = get_jornada_activa()
    if not jornada:
        return jsonify({"ok": False, "error": "No hay jornada activa."}), 400

    cerrar_jornada(jornada["id"])
    return jsonify({"ok": True})


@app.route("/api/partida/nueva", methods=["POST"])
def api_partida_nueva():
    jornada = get_jornada_activa()
    if not jornada:
        return jsonify({"ok": False, "error": "Primero crea una jornada."}), 400

    data = request.get_json()
    x_jugadores = int(data.get("x_jugadores", 0))
    jugadores = data.get("jugadores", [])

    if x_jugadores not in (4, 5):
        return jsonify({"ok": False, "error": "Solo 4 o 5 jugadores."}), 400

    if len(jugadores) != x_jugadores:
        return jsonify({"ok": False, "error": "Cantidad de nombres incorrecta."}), 400

    jugadores = [j.strip() for j in jugadores]
    if any(not j for j in jugadores):
        return jsonify({"ok": False, "error": "Todos los nombres son obligatorios."}), 400

    estado = load_estado(jornada["id"])
    numero_partida = estado.get("numero_partida", 0) + 1

    partida = crear_partida(numero_partida, x_jugadores, jugadores)

    nuevo_estado = {
        "modo": "PARTIDA_EN_CURSO",
        "numero_partida": numero_partida,
        "jugadores_base": None,
        "x_jugadores_base": None,
        "ultima_partida_ganador_idx": None,
        "partida": partida
    }
    save_estado(jornada["id"], nuevo_estado)

    return jsonify({"ok": True})


@app.route("/api/partida/siguiente", methods=["POST"])
def api_partida_siguiente():
    jornada = get_jornada_activa()
    if not jornada:
        return jsonify({"ok": False, "error": "No hay jornada activa."}), 400

    estado = load_estado(jornada["id"])
    if not estado:
        return jsonify({"ok": False, "error": "No hay estado actual."}), 400

    data = request.get_json()
    mantienen = bool(data.get("mantienen"))

    if mantienen:
        jugadores_base = estado["jugadores_base"]
        ganador_idx = estado["ultima_partida_ganador_idx"]
        x_jugadores = estado["x_jugadores_base"]

        jugadores_nuevos = rotar_jugadores_desde_ganador(jugadores_base, ganador_idx)
        numero_partida = estado["numero_partida"] + 1
        partida = crear_partida(numero_partida, x_jugadores, jugadores_nuevos)

        nuevo_estado = {
            "modo": "PARTIDA_EN_CURSO",
            "numero_partida": numero_partida,
            "jugadores_base": None,
            "x_jugadores_base": None,
            "ultima_partida_ganador_idx": None,
            "partida": partida
        }
        save_estado(jornada["id"], nuevo_estado)
        return jsonify({"ok": True})

    nuevo_estado = {
        "modo": "SETUP",
        "numero_partida": estado.get("numero_partida", 0),
        "jugadores_base": None,
        "x_jugadores_base": None,
        "ultima_partida_ganador_idx": None,
        "partida": None
    }
    save_estado(jornada["id"], nuevo_estado)
    return jsonify({"ok": True})


@app.route("/api/partida/pedido", methods=["POST"])
def api_partida_pedido():
    jornada = get_jornada_activa()
    if not jornada:
        return jsonify({"ok": False, "error": "No hay jornada activa."}), 400

    estado = load_estado(jornada["id"])
    if not estado or not estado.get("partida"):
        return jsonify({"ok": False, "error": "No hay partida activa."}), 400

    partida = estado["partida"]

    if partida["modo"] != "PEDIDOS":
        return jsonify({"ok": False, "error": "No estamos cargando pedidos."}), 400

    data = request.get_json() or {}

    try:
        pedido = int(data.get("pedido"))
    except:
        return jsonify({"ok": False, "error": "Pedido inválido."}), 400

    if pedido < 0:
        return jsonify({"ok": False, "error": "No puede ser negativo."}), 400

    orden = orden_ronda(partida)
    turno = partida["pedido_turno"]
    jugador_idx = orden[turno]
    n = partida["n"]
    cartas = partida["rondas"][n]

    if pedido > cartas:
        return jsonify({"ok": False, "error": f"No puede pedir más de {cartas}."}), 400

    # restricción del repartidor
    if turno == partida["x_jugadores"] - 1:
        difer = sum(partida["pedidos"][n]) - cartas
        prohibido = None

        if difer == 0:
            prohibido = 0
        elif difer < 0:
            prohibido = -difer

        if prohibido is not None and pedido == prohibido:
            return jsonify({"ok": False, "error": "MAL PEDIDO"}), 400

    partida["pedidos"][n][jugador_idx] = pedido
    partida["pedido_turno"] += 1

    if partida["pedido_turno"] >= partida["x_jugadores"]:
        partida["modo"] = "CUMPLE"

    estado["partida"] = partida
    save_estado(jornada["id"], estado)
    return jsonify({"ok": True})


@app.route("/api/partida/cumple", methods=["POST"])
def api_partida_cumple():
    jornada = get_jornada_activa()
    estado = load_estado(jornada["id"])
    partida = estado["partida"]

    data = request.get_json() or {}
    accion = data.get("accion")

    def cerrar_o_corregir():
        cartas = partida["rondas"][partida["n"]]
        if partida["renuncio"] or sum(partida["bazas"][partida["n"]]) == cartas:
            partida["modo"] = "RONDA_REVISION"
            return None

        reiniciar_cumplidos_de_ronda(partida)
        partida["modo"] = "CUMPLE"
        return "CORREGIR ANOTACIÓN"

    if partida["modo"] == "CUMPLE":
        orden = orden_ronda(partida)
        turno = partida["cumple_turno"]
        jugador_idx = orden[turno]
        pedido = partida["pedidos"][partida["n"]][jugador_idx]
        previo = puntaje_anterior(partida, jugador_idx)

        if accion == "s":
            partida["puntajes"][partida["n"]][jugador_idx] = previo - 5 - pedido
            partida["bazas"][partida["n"]][jugador_idx] = pedido
            partida["cumple_turno"] += 1

            warning = None
            if partida["cumple_turno"] >= partida["x_jugadores"]:
                warning = cerrar_o_corregir()

            estado["partida"] = partida
            save_estado(jornada["id"], estado)
            return jsonify({"ok": True, "warning": warning})

        elif accion == "n":
            partida["modo"] = "MASOMENOS"
            partida["jugador_pendiente_idx"] = jugador_idx
            estado["partida"] = partida
            save_estado(jornada["id"], estado)
            return jsonify({"ok": True})

        elif accion == "ren":
            try:
                renu_idx = int(data.get("renu_idx"))
            except:
                return jsonify({"ok": False, "error": "Jugador de renuncia inválido."}), 400

            if renu_idx < 0 or renu_idx >= partida["x_jugadores"]:
                return jsonify({"ok": False, "error": "Jugador inválido."}), 400

            n = partida["n"]
            for i in range(partida["x_jugadores"]):
                previo_i = puntaje_anterior(partida, i)
                if i == renu_idx:
                    partida["puntajes"][n][i] = previo_i + 15
                else:
                    partida["puntajes"][n][i] = previo_i

            partida["renuncio"] = True
            partida["renuncio_idx"] = renu_idx
            partida["modo"] = "RONDA_REVISION"

            estado["partida"] = partida
            save_estado(jornada["id"], estado)
            return jsonify({"ok": True})

        else:
            return jsonify({"ok": False, "error": "Acción inválida."}), 400

    elif partida["modo"] == "MASOMENOS":
        idx = partida["jugador_pendiente_idx"]
        pedido = partida["pedidos"][partida["n"]][idx]
        previo = puntaje_anterior(partida, idx)

        try:
            hizo = int(data.get("hizo"))
        except:
            return jsonify({"ok": False, "error": "Valor inválido."}), 400

        cartas = partida["rondas"][partida["n"]]

        if hizo < 0:
            return jsonify({"ok": False, "error": "No puede ser negativo."}), 400

        if hizo > cartas:
            return jsonify({"ok": False, "error": f"No puede hacer más de {cartas} bazas."}), 400

        if hizo == pedido:
            return jsonify({"ok": False, "error": "REVISAR"}), 400

        partida["puntajes"][partida["n"]][idx] = previo + 5 + abs(pedido - hizo)
        partida["bazas"][partida["n"]][idx] = hizo
        partida["cumple_turno"] += 1
        partida["jugador_pendiente_idx"] = None
        partida["modo"] = "CUMPLE"

        warning = None
        if partida["cumple_turno"] >= partida["x_jugadores"]:
            warning = cerrar_o_corregir()

        estado["partida"] = partida
        save_estado(jornada["id"], estado)
        return jsonify({"ok": True, "warning": warning})

    return jsonify({"ok": False, "error": "No estamos en fase de cumple."}), 400

    jornada = get_jornada_activa()
    estado = load_estado(jornada["id"])
    partida = estado["partida"]

    data = request.get_json()
    accion = data.get("accion")

    if partida["modo"] == "CUMPLE":
        orden = orden_ronda(partida)
        turno = partida["cumple_turno"]
        jugador_idx = orden[turno]
        pedido = partida["pedidos"][partida["n"]][jugador_idx]
        previo = puntaje_anterior(partida, jugador_idx)

        if accion == "s":
            partida["puntajes"][partida["n"]][jugador_idx] = previo - 5 - pedido
            partida["bazas"][partida["n"]][jugador_idx] = pedido
            partida["cumple_turno"] += 1

        elif accion == "n":
            partida["modo"] = "MASOMENOS"
            partida["jugador_pendiente_idx"] = jugador_idx
            estado["partida"] = partida
            save_estado(jornada["id"], estado)
            return jsonify({"ok": True})

        elif accion == "ren":
            try:
                renu_idx = int(data.get("renu_idx"))
            except:
                return jsonify({"ok": False, "error": "Jugador de renuncia inválido."}), 400

            if renu_idx < 0 or renu_idx >= partida["x_jugadores"]:
                return jsonify({"ok": False, "error": "Jugador inválido."}), 400

            n = partida["n"]
            for i in range(partida["x_jugadores"]):
                previo_i = puntaje_anterior(partida, i)
                if i == renu_idx:
                    partida["puntajes"][n][i] = previo_i + 15
                else:
                    partida["puntajes"][n][i] = previo_i

            partida["renuncio"] = True
            partida["renuncio_idx"] = renu_idx
            partida["modo"] = "RONDA_REVISION"
            estado["partida"] = partida
            save_estado(jornada["id"], estado)
            return jsonify({"ok": True})

        else:
            return jsonify({"ok": False, "error": "Acción inválida."}), 400

        if partida["cumple_turno"] >= partida["x_jugadores"]:
            if sum(partida["bazas"][partida["n"]]) == partida["rondas"][partida["n"]]:
                partida["modo"] = "RONDA_REVISION"
            else:
                reiniciar_cumplidos_de_ronda(partida)
                partida["modo"] = "CUMPLE"

        estado["partida"] = partida
        save_estado(jornada["id"], estado)
        return jsonify({"ok": True})

    elif partida["modo"] == "MASOMENOS":
        idx = partida["jugador_pendiente_idx"]
        pedido = partida["pedidos"][partida["n"]][idx]
        previo = puntaje_anterior(partida, idx)

        try:
            hizo = int(data.get("hizo"))
        except:
            return jsonify({"ok": False, "error": "Valor inválido."}), 400

        if hizo < 0:
            return jsonify({"ok": False, "error": "No puede ser negativo."}), 400

        if hizo == pedido:
            return jsonify({"ok": False, "error": "REVISAR"}), 400

        partida["puntajes"][partida["n"]][idx] = previo + 5 + abs(pedido - hizo)
        partida["bazas"][partida["n"]][idx] = hizo
        partida["cumple_turno"] += 1
        partida["jugador_pendiente_idx"] = None
        partida["modo"] = "CUMPLE"

        if partida["cumple_turno"] >= partida["x_jugadores"]:
            if sum(partida["bazas"][partida["n"]]) == partida["rondas"][partida["n"]]:
                partida["modo"] = "RONDA_REVISION"
            else:
                reiniciar_cumplidos_de_ronda(partida)
                partida["modo"] = "CUMPLE"

        estado["partida"] = partida
        save_estado(jornada["id"], estado)
        return jsonify({"ok": True})

    return jsonify({"ok": False, "error": "No estamos en fase de cumple."}), 400


@app.route("/api/partida/ronda_ok", methods=["POST"])
def api_partida_ronda_ok():
    jornada = get_jornada_activa()
    estado = load_estado(jornada["id"])
    partida = estado["partida"]

    if partida["modo"] != "RONDA_REVISION":
        return jsonify({"ok": False, "error": "No estamos revisando ronda."}), 400

    data = request.get_json()
    ok = bool(data.get("ok"))

    if not ok:
        iniciar_ronda(partida)
        estado["partida"] = partida
        save_estado(jornada["id"], estado)
        return jsonify({"ok": True})

    partida["n"] += 1

    if partida["n"] >= partida["x_rondas"]:
        partida["modo"] = "USD_FINAL"
    else:
        iniciar_ronda(partida)

    estado["partida"] = partida
    save_estado(jornada["id"], estado)
    return jsonify({"ok": True})


@app.route("/api/partida/finalizar", methods=["POST"])
def api_partida_finalizar():
    jornada = get_jornada_activa()
    estado = load_estado(jornada["id"])
    partida = estado["partida"]

    if partida["modo"] != "USD_FINAL":
        return jsonify({"ok": False, "error": "La partida no está lista para cerrar."}), 400

    data = request.get_json()
    try:
        usd = float(data.get("usd"))
    except:
        return jsonify({"ok": False, "error": "Cotización inválida."}), 400

    if usd <= 0:
        return jsonify({"ok": False, "error": "La cotización debe ser mayor a 0."}), 400

    partida["usd_cotizacion"] = usd
    calcular_resultado_final(partida)

    guardar_partida(jornada["id"], partida)
    finales = partida["puntajes"][partida["x_rondas"] - 1]
    actualizar_resumen_jornada(
        jornada["id"],
        partida["jugadores"],
        finales,
        partida["ganador_idx"],
        partida["pesos_resultado"],
        partida["dolares_resultado"]
    )

    nuevo_estado = {
        "modo": "POST_PARTIDA",
        "numero_partida": partida["numero_partida"],
        "jugadores_base": partida["jugadores"][:],
        "x_jugadores_base": partida["x_jugadores"],
        "ultima_partida_ganador_idx": partida["ganador_idx"],
        "partida": partida
    }
    save_estado(jornada["id"], nuevo_estado)

    return jsonify({"ok": True})
@app.route("/api/partida/editar_ronda", methods=["POST"])
def api_partida_editar_ronda():
    jornada = get_jornada_activa()
    if not jornada:
        return jsonify({"ok": False, "error": "No hay jornada activa."}), 400

    estado = load_estado(jornada["id"])
    if not estado or not estado.get("partida"):
        return jsonify({"ok": False, "error": "No hay partida activa."}), 400

    if estado.get("modo") != "PARTIDA_EN_CURSO":
        return jsonify({"ok": False, "error": "Solo se puede editar la partida actual antes de guardarla."}), 400

    partida = estado["partida"]

    data = request.get_json() or {}
    try:
        ronda_numero = int(data.get("ronda"))
    except:
        return jsonify({"ok": False, "error": "Ronda inválida."}), 400

    ronda_idx = ronda_numero - 1

    if ronda_idx < 0 or ronda_idx >= partida["x_rondas"]:
        return jsonify({"ok": False, "error": "Ronda fuera de rango."}), 400

    limpiar_desde_ronda(partida, ronda_idx)

    estado["partida"] = partida
    save_estado(jornada["id"], estado)

    return jsonify({
        "ok": True,
        "warning": f"Se reabrió la ronda {ronda_numero}. Se borraron esa ronda y las siguientes."
    })

@app.route("/api/historial/<int:jornada_id>")
def api_historial_detalle(jornada_id):
    return jsonify({
        "ok": True,
        "partidas": get_detalle_jornada(jornada_id)
    })
@app.route("/api/export/resumen.csv")
def api_export_resumen_csv():
    jornada = get_jornada_activa()
    if not jornada:
        return "No hay jornada activa", 400

    resumen = get_resumen_jornada(jornada["id"])

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Jugador", "Victorias", "Puntos", "Pesos", "USD"])

    for row in resumen:
        writer.writerow([
            row["jugador"],
            row["victorias"],
            row["puntos"],
            row["pesos"],
            row["dolares"]
        ])

    response = Response(output.getvalue(), mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = f"attachment; filename=resumen_{jornada['fecha']}.csv"
    return response

if __name__ == "__main__":
    init_db()
    import os
    port = int(os.environ.get("PORT", 5001))
    app.run(debug=False, host="0.0.0.0", port=port)