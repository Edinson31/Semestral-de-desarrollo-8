# Smart Waste Management — Sistema IoT Ciberfísico

Proyecto final de **Desarrollo de Software VIII (UTP)**. Sistema IoT que monitorea un contenedor de
residuos urbanos: mide el nivel de llenado, la temperatura y la humedad, detecta la apertura de la
tapa, avisa localmente (LEDs, buzzer, LCD), guarda todo con marca de tiempo, lo envía por MQTT a una
base de datos SQLite y a la nube (ThingSpeak), y acepta comandos remotos.

Corre en una **Raspberry Pi Pico W (MicroPython)** simulada en **Wokwi**.

---

## Características

- **3 sensores:** ultrasónico HC-SR04 (nivel de llenado), DHT22 (temperatura y humedad) y pulsador
  como sensor de tapa (interrupción de hardware).
- **4 actuadores:** 3 LEDs (verde, amarillo, rojo), buzzer PWM, servomotor (bloqueo de tapa) y
  LCD 16x2 I2C.
- **Programación orientada a eventos:** temporizador periódico, IRQ del pulsador y cola de
  comandos remotos, despachados desde el bucle principal.
- **Almacenamiento local resiliente (outbox):** cada dato se guarda primero en disco con marca de
  tiempo y se reenvía en orden cuando hay conexión. Si se cae la red no se pierde nada.
- **MQTT** (HiveMQ, broker público) con QoS 1, Last Will y reconexión automática.
- **Base de datos SQLite** en la PC, con consultas de históricos.
- **Nube: ThingSpeak** con dashboard en tiempo real y comandos hacia el dispositivo (TalkBack).

## Estados del contenedor

| Estado | Condición | Salida |
|---|---|---|
| `OK` | Llenado < 60 % y temperatura < 50 °C | LED verde |
| `WARN` | Llenado ≥ 60 % | LED amarillo |
| `FULL` | Llenado ≥ 85 % | LED rojo, buzzer y bloqueo de tapa (servo) |
| `FIRE` | Temperatura ≥ 50 °C | LED rojo y buzzer |

## Arquitectura

![Diagrama de arquitectura](docs/arquitectura.svg)

La documentación completa (capas, diagrama de flujo de datos, manejo de fallos y tópicos MQTT) está
en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md). Versión resumida en Mermaid:

```mermaid
flowchart LR
    subgraph Pico["Raspberry Pi Pico W (Wokwi)"]
        S["Sensores<br/>HC-SR04 · DHT22 · Pulsador"]
        M["main.py<br/>(eventos)"]
        A["Actuadores<br/>LEDs · Buzzer · Servo · LCD"]
        O[("Outbox en disco<br/>log.jsonl + cursor")]
        S --> M --> A
        M --> O
    end

    B(("Broker MQTT<br/>HiveMQ"))
    P["Puente PC<br/>mqtt_to_sqlite.py"]
    D[("SQLite<br/>smart_waste.db")]
    H["historico.py<br/>consultas"]
    T["ThingSpeak<br/>Canal + Dashboard"]
    TB["ThingSpeak<br/>TalkBack"]

    O -- "telemetry / events / ack (QoS 1)" --> B
    B --> P --> D --> H
    M -- "HTTPS /update (cada 20 s)" --> T
    TB -- "comandos (cada 10 s)" --> M
    B -. "cmd" .-> M
```

### Flujo de datos

1. Un temporizador marca cada 2 s que toca leer sensores; el pulsador de la tapa genera una
   interrupción.
2. Se evalúa el estado, se actualizan LEDs, buzzer, servo y LCD.
3. Cada lectura y evento se **guarda primero en disco** (outbox) con marca de tiempo.
4. Si hay conexión, el outbox se reenvía por MQTT en orden. Se detiene en el primer fallo para
   conservar el orden.
5. El puente de la PC se suscribe al broker y guarda en SQLite (`INSERT OR IGNORE` + `UNIQUE`
   evitan duplicados al reenviar).
6. Cada 20 s se envía la lectura a ThingSpeak; cada 10 s se consulta la cola de comandos
   (TalkBack). Cada comando ejecutado genera un `ack` y un evento que llegan a la base.

### Tópicos MQTT

Prefijo: `ds8utp/<nombre>/smartwaste/bin01/`

| Tópico | Dirección | Contenido |
|---|---|---|
| `telemetry` | Pico → PC | Lecturas periódicas (JSON) |
| `events` | Pico → PC | Cambios de estado, tapa, comandos |
| `ack` | Pico → PC | Confirmación de cada comando |
| `status` | Pico → PC | `online` / `offline` (retenido + Last Will) |
| `cmd` | PC → Pico | Comandos (texto o JSON) |

### Comandos soportados

| Comando | Efecto |
|---|---|
| `LOCK` / `UNLOCK` | Bloquea / desbloquea la tapa manualmente |
| `AUTO` | Quita el control manual (la tapa se bloquea sola al llegar a `FULL`) |
| `MUTE` / `UNMUTE` | Silencia / activa el buzzer |
| `READ` | Fuerza una lectura inmediata |
| `OUTAGE` | Simula un corte de red de 30 s (demo de resiliencia) |

## Estructura del repositorio

```
.
├── SEMESTRAL Copy/        # Código del dispositivo (se carga en Wokwi)
│   ├── main.py            # Bucle principal orientado a eventos
│   ├── config.py          # Pines, umbrales, WiFi, MQTT y claves (vacías en el repo)
│   ├── sensors.py         # HC-SR04, DHT22 y sensor de tapa (IRQ)
│   ├── actuators.py       # LEDs, buzzer, servo, LCD
│   ├── storage.py         # Outbox en disco con cursor y compactación
│   ├── mqtt_client.py     # Servicio MQTT (reconexión, Last Will, cola de comandos)
│   ├── mqtt_simple.py     # Cliente MQTT incluido (no depende de internet para instalarse)
│   ├── cloud.py           # ThingSpeak: envío y comandos TalkBack
│   ├── wifi.py            # WiFi y sincronización de hora (NTP)
│   ├── lcd_i2c.py         # Driver del LCD 16x2 I2C
│   ├── diagram.json       # Circuito de Wokwi
│   └── wokwi-project.txt
├── bridge/                # Parte que corre en la PC
│   ├── mqtt_to_sqlite.py  # Puente MQTT -> SQLite
│   ├── historico.py       # Consultas de históricos desde la terminal
│   └── thingspeak_cmd.py  # Enviar comandos al TalkBack desde la terminal
├── sql/
│   ├── schema.sql         # Esquema de la base de datos
│   └── consultas.sql      # Consultas de ejemplo
├── docs/
│   ├── ARQUITECTURA.md      # Arquitectura IoT, flujo de datos y manejo de fallos
│   ├── arquitectura.svg     # Diagrama de arquitectura (imagen)
│   └── thingspeak_setup.md  # Configuración de la plataforma Cloud
├── imagenes de evidencia/ # Capturas del circuito y del sistema funcionando
├── requirements.txt
└── README.md
```

## Requisitos

- Python 3.9 o superior en la PC.
- `pip install -r requirements.txt` (solo `paho-mqtt`; `sqlite3` viene con Python).
- Cuenta en [Wokwi](https://wokwi.com) y en [ThingSpeak](https://thingspeak.com) (gratuitas).
- El dispositivo usa módulos incluidos en MicroPython (`machine`, `network`, `dht`, `ntptime`...).
  El cliente MQTT va incluido en `mqtt_simple.py`.

## Puesta en marcha

### 1. Dispositivo (Wokwi)

1. Crea un proyecto **Raspberry Pi Pico W (MicroPython)** en Wokwi y sube los archivos de
   `SEMESTRAL Copy/` junto con `diagram.json`.
2. Edita `config.py`:
   - `TOPIC_BASE` y `MQTT_CLIENT_ID`: cambia `tunombre123` por algo único (el broker es público).
   - Claves de ThingSpeak: ver `docs/thingspeak_setup.md`. **No las subas a GitHub.**
3. Pulsa **Play**. La consola muestra la conexión WiFi, MQTT y ThingSpeak.

### 2. Puente MQTT → SQLite (PC)

```bash
pip install -r requirements.txt
python bridge/mqtt_to_sqlite.py --base ds8utp/<nombre>/smartwaste
```

`--base` es el `TOPIC_BASE` del dispositivo **sin** el `/bin01` final. Crea `smart_waste.db`
con las tablas de `sql/schema.sql` y se queda escuchando.

### 3. Consultar el historial

```bash
python bridge/historico.py ultimas -n 15
python bridge/historico.py resumen
python bridge/historico.py alertas
python bridge/historico.py comandos
python bridge/historico.py rango --desde 2026-12-01 --hasta 2026-12-02
python bridge/historico.py csv --salida lecturas.csv
```

### 4. Enviar comandos

Por **ThingSpeak TalkBack** (ver `docs/thingspeak_setup.md`):

```bash
export TS_TALKBACK_ID=<id>
export TS_TALKBACK_KEY=<clave>
python bridge/thingspeak_cmd.py lock
```

Por **MQTT** (llega casi al instante):

```bash
python -c "import paho.mqtt.publish as p; p.single('ds8utp/<nombre>/smartwaste/bin01/cmd', 'lock', hostname='broker.hivemq.com')"
```

## Cómo probar el sistema en Wokwi

- **Llenado:** haz clic en el HC-SR04 y mueve *Distance*. ~40 cm → amarillo (`WARN`);
  ~15 cm → rojo, buzzer y servo bloquea la tapa (`FULL`).
- **Incendio:** sube la temperatura del DHT22 a 50 °C o más (`FIRE`).
- **Tapa:** mantén presionado el pulsador azul (tapa abierta) y suéltalo (tapa cerrada).
- **Comandos:** envía `LOCK`, `MUTE`, etc. y observa el servo, el buzzer y la consola.
- **Corte de red:** envía `OUTAGE`; el sistema sigue guardando en disco y reenvía al volver.

## Base de datos

Tablas principales (ver `sql/schema.sql`): `readings` (telemetría), `events`, `commands` y estado
del dispositivo. Los índices por dispositivo y fecha aceleran los históricos, y las restricciones
`UNIQUE` hacen la carga idempotente. `sql/consultas.sql` contiene consultas de ejemplo.

## Seguridad

- Las claves de ThingSpeak (Write API Key y TalkBack key) **no deben subirse al repositorio**:
  `config.py` debe tener esos valores vacíos y se llenan solo en la copia local o en Wokwi.
- El broker HiveMQ público y el puerto 1883 no cifran el tráfico. Es aceptable para este
  prototipo (los datos no son sensibles); en producción se usaría TLS (puerto 8883) con usuario y
  contraseña, o un broker propio.
- La base SQLite no está cifrada. En producción se usaría cifrado (por ejemplo SQLCipher),
  permisos de archivo y respaldos periódicos.
- Los comandos entrantes se validan contra una lista fija; cualquier otro se registra como
  `unknown`.

## Evidencia de funcionamiento

Captura del sistema en ejecución en Wokwi: el circuito completo (DHT22, HC-SR04, pulsador de tapa,
LCD 16x2, LEDs, buzzer y servo) y la consola con la conexión a WiFi, la sincronización de hora
(NTP), la conexión al broker MQTT y el envío a ThingSpeak.

![Sistema iniciando en Wokwi](imagenes%20de%20evidencia/Captura%20de%20pantalla%202026-12-03%20121632.png)

Ejecución con el circuito completo y el primer envío a ThingSpeak (`ThingSpeak push: OK`):

![Circuito y consola con ThingSpeak OK](imagenes%20de%20evidencia/Captura%20de%20pantalla%202026-12-03%20121649.png)

### Dashboard de ThingSpeak

Canal `Smart Waste - bin01` con los gráficos en tiempo real de cada campo: llenado, temperatura,
humedad, distancia, estado, tapa abierta, bloqueada y silenciada.

![Dashboard de ThingSpeak, campos 1 a 6](imagenes%20de%20evidencia/Captura%20de%20pantalla%202026-12-03%20123015.png)

![Dashboard de ThingSpeak, campos 5 a 8](imagenes%20de%20evidencia/Captura%20de%20pantalla%202026-12-03%20123026.png)

## Equipo y distribución del trabajo

Proyecto final de Desarrollo de Software VIII, Universidad Tecnológica de Panamá.

| Integrante | Área | Archivos / entregables |
|---|---|---|
| **Diego Caballero** | Hardware: sensores y actuadores | `sensors.py` (HC-SR04, DHT22, sensor de tapa con IRQ), `actuators.py` (LEDs, buzzer, servo, LCD), `lcd_i2c.py`, circuito en Wokwi (`diagram.json`) |
| **Anel González** | Lógica de eventos y almacenamiento local | `main.py` (bucle orientado a eventos, estados `OK/WARN/FULL/FIRE`, ejecución de comandos), `storage.py` (outbox en disco, cursor y compactación) |
| **Enrique Lajón** | Conectividad MQTT y base de datos | `wifi.py`, `mqtt_client.py`, `mqtt_simple.py`, `bridge/mqtt_to_sqlite.py`, `sql/schema.sql`, `sql/consultas.sql`, `bridge/historico.py` |
| **Edinson Ramírez** | Nube, comandos y documentación | `cloud.py` (ThingSpeak y TalkBack), `bridge/thingspeak_cmd.py`, `docs/thingspeak_setup.md`, README, diagramas de arquitectura y flujo de datos, evidencia y pruebas de integración |

Todos participaron en las pruebas de integración y en la sustentación.
