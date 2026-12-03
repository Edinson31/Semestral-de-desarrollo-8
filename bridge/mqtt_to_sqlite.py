#!/usr/bin/env python3
"""
mqtt_to_sqlite.py - Puente MQTT -> SQLite.

Se suscribe a  <base>/<device>/#  en el broker y guarda en SQLite:
  telemetry -> tabla readings
  events    -> tabla events
  ack       -> tabla commands
  status    -> tabla device_status

Es idempotente: INSERT OR IGNORE + UNIQUE evitan duplicados cuando el Pico
reenvía datos desde su outbox. Usa sesión persistente (clean_session=False)
para que el broker guarde los mensajes QoS 1 si el puente estuvo apagado.

Uso:
  python bridge/mqtt_to_sqlite.py --base ds8utp/tunombre123/smartwaste
"""
import argparse
import json
import logging
import sqlite3
import sys
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = ROOT / "sql" / "schema.sql"

log = logging.getLogger("bridge")


# ----------------------------------------------------------------------
# Base de datos
# ----------------------------------------------------------------------
def init_db(path):
    """Abre la BD y crea las tablas desde sql/schema.sql."""
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")      # permite consultar mientras se escribe
    db.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
    db.commit()
    return db


def _flag(value):
    return 1 if value else 0


def save_telemetry(db, d):
    cur = db.execute(
        """INSERT OR IGNORE INTO readings
           (device, ts, time_local, fill, dist, temp, hum, state,
            lid_open, locked, muted, replay)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (d["device"], int(d["ts"]), d.get("time", ""), d.get("fill"),
         d.get("dist"), d.get("temp"), d.get("hum"), d.get("state", "OK"),
         _flag(d.get("lid_open")), _flag(d.get("locked")),
         _flag(d.get("muted")), _flag(d.get("replay"))))
    return cur.rowcount


def save_event(db, d):
    cur = db.execute(
        """INSERT OR IGNORE INTO events
           (device, ts, time_local, type, detail, replay)
           VALUES (?,?,?,?,?,?)""",
        (d["device"], int(d["ts"]), d.get("time", ""), d.get("type", ""),
         str(d.get("detail", "")), _flag(d.get("replay"))))
    return cur.rowcount


def save_command(db, d):
    cur = db.execute(
        """INSERT OR IGNORE INTO commands
           (device, ts, time_local, cmd, result, replay)
           VALUES (?,?,?,?,?,?)""",
        (d["device"], int(d["ts"]), d.get("time", ""), d.get("cmd", ""),
         d.get("result", ""), _flag(d.get("replay"))))
    return cur.rowcount


def save_status(db, device, status):
    db.execute(
        """INSERT INTO device_status (device, status, updated_at)
           VALUES (?, ?, datetime('now'))
           ON CONFLICT(device) DO UPDATE
           SET status = excluded.status, updated_at = excluded.updated_at""",
        (device, status))
    return 1


_HANDLERS = {"telemetry": save_telemetry, "events": save_event, "ack": save_command}


def process_message(db, topic, payload):
    """
    Procesa un mensaje MQTT. Devuelve (tipo, insertado) donde insertado es
    True si se guardó una fila nueva y False si era duplicado o inválido.
    Separada del cliente MQTT para poder probarla sin broker.
    """
    parts = topic.split("/")
    kind = parts[-1]

    if kind == "status":                       # texto plano, no JSON
        device = parts[-2] if len(parts) >= 2 else "unknown"
        save_status(db, device, payload.decode(errors="replace").strip())
        db.commit()
        return kind, True

    handler = _HANDLERS.get(kind)
    if handler is None:
        return kind, False                     # tópico que no nos interesa (p. ej. cmd)

    try:
        data = json.loads(payload)
        if "device" not in data or "ts" not in data:
            raise KeyError("faltan campos device/ts")
        inserted = handler(db, data) > 0
        db.commit()
    except (ValueError, KeyError, TypeError, sqlite3.Error) as e:
        log.warning("Mensaje descartado en %s: %s", topic, e)
        return kind, False
    return kind, inserted


# ----------------------------------------------------------------------
# Cliente MQTT
# ----------------------------------------------------------------------
def make_client(client_id):
    """Compatible con paho-mqtt 1.x y 2.x."""
    try:
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
                           clean_session=False, protocol=mqtt.MQTTv311)
    except AttributeError:                     # paho 1.x
        return mqtt.Client(client_id, clean_session=False)


def main():
    ap = argparse.ArgumentParser(description="Puente MQTT -> SQLite")
    ap.add_argument("--broker", default="broker.hivemq.com")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--base", default="ds8utp/tunombre123/smartwaste",
                    help="mismo TOPIC_BASE del Pico, SIN el device id")
    ap.add_argument("--db", default="smart_waste.db")
    ap.add_argument("--client-id", default=None)
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    db = init_db(args.db)
    counts = {"telemetry": 0, "events": 0, "ack": 0, "status": 0}

    def on_connect(client, userdata, flags, rc, props=None):
        log.info("Conectado al broker (rc=%s). Suscribiendo a %s/+/#", rc, args.base)
        client.subscribe(args.base + "/+/#", qos=1)   # se re-suscribe tras reconectar

    def on_message(client, userdata, msg):
        kind, inserted = process_message(db, msg.topic, msg.payload)
        if inserted:
            counts[kind] = counts.get(kind, 0) + 1
            log.info("[%s] guardado (total sesión: %s)", kind, counts)
        elif kind in _HANDLERS:
            log.info("[%s] duplicado/ignorado", kind)

    client = make_client(args.client_id or "bridge-" + args.base.replace("/", "-"))
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.connect(args.broker, args.port, keepalive=60)
    log.info("Puente iniciado. BD: %s  (Ctrl+C para salir)", args.db)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        log.info("Saliendo...")
    finally:
        client.disconnect()
        db.close()


if __name__ == "__main__":
    sys.exit(main())
