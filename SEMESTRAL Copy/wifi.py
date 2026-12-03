"""
wifi.py - Conexión WiFi y sincronización de hora (NTP).
(Se llama wifi.py y no network.py para no chocar con el módulo
 integrado 'network' de MicroPython.)
"""
import time
import network
import ntptime

import config

# Según la versión del firmware, el reloj cuenta desde 1970 (nuevo) o 2000 (viejo).
# Se detecta solo: gmtime(0) devuelve el año de la época.
_UNIX_OFFSET = 0 if time.gmtime(0)[0] == 1970 else 946684800

synced = False             # True cuando el reloj se sincronizó con NTP


def connect_wifi(timeout_s=15, attempts=3):
    """Conecta a la red WiFi con reintentos. Devuelve True si lo logró."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    for n in range(attempts):
        if wlan.isconnected():
            return True
        print("WiFi: intento", n + 1, "de", attempts)
        try:
            wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
        except OSError as e:
            print("WiFi error:", e)
        t0 = time.ticks_ms()
        while not wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), t0) > timeout_s * 1000:
                break
            time.sleep_ms(250)
        if wlan.isconnected():
            return True
        try:
            wlan.disconnect()
        except OSError:
            pass
        time.sleep_ms(500)
    return wlan.isconnected()


def is_connected():
    return network.WLAN(network.STA_IF).isconnected()


_NTP_HOSTS = ("pool.ntp.org", "time.google.com", "time.cloudflare.com", "time.nist.gov")
_last_sync_try = None


def sync_time(retries=3):
    """Sincroniza el reloj interno (UTC) con NTP, rotando de servidor en cada intento."""
    global synced
    ntptime.timeout = 3
    for i in range(retries):
        ntptime.host = _NTP_HOSTS[i % len(_NTP_HOSTS)]
        try:
            ntptime.settime()
            synced = True
            return True
        except (OSError, OverflowError):
            time.sleep_ms(500)
    return False


def maybe_sync(interval_s=30):
    """Si la hora aún no está sincronizada, reintenta cada interval_s (sin bloquear mucho)."""
    global _last_sync_try
    if synced or not is_connected():
        return
    now = time.ticks_ms()
    if _last_sync_try is not None and time.ticks_diff(now, _last_sync_try) < interval_s * 1000:
        return
    _last_sync_try = now
    print("NTP (reintento):", "OK" if sync_time(2) else "FALLO")


def unix_ts():
    """Timestamp Unix (UTC) en segundos."""
    return time.time() + _UNIX_OFFSET


def iso_local():
    """Hora local (Panamá) en formato ISO 8601 sin zona."""
    t = time.localtime(time.time() + config.UTC_OFFSET_H * 3600)
    return "%04d-%02d-%02dT%02d:%02d:%02d" % t[:6]


def stamp(data):
    """Agrega marcas de tiempo a un diccionario y lo devuelve."""
    data["ts"] = unix_ts()
    data["time"] = iso_local()
    return data