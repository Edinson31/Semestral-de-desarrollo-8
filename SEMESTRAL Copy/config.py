"""
config.py - Configuración central del sistema Smart Waste Management.
Todos los pines, umbrales y credenciales se definen aquí.
"""

# ---------- Pines (Raspberry Pi Pico W) ----------
PIN_I2C_SDA = 0
PIN_I2C_SCL = 1
I2C_ID = 0
LCD_ADDR = 0x27          # Dirección I2C del LCD en Wokwi

PIN_ECHO = 2             # HC-SR04
PIN_TRIG = 3
PIN_DHT = 4              # DHT22
PIN_LID = 5              # Pulsador = sensor de tapa (a GND, pull-up)

PIN_LED_GREEN = 10
PIN_LED_YELLOW = 11
PIN_LED_RED = 12
PIN_BUZZER = 13
PIN_SERVO = 14

# ---------- Contenedor ----------
CONTAINER_HEIGHT_CM = 100    # Distancia sensor -> fondo (contenedor vacío)

# ---------- Umbrales ----------
FILL_WARN = 60               # % de llenado -> amarillo
FILL_FULL = 85               # % de llenado -> rojo + bloqueo de tapa
TEMP_ALERT = 50              # °C -> posible incendio

# ---------- Tiempos ----------
READ_INTERVAL_MS = 2000      # Periodo de lectura de sensores
DEBOUNCE_MS = 50             # Antirrebote del pulsador

# ---------- Servo (tapa) ----------
SERVO_UNLOCKED_ANGLE = 0
SERVO_LOCKED_ANGLE = 90

# ---------- WiFi (Wokwi) ----------
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASSWORD = ""

# ---------- Hora ----------
UTC_OFFSET_H = -5            # Panamá (UTC-5)

# ---------- MQTT (HiveMQ broker público) ----------
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_USER = None
MQTT_PASSWORD = None
MQTT_RECONNECT_MS = 5000

# !!! CAMBIA "tunombre123" por algo único: el broker público es compartido !!!
DEVICE_ID = "bin01"
TOPIC_BASE = "ds8utp/anel2026/smartwaste/" + DEVICE_ID
MQTT_CLIENT_ID = "pico-" + DEVICE_ID + "-anel2026"

# ---------- Almacenamiento local (Paso 5) ----------
LOG_FILE = "log.jsonl"
CURSOR_FILE = "cursor.json"
LOG_MAX_BYTES = 32768
FLUSH_BATCH = 5
MQTT_QOS = 1
OUTAGE_DEMO_S = 30

THINGSPEAK_WRITE_KEY = "9N5WMEVO4E6V4NSD"
THINGSPEAK_TALKBACK_ID = "58653"
THINGSPEAK_TALKBACK_KEY = "YO0N74OYOBMYFR5M"
THINGSPEAK_HTTPS = True
TS_PUSH_S = 20
TS_POLL_S = 10