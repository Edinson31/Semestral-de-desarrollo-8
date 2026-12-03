# Configuración de la plataforma Cloud: ThingSpeak

Plataforma elegida: **ThingSpeak** (MathWorks). Plan gratuito: una actualización
por canal cada 15 s como mínimo, por eso el Pico envía cada 20 s
(`TS_PUSH_S` en `config.py`). Leer datos y consultar TalkBack no consume mensajes.

## 1. Crear el canal
1. Crear cuenta en thingspeak.com (cuenta MathWorks gratuita) e iniciar sesión.
2. **Channels → My Channels → New Channel**.
3. Nombre: `Smart Waste - bin01`. Activar y nombrar los campos:

| Campo | Nombre | Contenido |
|---|---|---|
| Field 1 | Llenado (%) | Nivel de llenado |
| Field 2 | Temperatura (C) | DHT22 |
| Field 3 | Humedad (%) | DHT22 |
| Field 4 | Distancia (cm) | HC-SR04 |
| Field 5 | Estado | 0 OK, 1 WARN, 2 FULL, 3 FIRE |
| Field 6 | Tapa abierta | 0 / 1 |
| Field 7 | Bloqueada | 0 / 1 |
| Field 8 | Silenciada | 0 / 1 |

4. Guardar. En la pestaña **API Keys** copiar la **Write API Key** → `THINGSPEAK_WRITE_KEY`.

## 2. Dashboard (visualización en tiempo real)
En la vista del canal:
- Los gráficos de cada campo se crean solos y se refrescan automáticamente. Con el ícono del lápiz
  se editan título, colores y rango.
- Con **Add Widgets** agregar: un **Gauge** para el campo 1 (0–100), un **Numeric Display** para el
  campo 2 y un **Lamp Indicator** para el campo 7 (bloqueada) o el 5 (estado).
- Opcional: **Make Public** si se quiere compartir el dashboard con el profesor.

## 3. Comandos desde la nube (TalkBack)
1. **Apps → TalkBacks → New TalkBack**. Nombre: `Smart Waste commands`.
2. Anotar el **ID** (número) → `THINGSPEAK_TALKBACK_ID` y su **API Key** → `THINGSPEAK_TALKBACK_KEY`.
   (La clave del TalkBack es distinta de la del canal.)
3. Agregar comandos desde la misma pantalla del TalkBack, uno por vez:
   `LOCK`, `UNLOCK`, `AUTO`, `MUTE`, `UNMUTE`, `READ`.
4. El Pico consulta la cola cada 10 s (`TS_POLL_S`). Cada comando se ejecuta **una sola vez**:
   ThingSpeak lo saca de la cola al entregarlo.

## 4. Enviar comandos desde la terminal (macOS)
```bash
export TS_TALKBACK_ID=123456
export TS_TALKBACK_KEY=XXXXXXXXXXXXXXXX
python3 bridge/thingspeak_cmd.py lock
```
Equivalente con curl:
```bash
curl -X POST "https://api.thingspeak.com/talkbacks/$TS_TALKBACK_ID/commands" \
     -d "api_key=$TS_TALKBACK_KEY" -d "command_string=LOCK"
```

## 5. Flujo de datos hacia/desde la nube
```
Pico --(HTTPS GET /update, cada 20 s)--------> ThingSpeak canal --> Dashboard
Pico <-(HTTPS GET /talkbacks/ID/commands/execute, cada 10 s)-- TalkBack <-- usuario / script
```
Todo comando ejecutado, venga de MQTT o ThingSpeak, genera un `ack` y un evento
(`lock via thingspeak`) que quedan en el outbox y terminan en SQLite.

## Seguridad
Las claves (Write API Key y TalkBack key) **no deben subirse a GitHub**. En el repositorio
`config.py` debe tener esos valores vacíos; se llenan solo en tu copia local o en Wokwi.
