-- =====================================================================
-- schema.sql - Base de datos SQLite de Smart Waste Management
-- Las restricciones UNIQUE descartan duplicados: el Pico garantiza entrega
-- "al menos una vez" (outbox + QoS 1), así que el puente usa INSERT OR IGNORE.
-- =====================================================================

-- Lecturas de sensores (telemetría)
CREATE TABLE IF NOT EXISTS readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    device      TEXT    NOT NULL,
    ts          INTEGER NOT NULL,          -- timestamp Unix (UTC) tomado en el Pico
    time_local  TEXT    NOT NULL,          -- hora local de Panamá (ISO 8601)
    fill        REAL,                      -- % de llenado
    dist        REAL,                      -- distancia ultrasónico (cm)
    temp        REAL,                      -- temperatura (°C)
    hum         REAL,                      -- humedad (%)
    state       TEXT    NOT NULL CHECK (state IN ('OK','WARN','FULL','FIRE')),
    lid_open    INTEGER NOT NULL DEFAULT 0,
    locked      INTEGER NOT NULL DEFAULT 0,
    muted       INTEGER NOT NULL DEFAULT 0,
    replay      INTEGER NOT NULL DEFAULT 0, -- 1 = reenviado desde el disco del Pico
    received_at TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (device, ts)
);
CREATE INDEX IF NOT EXISTS idx_readings_dev_ts ON readings (device, ts);
CREATE INDEX IF NOT EXISTS idx_readings_state  ON readings (state);

-- Eventos (arranque, tapa, cambios de estado, comandos)
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    device      TEXT    NOT NULL,
    ts          INTEGER NOT NULL,
    time_local  TEXT    NOT NULL,
    type        TEXT    NOT NULL,          -- boot | lid_open | lid_close | state_change | command
    detail      TEXT    NOT NULL DEFAULT '',
    replay      INTEGER NOT NULL DEFAULT 0,
    received_at TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (device, ts, type, detail)
);
CREATE INDEX IF NOT EXISTS idx_events_dev_ts ON events (device, ts);
CREATE INDEX IF NOT EXISTS idx_events_type   ON events (type);

-- Comandos ejecutados por el dispositivo (ACK)
CREATE TABLE IF NOT EXISTS commands (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    device      TEXT    NOT NULL,
    ts          INTEGER NOT NULL,
    time_local  TEXT    NOT NULL,
    cmd         TEXT    NOT NULL,
    result      TEXT    NOT NULL,          -- ok | unknown
    replay      INTEGER NOT NULL DEFAULT 0,
    received_at TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (device, ts, cmd)
);
CREATE INDEX IF NOT EXISTS idx_commands_dev_ts ON commands (device, ts);

-- Estado de conectividad (online/offline vía Last Will)
CREATE TABLE IF NOT EXISTS device_status (
    device     TEXT PRIMARY KEY,
    status     TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Vista: última lectura de cada dispositivo
CREATE VIEW IF NOT EXISTS v_last_reading AS
SELECT r.*
FROM readings r
JOIN (SELECT device, MAX(ts) AS max_ts FROM readings GROUP BY device) m
  ON m.device = r.device AND m.max_ts = r.ts;
