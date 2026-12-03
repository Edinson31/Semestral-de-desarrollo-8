"""
cloud.py - Integración con ThingSpeak (plataforma en la nube).

  * push():         envía la última lectura al canal (dashboard en tiempo real)
  * poll_command(): consulta la cola TalkBack y devuelve el siguiente comando
  * tick():         ejecuta ambas con su propio intervalo, sin bloquear el bucle

Campos del canal:
  field1 Llenado (%)   field2 Temperatura (C)  field3 Humedad (%)
  field4 Distancia (cm) field5 Estado (0 OK,1 WARN,2 FULL,3 FIRE)
  field6 Tapa abierta   field7 Bloqueada       field8 Silenciada
"""
import time

try:
    import urequests as requests
except ImportError:
    try:
        import requests
    except ImportError:
        import mip
        mip.install("urequests")
        import urequests as requests

import config
import wifi

STATE_CODE = {"OK": 0, "WARN": 1, "FULL": 2, "FIRE": 3}
BASE = ("https://" if config.THINGSPEAK_HTTPS else "http://") + "api.thingspeak.com"


def _due(last, interval_s):
    return last is None or time.ticks_diff(time.ticks_ms(), last) >= interval_s * 1000


class ThingSpeak:
    def __init__(self):
        self.push_enabled = bool(config.THINGSPEAK_WRITE_KEY)
        self.cmd_enabled = bool(config.THINGSPEAK_TALKBACK_ID
                                and config.THINGSPEAK_TALKBACK_KEY)
        self._last_push = None
        self._last_poll = None
        print("ThingSpeak: envío=%s comandos=%s" % (self.push_enabled, self.cmd_enabled))

    def _get(self, url):
        """GET con manejo de errores. Devuelve el cuerpo (str) o None.
        Imprime cuánto tardó: sirve para detectar si la red bloquea el bucle."""
        r = None
        t0 = time.ticks_ms()
        try:
            r = requests.get(url)
            return r.text if r.status_code == 200 else None
        except Exception as e:           # red caída, TLS, memoria...
            print("ThingSpeak error:", e)
            return None
        finally:
            if r:
                r.close()
            print("  (HTTP tardó %d ms)" % time.ticks_diff(time.ticks_ms(), t0))

    def push(self, data):
        """Envía una lectura. True si ThingSpeak la aceptó (respuesta != 0)."""
        values = (data.get("fill"), data.get("temp"), data.get("hum"),
                  data.get("dist"), STATE_CODE.get(data.get("state"), 0),
                  int(bool(data.get("lid_open"))), int(bool(data.get("locked"))),
                  int(bool(data.get("muted"))))
        q = "api_key=" + config.THINGSPEAK_WRITE_KEY
        for i, v in enumerate(values, 1):
            if v is not None:
                q += "&field%d=%s" % (i, v)
        q += "&status=" + str(data.get("state", ""))
        body = self._get(BASE + "/update?" + q)
        return body is not None and body.strip() not in ("", "0")

    def poll_command(self):
        """Devuelve el siguiente comando TalkBack (minúsculas) o None."""
        url = "%s/talkbacks/%s/commands/execute?api_key=%s" % (
            BASE, config.THINGSPEAK_TALKBACK_ID, config.THINGSPEAK_TALKBACK_KEY)
        body = self._get(url)
        if body and body.strip():
            return body.strip().lower()
        return None

    def tick(self, data, on_command):
        """Llamar seguido desde el bucle principal; respeta los intervalos."""
        if not wifi.is_connected():
            return
        if self.push_enabled and data and _due(self._last_push, config.TS_PUSH_S):
            self._last_push = time.ticks_ms()
            print("ThingSpeak push:", "OK" if self.push(data) else "FALLO")
        if self.cmd_enabled and _due(self._last_poll, config.TS_POLL_S):
            self._last_poll = time.ticks_ms()
            cmd = self.poll_command()
            if cmd:
                print("ThingSpeak comando:", cmd)
                on_command(cmd)