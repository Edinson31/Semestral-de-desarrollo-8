#!/usr/bin/env python3
"""
historico.py - Consulta de históricos desde la línea de comandos.

Ejemplos:
  python bridge/historico.py ultimas -n 15
  python bridge/historico.py rango --desde 2026-11-29 --hasta 2026-11-30
  python bridge/historico.py resumen
  python bridge/historico.py alertas
  python bridge/historico.py comandos
  python bridge/historico.py csv --salida lecturas.csv
"""
import argparse
import csv
import sqlite3
import sys


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def print_table(rows, columns):
    """Imprime filas como tabla de texto alineada."""
    if not rows:
        print("(sin resultados)")
        return
    data = [[("" if r[c] is None else str(r[c])) for c in columns] for r in rows]
    widths = [max(len(c), *(len(row[i]) for row in data)) for i, c in enumerate(columns)]
    print("  ".join(c.ljust(w) for c, w in zip(columns, widths)))
    print("  ".join("-" * w for w in widths))
    for row in data:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths)))


def _bounds(desde, hasta):
    """Acepta 'YYYY-MM-DD' o 'YYYY-MM-DD HH:MM[:SS]' y lo normaliza a ISO."""
    def norm(s, end):
        s = s.strip().replace(" ", "T")
        if len(s) == 10:
            return s + ("T23:59:59" if end else "T00:00:00")
        if len(s) == 16:
            return s + (":59" if end else ":00")
        return s
    return norm(desde, False), norm(hasta, True)


def cmd_ultimas(db, a):
    q = "SELECT time_local, device, fill, dist, temp, hum, state, locked FROM readings"
    p = []
    if a.device:
        q += " WHERE device = ?"
        p.append(a.device)
    q += " ORDER BY ts DESC LIMIT ?"
    p.append(a.n)
    print_table(db.execute(q, p).fetchall(),
                ["time_local", "device", "fill", "dist", "temp", "hum", "state", "locked"])


def cmd_rango(db, a):
    d, h = _bounds(a.desde, a.hasta)
    rows = db.execute(
        """SELECT time_local, device, fill, temp, hum, state FROM readings
           WHERE time_local BETWEEN ? AND ? ORDER BY ts""", (d, h)).fetchall()
    print("Rango:", d, "->", h, "|", len(rows), "lecturas")
    print_table(rows, ["time_local", "device", "fill", "temp", "hum", "state"])


def cmd_resumen(db, a):
    print_table(db.execute(
        """SELECT device, COUNT(*) AS lecturas,
                  ROUND(AVG(fill),1) AS llenado_prom, MAX(fill) AS llenado_max,
                  ROUND(AVG(temp),1) AS temp_prom, MAX(temp) AS temp_max,
                  MIN(time_local) AS desde, MAX(time_local) AS hasta
           FROM readings GROUP BY device""").fetchall(),
        ["device", "lecturas", "llenado_prom", "llenado_max",
         "temp_prom", "temp_max", "desde", "hasta"])
    print()
    print_table(db.execute(
        """SELECT state, COUNT(*) AS lecturas,
                  ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM readings), 1) AS pct
           FROM readings GROUP BY state ORDER BY lecturas DESC""").fetchall(),
        ["state", "lecturas", "pct"])


def cmd_alertas(db, a):
    print_table(db.execute(
        """SELECT time_local, device, detail FROM events
           WHERE type = 'state_change' AND (detail LIKE '%FULL' OR detail LIKE '%FIRE')
           ORDER BY ts DESC LIMIT ?""", (a.n,)).fetchall(),
        ["time_local", "device", "detail"])


def cmd_comandos(db, a):
    print_table(db.execute(
        "SELECT time_local, device, cmd, result FROM commands ORDER BY ts DESC LIMIT ?",
        (a.n,)).fetchall(), ["time_local", "device", "cmd", "result"])


def cmd_csv(db, a):
    rows = db.execute("SELECT * FROM readings ORDER BY ts").fetchall()
    with open(a.salida, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(rows[0].keys() if rows else [])
        w.writerows([tuple(r) for r in rows])
    print("Exportadas", len(rows), "lecturas a", a.salida)


def main():
    ap = argparse.ArgumentParser(description="Históricos Smart Waste")
    ap.add_argument("--db", default="smart_waste.db")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ultimas");  s.add_argument("-n", type=int, default=10)
    s.add_argument("--device");     s.set_defaults(f=cmd_ultimas)
    s = sub.add_parser("rango");    s.add_argument("--desde", required=True)
    s.add_argument("--hasta", required=True); s.set_defaults(f=cmd_rango)
    s = sub.add_parser("resumen");  s.set_defaults(f=cmd_resumen)
    s = sub.add_parser("alertas");  s.add_argument("-n", type=int, default=20)
    s.set_defaults(f=cmd_alertas)
    s = sub.add_parser("comandos"); s.add_argument("-n", type=int, default=20)
    s.set_defaults(f=cmd_comandos)
    s = sub.add_parser("csv");      s.add_argument("--salida", default="lecturas.csv")
    s.set_defaults(f=cmd_csv)

    a = ap.parse_args()
    a.f(connect(a.db), a)


if __name__ == "__main__":
    sys.exit(main())
