"""
mqtt_client.py - Servicio MQTT del dispositivo.

Tópicos (prefijo = config.TOPIC_BASE):
  <base>/telemetry  -> lecturas periódicas (JSON)
  <base>/events     -> eventos (tapa, cambio de estado, comandos...)
  <base>/status     -> "online"/"offline" (retenido + Last Will)
  <base>/cmd        <- comandos remotos (texto o JSON {"cmd": "..."})
  <base>/ack        -> confirmación de cada comando ejecutado

Los comandos entrantes se ENCOLAN y se entregan desde poll(), de modo que
nunca se ejecutan en medio de otra operación (p. ej. mientras se envía).
"""
import json
import time

from mqtt_simple import MQTTClient

import config
import wifi


def topic(sub):
    return config.TOPIC_BASE + "/" + sub


class MqttService:
    def __init__(self, on_command):
        self.on_command = on_command
        self.client = None
        self.connected = False
        self._last_try = -config.MQTT_RECONNECT_MS
        self._blocked_until = None       # para el corte simulado
        self._cmd_queue = []

    # ---- callback interno: solo encola ----
    def _on_msg(self, tpc, msg):
        try:
            text = msg.decode().strip()
            cmd = text
            if text.startswith("{"):
                cmd = json.loads(text).get("cmd", "")
        except (ValueError, UnicodeError):
            return
        if len(self._cmd_queue) < 10:
            self._cmd_queue.append(str(cmd).lower())

    # ---- conexión ----
    def connect(self):
        try:
            c = MQTTClient(config.MQTT_CLIENT_ID, config.MQTT_BROKER,
                           port=config.MQTT_PORT,
                           user=config.MQTT_USER, password=config.MQTT_PASSWORD,
                           keepalive=60)
            c.set_last_will(topic("status"), b"offline", retain=True)
            c.set_callback(self._on_msg)
            c.connect()
            c.subscribe(topic("cmd"))
            c.publish(topic("status"), b"online", retain=True)
            self.client = c
            self.connected = True
            print("MQTT conectado a", config.MQTT_BROKER)
        except Exception as e:           # red caída, DNS, broker, etc.
            print("MQTT error al conectar:", e)
            self.connected = False
        return self.connected

    # ---- publicar ----
    def publish(self, sub, data):
        """Publica un dict como JSON. True solo si el broker lo aceptó."""
        if not self.connected:
            return False
        try:
            qos = config.MQTT_QOS
            if qos:
                self.client.sock.settimeout(5)   # no colgarse esperando PUBACK
            self.client.publish(topic(sub), json.dumps(data), qos=qos)
            return True
        except (OSError, AssertionError):
            self.connected = False
            return False

    # ---- demo de resiliencia ----
    def simulate_outage(self, seconds):
        """Corta la conexión de golpe y bloquea la reconexión N segundos."""
        try:
            self.client.sock.close()     # cierre abrupto (el broker enviará el LWT)
        except Exception:
            pass
        self.connected = False
        self._blocked_until = time.ticks_add(time.ticks_ms(), seconds * 1000)
        print("MQTT: corte simulado de", seconds, "s")

    # ---- bucle (llamar seguido desde main) ----
    def poll(self):
        """Atiende mensajes, reconecta si hace falta y entrega comandos."""
        now = time.ticks_ms()
        if self._blocked_until is not None:
            if time.ticks_diff(now, self._blocked_until) < 0:
                return
            self._blocked_until = None

        if not self.connected:
            if time.ticks_diff(now, self._last_try) >= config.MQTT_RECONNECT_MS:
                self._last_try = now
                if not wifi.is_connected():
                    wifi.connect_wifi(5, 1)      # 1 intento corto, no bloquea mucho
                if wifi.is_connected():
                    if not wifi.synced:          # el WiFi volvió: arreglar la hora
                        print("NTP:", "OK" if wifi.sync_time(1) else "FALLO")
                    self.connect()
        else:
            try:
                for _ in range(5):               # vacía hasta 5 mensajes pendientes
                    if self.client.check_msg() is None:
                        break
            except OSError:
                self.connected = False

        while self._cmd_queue:
            self.on_command(self._cmd_queue.pop(0))