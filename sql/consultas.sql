-- =====================================================================
-- consultas.sql - Consultas de históricos (ejemplos listos para usar)
-- Ejecutar:  sqlite3 smart_waste.db < sql/consultas.sql
-- =====================================================================

-- 1) Última lectura de cada contenedor
SELECT device, time_local, fill, temp, hum, state, locked FROM v_last_reading;

-- 2) Últimas 10 lecturas
SELECT time_local, fill, dist, temp, hum, state
FROM readings ORDER BY ts DESC LIMIT 10;

-- 3) Lecturas de un rango de fechas (hora local de Panamá)
SELECT time_local, fill, temp, state
FROM readings
WHERE time_local BETWEEN '2026-11-01T00:00:00' AND '2026-12-31T23:59:59'
ORDER BY ts;

-- 4) Promedio, mínimo y máximo por hora
SELECT substr(time_local, 1, 13) || ':00' AS hora,
       COUNT(*)                AS lecturas,
       ROUND(AVG(fill), 1)     AS llenado_prom,
       MAX(fill)               AS llenado_max,
       ROUND(AVG(temp), 1)     AS temp_prom,
       MAX(temp)               AS temp_max
FROM readings
GROUP BY hora
ORDER BY hora DESC;

-- 5) Tiempo en cada estado (cuántas lecturas y qué porcentaje)
SELECT state,
       COUNT(*) AS lecturas,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM readings), 1) AS porcentaje
FROM readings
GROUP BY state
ORDER BY lecturas DESC;

-- 6) Alertas: cuándo estuvo lleno o con riesgo de fuego
SELECT time_local, detail
FROM events
WHERE type = 'state_change' AND (detail LIKE '%FULL' OR detail LIKE '%FIRE')
ORDER BY ts DESC;

-- 7) Aperturas de tapa por hora
SELECT substr(time_local, 1, 13) || ':00' AS hora, COUNT(*) AS aperturas
FROM events
WHERE type = 'lid_open'
GROUP BY hora
ORDER BY hora DESC;

-- 8) Historial de comandos ejecutados
SELECT time_local, cmd, result FROM commands ORDER BY ts DESC LIMIT 20;

-- 9) Datos que llegaron tarde (reenviados tras un corte de red)
SELECT COUNT(*) AS lecturas_reenviadas FROM readings WHERE replay = 1;

-- 10) Detección de huecos: separación > 10 s entre lecturas consecutivas
SELECT time_local,
       ts - LAG(ts) OVER (PARTITION BY device ORDER BY ts) AS segundos_desde_anterior
FROM readings
ORDER BY ts DESC
LIMIT 50;

-- 11) Estado de conectividad
SELECT device, status, updated_at FROM device_status;
