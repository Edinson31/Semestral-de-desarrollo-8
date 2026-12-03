
"""
storage.py - Almacenamiento local resiliente (Outbox) para el Pico.

Idea: TODO registro (telemetría, eventos, acks) se escribe primero en una
bitácora local JSON Lines con su timestamp. Luego un "cursor" recuerda hasta
qué byte ya fue confirmado por el broker. Si no hay conexión, los registros
quedan guardados y se reenvían en orden al reconectar.

Garantías:
  * Escritura append-only: un corte de energía solo puede dañar la última línea.
  * Al arrancar se repara una línea incompleta.
  * El cursor se guarda de forma atómica (archivo temporal + rename).
  * Entrega "al menos una vez": tras un reinicio puede haber duplicados, que
    el puente SQLite descarta con restricciones UNIQUE.
  * Si el archivo crece demasiado, se compacta y, si hace falta, se descartan
    los registros pendientes más antiguos.

Formato de cada línea:  {"k": "<telemetry|events|ack>", "d": {...}}
"""
import os
import json

import config


class Storage:
    def __init__(self, log_file=config.LOG_FILE, cursor_file=config.CURSOR_FILE,
                 max_bytes=config.LOG_MAX_BYTES):
        self.log_file = log_file
        self.cursor_file = cursor_file
        self.max_bytes = max_bytes
        self.dropped_total = 0
        self.cursor = self._load_cursor()
        self.size = self._stat_size()
        self._repair()
        if self.cursor > self.size:      # bitácora reemplazada: reenviar todo
            self.cursor = 0

    # ---------- utilidades internas ----------
    def _stat_size(self):
        try:
            return os.stat(self.log_file)[6]
        except OSError:
            return 0

    def _load_cursor(self):
        try:
            with open(self.cursor_file) as f:
                return int(json.loads(f.read())["off"])
        except (OSError, ValueError, KeyError):
            return 0

    def _replace(self, tmp, final):
        """Renombra tmp -> final (reemplazando si ya existe)."""
        try:
            os.rename(tmp, final)
        except OSError:
            try:
                os.remove(final)
            except OSError:
                pass
            os.rename(tmp, final)

    def _save_cursor(self):
        """Guardado atómico del cursor."""
        tmp = self.cursor_file + ".tmp"
        with open(tmp, "w") as f:
            f.write(json.dumps({"off": self.cursor}))
        self._replace(tmp, self.cursor_file)

    def _repair(self):
        """Si el último registro quedó a medias (sin \\n), lo termina."""
        if self.size == 0:
            return
        with open(self.log_file, "rb") as f:
            f.seek(self.size - 1)
            last = f.read(1)
        if last != b"\n":
            with open(self.log_file, "ab") as f:
                f.write(b"\n")
            self.size = self._stat_size()

    def _compact(self):
        """Elimina lo ya enviado; si lo pendiente sigue siendo enorme,
        descarta primero los registros pendientes más antiguos."""
        limit = self.max_bytes // 2
        remaining = self.size - self.cursor
        tmp = self.log_file + ".tmp"
        dropped = 0
        with open(self.log_file, "rb") as src, open(tmp, "wb") as dst:
            src.seek(self.cursor)
            while remaining > limit:
                line = src.readline()
                if not line:
                    break
                remaining -= len(line)
                dropped += 1
            while True:
                line = src.readline()
                if not line:
                    break
                dst.write(line)
        # Primero el cursor a 0 y luego el rename: un corte en medio solo
        # provoca reenvío (duplicados), nunca pérdida.
        self.cursor = 0
        self._save_cursor()
        self._replace(tmp, self.log_file)
        self.size = self._stat_size()
        self.dropped_total += dropped
        if dropped:
            print("Storage: descartados", dropped, "registros antiguos")

    # ---------- API pública ----------
    def append(self, kind, data):
        """Guarda un registro (siempre, haya o no conexión)."""
        line = json.dumps({"k": kind, "d": data}) + "\n"
        try:
            with open(self.log_file, "ab") as f:
                f.write(line.encode())
            self.size = self._stat_size()
            if self.size > self.max_bytes:
                self._compact()
        except OSError as e:
            print("Storage: error de escritura:", e)

    def pending(self):
        """Bytes aún sin confirmar por el broker."""
        return max(0, self.size - self.cursor)

    def flush(self, send, max_n=config.FLUSH_BATCH):
        """
        Reenvía hasta max_n registros pendientes en orden.
        send(kind, data) -> True si el broker lo aceptó.
        Se detiene en el primer fallo para conservar el orden.
        """
        if self.cursor >= self.size:
            return 0
        sent = 0
        try:
            with open(self.log_file, "rb") as f:
                f.seek(self.cursor)
                while sent < max_n:
                    line = f.readline()
                    if not line or not line.endswith(b"\n"):
                        break
                    try:
                        rec = json.loads(line.decode())
                        kind, data = rec["k"], rec["d"]
                    except (ValueError, KeyError):
                        self.cursor += len(line)      # línea corrupta: saltar
                        continue
                    if not send(kind, data):
                        break
                    self.cursor += len(line)
                    sent += 1
        except OSError as e:
            print("Storage: error de lectura:", e)
        if sent:
            self._save_cursor()
        return sent