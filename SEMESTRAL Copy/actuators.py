"""
actuators.py - Módulo de actuadores.

- StatusLeds : semáforo verde / amarillo / rojo.
- Buzzer     : buzzer piezoeléctrico con PWM (beep y alarma intermitente).
- LidLock    : servomotor que bloquea la tapa.
- Display    : LCD 16x2 I2C.
"""
from machine import Pin, PWM, I2C, Timer

import config
from lcd_i2c import LcdI2C


class StatusLeds:
    def __init__(self, green, yellow, red):
        self.green = Pin(green, Pin.OUT, value=0)
        self.yellow = Pin(yellow, Pin.OUT, value=0)
        self.red = Pin(red, Pin.OUT, value=0)

    def set_state(self, state):
        """state: 'OK' | 'WARN' | 'FULL' | 'FIRE'"""
        self.green.value(state == "OK")
        self.yellow.value(state == "WARN")
        self.red.value(state in ("FULL", "FIRE"))


class Buzzer:
    def __init__(self, pin):
        self.pwm = PWM(Pin(pin))
        self.pwm.duty_u16(0)
        self._timer = Timer()
        self._alarm_on = False
        self._muted = False
        self._tone_on = False

    def tone(self, freq):
        self.pwm.freq(freq)
        self.pwm.duty_u16(32768)

    def off(self):
        self.pwm.duty_u16(0)

    def beep(self, freq=1000, ms=150):
        """Pitido corto (no bloqueante)."""
        if self._muted:
            return
        self.tone(freq)
        self._timer.init(mode=Timer.ONE_SHOT, period=ms, callback=lambda t: self.off())

    def _toggle(self, t):
        self._tone_on = not self._tone_on
        if self._tone_on:
            self.tone(2000)
        else:
            self.off()

    def alarm(self, enable):
        """Activa/desactiva alarma intermitente (respeta silencio)."""
        enable = enable and not self._muted
        if enable and not self._alarm_on:
            self._alarm_on = True
            self._timer.init(mode=Timer.PERIODIC, period=400, callback=self._toggle)
        elif not enable and self._alarm_on:
            self._alarm_on = False
            self._timer.deinit()
            self.off()

    def mute(self, muted=True):
        """Silenciar alarma (comando remoto)."""
        self._muted = muted
        if muted:
            self.alarm(False)


class LidLock:
    """Servo SG90: 0° = tapa libre, 90° = tapa bloqueada."""

    def __init__(self, pin):
        self.pwm = PWM(Pin(pin))
        self.pwm.freq(50)
        self.locked = False
        self.unlock()

    def _set_angle(self, angle):
        us = 500 + (angle / 180) * 2000           # 0.5 ms .. 2.5 ms
        self.pwm.duty_u16(int(us / 20000 * 65535))

    def lock(self):
        self._set_angle(config.SERVO_LOCKED_ANGLE)
        self.locked = True

    def unlock(self):
        self._set_angle(config.SERVO_UNLOCKED_ANGLE)
        self.locked = False


class Display:
    def __init__(self):
        i2c = I2C(config.I2C_ID, sda=Pin(config.PIN_I2C_SDA),
                  scl=Pin(config.PIN_I2C_SCL), freq=400000)
        self.lcd = LcdI2C(i2c, config.LCD_ADDR)

    def show(self, line1, line2=""):
        self.lcd.write_line(0, line1)
        self.lcd.write_line(1, line2)