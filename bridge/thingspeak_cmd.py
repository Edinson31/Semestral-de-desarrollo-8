#!/usr/bin/env python3
"""
thingspeak_cmd.py - Envía un comando al dispositivo a través de ThingSpeak TalkBack.
(No requiere instalar nada: usa solo la librería estándar.)

Las claves se leen de variables de entorno para no guardarlas en el código:
  export TS_TALKBACK_ID=123456
  export TS_TALKBACK_KEY=XXXXXXXXXXXXXXXX

Uso:
  python3 bridge/thingspeak_cmd.py lock
  python3 bridge/thingspeak_cmd.py unlock mute read
"""
import os
import sys
import urllib.parse
import urllib.request

VALID = {"lock", "unlock", "auto", "mute", "unmute", "read", "outage"}


def add_command(talkback_id, api_key, command):
    url = "https://api.thingspeak.com/talkbacks/%s/commands" % talkback_id
    body = urllib.parse.urlencode({"api_key": api_key,
                                   "command_string": command.upper()}).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=10) as r:
        return r.status, r.read().decode()


def main():
    tb_id = os.environ.get("TS_TALKBACK_ID")
    tb_key = os.environ.get("TS_TALKBACK_KEY")
    cmds = sys.argv[1:]
    if not (tb_id and tb_key):
        sys.exit("Define TS_TALKBACK_ID y TS_TALKBACK_KEY (ver docs/thingspeak_setup.md)")
    if not cmds:
        sys.exit("Uso: thingspeak_cmd.py <%s> [...]" % "|".join(sorted(VALID)))
    for c in cmds:
        if c.lower() not in VALID:
            print("Aviso: '%s' no es un comando conocido (el Pico responderá 'unknown')" % c)
        status, body = add_command(tb_id, tb_key, c)
        print("%-8s -> HTTP %s %s" % (c, status, body.strip()[:80]))


if __name__ == "__main__":
    main()
