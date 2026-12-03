"""
mqtt_simple.py - Cliente MQTT 3.1.1 mínimo, incluido en el proyecto.

Existe para NO depender de 'mip.install' (que descarga de internet al arrancar
y se puede colgar). Implementa lo necesario: CONNECT (con usuario y Last Will),
PUBLISH QoS 0/1, SUBSCRIBE, recepción de mensajes y PING automático.

API compatible con umqtt.simple:
    c = MQTTClient(client_id, server, port=1883, user=None, password=None, keepalive=0)
    c.set_callback(f)                 # f(topic_bytes, msg_bytes)
    c.set_last_will(topic, msg, retain=False, qos=0)
    c.connect(); c.subscribe(topic); c.publish(topic, msg, retain=False, qos=0)
    c.check_msg()                     # no bloqueante
    c.disconnect()
"""
import socket
import struct
import time


class MQTTException(Exception):
    pass


def _b(x):
    return x.encode() if isinstance(x, str) else x


def _s(x):
    """Cadena MQTT: 2 bytes de longitud + contenido."""
    x = _b(x)
    return struct.pack("!H", len(x)) + x


def _enc_len(n):
    """Codifica la 'remaining length' del encabezado MQTT."""
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            b |= 0x80
        out.append(b)
        if not n:
            return bytes(out)


class MQTTClient:
    def __init__(self, client_id, server, port=1883, user=None, password=None,
                 keepalive=0, timeout=10):
        self.client_id = client_id
        self.server = server
        self.port = port
        self.user = user
        self.password = password
        self.keepalive = keepalive
        self.timeout = timeout
        self.sock = None
        self.cb = None
        self.pid = 0
        self._acked = None
        self._suback = None
        self._suback_rc = None
        self._last_tx = 0
        self.lw_topic = None
        self.lw_msg = None
        self.lw_qos = 0
        self.lw_retain = False

    # ---------- configuración ----------
    def set_callback(self, f):
        self.cb = f

    def set_last_will(self, topic, msg, retain=False, qos=0):
        self.lw_topic = topic
        self.lw_msg = msg
        self.lw_qos = qos
        self.lw_retain = retain

    # ---------- E/S de bajo nivel ----------
    def _write(self, data):
        self.sock.write(data)
        self._last_tx = time.ticks_ms()

    def _read(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.read(n - len(buf))
            if chunk is None:
                raise OSError(110)        # timeout
            if not chunk:
                raise OSError(104)        # conexión cerrada
            buf += chunk
        return buf

    def _recv_len(self):
        n = 0
        shift = 0
        while True:
            b = self._read(1)[0]
            n |= (b & 0x7F) << shift
            if not b & 0x80:
                return n
            shift += 7

    def _next_pid(self):
        self.pid = self.pid % 65535 + 1
        return self.pid

    # ---------- conexión ----------
    def connect(self, clean_session=True):
        addr = socket.getaddrinfo(self.server, self.port)[0][-1]
        self.sock = socket.socket()
        try:
            self.sock.settimeout(self.timeout)
            self.sock.connect(addr)
            flags = 0x02 if clean_session else 0x00
            payload = _s(self.client_id)
            if self.lw_topic:
                flags |= 0x04 | (self.lw_qos << 3) | (0x20 if self.lw_retain else 0)
                payload += _s(self.lw_topic) + _s(self.lw_msg)
            if self.user is not None:
                flags |= 0x80
                payload += _s(self.user)
                if self.password is not None:
                    flags |= 0x40
                    payload += _s(self.password)
            body = b"\x00\x04MQTT\x04" + bytes([flags]) \
                + struct.pack("!H", self.keepalive) + payload
            self._write(b"\x10" + _enc_len(len(body)) + body)
            resp = self._read(4)
            if resp[0] != 0x20 or resp[1] != 2:
                raise MQTTException("CONNACK inválido")
            if resp[3] != 0:
                raise MQTTException("Conexión rechazada, código %d" % resp[3])
            return resp[2] & 1
        except Exception:
            self.close()
            raise

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def disconnect(self):
        try:
            self._write(b"\xe0\x00")
        except Exception:
            pass
        self.close()

    def ping(self):
        self._write(b"\xc0\x00")

    # ---------- publicar / suscribir ----------
    def publish(self, topic, msg, retain=False, qos=0):
        body = _s(topic)
        pid = None
        if qos:
            pid = self._next_pid()
            body += struct.pack("!H", pid)
        body += _b(msg)
        hdr = 0x30 | (qos << 1) | (1 if retain else 0)
        self._acked = None
        self._write(bytes([hdr]) + _enc_len(len(body)) + body)
        if qos == 1:
            while self._acked != pid:     # espera el PUBACK (con timeout del socket)
                self.wait_msg()

    def subscribe(self, topic, qos=0):
        pid = self._next_pid()
        body = struct.pack("!H", pid) + _s(topic) + bytes([qos])
        self._suback = None
        self._write(b"\x82" + _enc_len(len(body)) + body)
        while self._suback != pid:
            self.wait_msg()
        if self._suback_rc == 0x80:
            raise MQTTException("Suscripción rechazada")

    # ---------- recepción ----------
    def _process(self, op):
        """Procesa un paquete cuyo primer byte (op) ya se leyó."""
        kind = op & 0xF0
        size = self._recv_len()
        data = self._read(size) if size else b""
        if kind == 0x30:                                   # PUBLISH
            tlen = (data[0] << 8) | data[1]
            topic = data[2:2 + tlen]
            i = 2 + tlen
            qos = (op >> 1) & 3
            pid = 0
            if qos:
                pid = (data[i] << 8) | data[i + 1]
                i += 2
            if qos == 1:
                self._write(b"\x40\x02" + struct.pack("!H", pid))
            if self.cb:
                self.cb(topic, data[i:])
        elif kind == 0x40:                                 # PUBACK
            self._acked = (data[0] << 8) | data[1]
        elif kind == 0x90:                                 # SUBACK
            self._suback = (data[0] << 8) | data[1]
            self._suback_rc = data[2]
        # 0xD0 (PINGRESP) y otros: ya consumidos, nada que hacer
        return op

    def wait_msg(self):
        """Espera (con el timeout del socket) un paquete y lo procesa."""
        first = self.sock.read(1)
        if first is None:
            raise OSError(110)
        if not first:
            raise OSError(104)
        return self._process(first[0])

    def check_msg(self):
        """Revisa si hay un mensaje pendiente SIN bloquear. Envía PING si hace falta."""
        self.sock.setblocking(False)
        try:
            first = self.sock.read(1)
        finally:
            self.sock.settimeout(self.timeout)
        if first is None:
            if self.keepalive and time.ticks_diff(
                    time.ticks_ms(), self._last_tx) > self.keepalive * 500:
                self.ping()
            return None
        if not first:
            raise OSError(104)
        return self._process(first[0])