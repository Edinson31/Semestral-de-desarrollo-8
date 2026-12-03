# Arquitectura IoT y flujo de datos — Smart Waste Management

## Capas del sistema

| Capa | Componentes | Tecnología |
|---|---|---|
| Percepción | HC-SR04 (nivel de llenado), DHT22 (temperatura y humedad), pulsador (sensor de tapa) | GPIO, `dht`, interrupciones (IRQ) |
| Actuación | 3 LEDs, buzzer, servomotor (bloqueo de tapa), LCD 16x2 | GPIO, PWM, I2C |
| Procesamiento local | `main.py` orientado a eventos, outbox en disco (`log.jsonl` + cursor) | MicroPython (Raspberry Pi Pico W) |
| Conectividad | WiFi, MQTT (QoS 1, Last Will), HTTPS | `network`, `mqtt_simple.py`, `urequests` |
| Mensajería | Broker público HiveMQ | MQTT 3.1.1, puerto 1883 |
| Persistencia | Base SQLite en la PC | `sqlite3`, `paho-mqtt` |
| Nube | ThingSpeak: canal, dashboard y TalkBack | REST (`/update`) y cola de comandos |

> SQLite no corre dentro del Pico: el dispositivo publica por MQTT y un puente en la PC guarda los
> datos en la base.

## Diagrama de arquitectura

![Diagrama de arquitectura](arquitectura.svg)

El mismo diagrama en Mermaid (GitHub lo dibuja automáticamente):

```mermaid
flowchart LR
    subgraph Pico["Raspberry Pi Pico W (Wokwi)"]
        S["Sensores<br/>HC-SR04, DHT22, pulsador"]
        M["main.py<br/>Eventos + cola en disco"]
        A["Actuadores<br/>LEDs, buzzer, servo, LCD"]
        S --> M --> A
    end

    B(("Broker MQTT<br/>HiveMQ, QoS 1"))
    T["ThingSpeak<br/>Dashboard y TalkBack"]

    subgraph PC["PC"]
        P["Puente<br/>mqtt_to_sqlite.py"]
        D[("SQLite<br/>smart_waste.db")]
        H["historico.py<br/>Consultas por terminal"]
        P --> D --> H
    end

    M <--> B
    M <--> T
    B --> P
```

## Diagrama de flujo de datos

```mermaid
sequenceDiagram
    participant S as Sensores
    participant E as Pico (main.py)
    participant O as Outbox (disco)
    participant B as Broker MQTT
    participant P as Puente (PC)
    participant D as SQLite
    participant T as ThingSpeak

    loop cada 2 s
        S->>E: llenado, temperatura, humedad
        E->>E: evaluar estado (OK, WARN, FULL, FIRE)
        E->>E: actualizar LEDs, buzzer, servo y LCD
        E->>O: guardar lectura con marca de tiempo
    end
    O->>B: reenviar pendientes en orden (QoS 1)
    B->>P: telemetry / events / ack
    P->>D: INSERT OR IGNORE
    loop cada 20 s
        E->>T: GET /update (campos 1 a 8)
    end
    loop cada 10 s
        E->>T: consultar cola TalkBack
        T-->>E: comando (LOCK, UNLOCK, AUTO, MUTE...)
        E->>E: ejecutar el comando
        E->>O: guardar evento y ack
    end
```

## Comportamiento ante fallos

```mermaid
flowchart TD
    L["Nueva lectura o evento"] --> G["Guardar en disco con marca de tiempo"]
    G --> C{"Hay conexión MQTT?"}
    C -- "Sí" --> F["Reenviar pendientes en orden"]
    F --> K{"El broker confirma (QoS 1)?"}
    K -- "Sí" --> V["Avanzar el cursor"]
    K -- "No" --> R["Detener y conservar el orden"]
    C -- "No" --> R
    R --> Q["Reintentar cuando vuelva la red"]
    Q --> C
```

- Si se cae la red, no se pierde ningún dato: se acumula en el outbox y se reenvía al volver.
- El archivo de cola tiene un tamaño máximo y se compacta solo para no llenar la memoria del Pico.
- La base usa `INSERT OR IGNORE` y restricciones `UNIQUE`, así que un mensaje reenviado no se duplica.
- El comando `OUTAGE` simula un corte de 30 s para demostrar este comportamiento.

## Tópicos MQTT

Prefijo: `ds8utp/<nombre>/smartwaste/bin01/`

| Tópico | Dirección | Contenido |
|---|---|---|
| `telemetry` | Pico → PC | Lecturas periódicas (JSON) |
| `events` | Pico → PC | Cambios de estado, tapa abierta/cerrada, comandos |
| `ack` | Pico → PC | Confirmación de cada comando ejecutado |
| `status` | Pico → PC | `online` / `offline` (retenido + Last Will) |
| `cmd` | PC → Pico | Comandos (texto o JSON) |

## Eventos internos

| Evento | Origen | Reacción |
|---|---|---|
| Temporizador (2 s) | `Timer` periódico | Marca que toca leer sensores; el bucle principal lo atiende |
| Cambio de tapa | IRQ del pulsador | Pitido, evento `lid_open` / `lid_close` |
| Comando remoto | MQTT o TalkBack | Se encola y se ejecuta desde el bucle; genera evento y `ack` |
| Cambio de estado | Evaluación de la lectura | Evento `state_change`, actualiza LEDs, buzzer y servo |
