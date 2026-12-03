"""
main.py - Smart Waste Management (Pasos 1-7)
Sensores + actuadores + eventos + WiFi + MQTT + almacenamiento local (outbox)
+ ThingSpeak (dashboard y comandos desde la nube).

Flujo de datos:
  sensores -> store.append() (SIEMPRE a disco con timestamp)
           -> store.flush()  (envía por MQTT cuando hay conexión, en orden)

Modelo orientado a eventos:
  * Timer periódico  -> marca que toca leer sensores (flag)
  * IRQ del pulsador -> evento de tapa abierta/cerrada
  * MQTT             -> comandos remotos (cola, se atienden en el bucle)
  * Bucle principal  -> despacha los eventos pendientes

Comandos remotos (topic <base>/cmd):
  lock, unlock, auto, mute, unmute, read, outage (corte de red simulado)
También llegan por ThingSpeak TalkBack (mismos comandos, en mayúsculas o minúsculas).
"""
import time
from machine import Timer

import config
import wifi
from sensors import UltrasonicSensor, TempHumiditySensor, LidSensor
from actuators import StatusLeds, Buzzer, LidLock, Display
from mqtt_client import MqttService
from storage import Storage
from cloud import ThingSpeak

# ---------- Hardware ----------
ultra = UltrasonicSensor(config.PIN_TRIG, config.PIN_ECHO)
dht22 = TempHumiditySensor(config.PIN_DHT)
leds = StatusLeds(config.PIN_LED_GREEN, config.PIN_LED_YELLOW, config.PIN_LED_RED)
buzzer = Buzzer(config.PIN_BUZZER)
lock = LidLock(config.PIN_SERVO)
display = Display()
store = Storage()
cloud = ThingSpeak()

# ---------- Estado ----------
read_pending = False
lid_event = None            # None | True (abierta) | False (cerrada)
last_state = None
lock_override = None        # None (auto) | "lock" | "unlock"
last_data = None            # última telemetría (para ThingSpeak)
mqtt = None


# ---------- Reglas de negocio ----------
def evaluate(fill, temp):
    if temp is not None and temp >= config.TEMP_ALERT:
        return "FIRE"
    if fill is None:
        return "OK"
    if fill >= config.FILL_FULL:
        return "FULL"
    if fill >= config.FILL_WARN:
        return "WARN"
    return "OK"


def apply_outputs(state):
    """Aplica el estado a LEDs, buzzer y servo (respeta override remoto)."""
    global lock_override
    leds.set_state(state)
    buzzer.alarm(state in ("FULL", "FIRE"))
    if lock_override == "unlock" and state != "FULL":
        lock_override = None            # contenedor vaciado: vuelve a modo auto
    if lock_override is None:
        want_lock = (state == "FULL")
    else:
        want_lock = (lock_override == "lock")
    if want_lock and not lock.locked:
        lock.lock()
    elif not want_lock and lock.locked:
        lock.unlock()


# ---------- Eventos ----------
def send_event(etype, detail=""):
    print("EVENTO:", etype, detail)
    store.append("events", wifi.stamp({"device": config.DEVICE_ID,
                                       "type": etype, "detail": detail}))


def on_timer(t):                         # contexto de interrupción: solo flag
    global read_pending
    read_pending = True


def on_lid_change(is_open):              # lo despacha micropython.schedule
    global lid_event
    lid_event = is_open


def handle_command(cmd, source="mqtt"):
    """Ejecuta un comando remoto (de MQTT o ThingSpeak) y registra el ACK."""
    global lock_override
    ok = True
    if cmd == "lock":
        lock_override = "lock"
    elif cmd == "unlock":
        lock_override = "unlock"
    elif cmd == "auto":
        lock_override = None
    elif cmd == "mute":
        buzzer.mute(True)
    elif cmd == "unmute":
        buzzer.mute(False)
    elif cmd in ("read", "outage"):
        pass
    else:
        ok = False
    if ok:
        process_reading()
    send_event("command", "%s via %s" % (cmd, source))
    store.append("ack", wifi.stamp({"device": config.DEVICE_ID, "cmd": cmd,
                                    "result": "ok" if ok else "unknown"}))
    if cmd == "outage":                  # demo: se corta DESPUÉS de guardar el ack
        mqtt.simulate_outage(config.OUTAGE_DEMO_S)


def send_record(kind, data):
    """Callback de flush(): publica un registro guardado."""
    if wifi.unix_ts() - data.get("ts", 0) > 15:
        data["replay"] = True            # dato atrasado, reenviado del disco
    return mqtt.publish(kind, data)


# ---------- Procesos ----------
def process_reading():
    global last_state, last_data
    fill, dist = ultra.fill_percent()
    temp, hum = dht22.read()
    state = evaluate(fill, temp)

    apply_outputs(state)

    if state == "FIRE":
        display.show("!! ALERTA FUEGO", "Temp: {}C".format(temp))
    else:
        display.show("Llenado: {}%".format(fill),
                     "T:{}C H:{}%".format(temp, hum))

    data = wifi.stamp({
        "device": config.DEVICE_ID,
        "fill": fill, "dist": dist, "temp": temp, "hum": hum,
        "state": state, "lid_open": lid.is_open,
        "locked": lock.locked, "muted": buzzer._muted,
    })
    last_data = data
    print(data, "| pendiente:", store.pending(), "B")
    store.append("telemetry", data)

    if state != last_state:
        send_event("state_change", "{}->{}".format(last_state, state))
        last_state = state


def process_lid_event(is_open):
    buzzer.beep(1500, 100)
    send_event("lid_open" if is_open else "lid_close")
    if is_open:
        display.show("Tapa ABIERTA", "")
    else:
        process_reading()


# ---------- Arranque ----------
print("Smart Waste Management - iniciando")
print("Storage: log=%d B, pendiente=%d B" % (store.size, store.pending()))
display.show("Conectando WiFi", config.WIFI_SSID)
if wifi.connect_wifi():
    print("WiFi OK")
    display.show("Sincronizando", "hora (NTP)...")
    print("NTP:", "OK" if wifi.sync_time(6) else "FALLO")
else:
    print("WiFi no disponible: modo local")

mqtt = MqttService(handle_command)
mqtt.connect()

lid = LidSensor(config.PIN_LID, on_change=on_lid_change)
timer = Timer(mode=Timer.PERIODIC, period=config.READ_INTERVAL_MS,
              callback=on_timer)

send_event("boot", "sistema iniciado")
process_reading()

# ---------- Bucle principal (dispatcher de eventos) ----------
while True:
    wifi.maybe_sync()
    mqtt.poll()
    if lid_event is not None:
        ev, lid_event = lid_event, None
        process_lid_event(ev)
    if read_pending:
        read_pending = False
        process_reading()
    if mqtt.connected:
        store.flush(send_record, config.FLUSH_BATCH)
    cloud.tick(last_data, lambda c: handle_command(c, "thingspeak"))
    time.sleep_ms(20)