"""
lcd_i2c.py - Driver mínimo para LCD 16x2 con adaptador I2C (PCF8574).
Mapeo de bits del backpack: P0=RS, P1=RW, P2=E, P3=Backlight, P4-P7=D4-D7.
"""
import time

_RS = 0x01
_E = 0x04
_BL = 0x08


class LcdI2C:
    def __init__(self, i2c, addr=0x27, cols=16, rows=2):
        self.i2c = i2c
        self.addr = addr
        self.cols = cols
        self.rows = rows
        time.sleep_ms(50)
        # Secuencia de inicialización en modo 4 bits
        for _ in range(3):
            self._write4(0x30, 0)
            time.sleep_ms(5)
        self._write4(0x20, 0)
        self._send(0x28, 0)   # 4 bits, 2 líneas
        self._send(0x0C, 0)   # Display ON, cursor OFF
        self._send(0x06, 0)   # Incremento automático
        self.clear()

    def _pulse(self, data):
        self.i2c.writeto(self.addr, bytes([data | _E | _BL]))
        time.sleep_us(1)
        self.i2c.writeto(self.addr, bytes([(data & ~_E) | _BL]))
        time.sleep_us(50)

    def _write4(self, nibble, rs):
        self._pulse((nibble & 0xF0) | rs)

    def _send(self, value, rs):
        self._write4(value & 0xF0, rs)
        self._write4((value << 4) & 0xF0, rs)

    def clear(self):
        self._send(0x01, 0)
        time.sleep_ms(2)

    def move_to(self, col, row):
        offsets = (0x00, 0x40)
        self._send(0x80 | (offsets[row] + col), 0)

    def putstr(self, text):
        for ch in text:
            self._send(ord(ch), _RS)

    def write_line(self, row, text):
        """Escribe una línea completa (rellena con espacios)."""
        self.move_to(0, row)
        self.putstr(("{:<%d}" % self.cols).format(text[:self.cols]))