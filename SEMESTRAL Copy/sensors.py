
"""
sensors.py - Módulo de sensores.

- UltrasonicSensor : HC-SR04, calcula distancia y % de llenado.
- TempHumiditySensor: DHT22.
- LidSensor        : pulsador con interrupción de hardware (IRQ) + antirrebote.
"""
import time
import dht
import micropython
from machine import Pin, time_pulse_us

import config


class UltrasonicSensor:
    """Sensor HC-SR04. Mide el nivel de llenado del contenedor."""

    def __init__(self, trig_pin, echo_pin, height_cm=config.CONTAINER_HEIGHT_CM):
        self.trig = Pin(trig_pin, Pin.OUT, value=0)
        self.echo = Pin(echo_pin, Pin.IN)
        self.height_cm = height_cm

    def distance_cm(self):
        """Devuelve la distancia en cm, o None si no hubo eco."""
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        duration = time_pulse_us(self.echo, 1, 30000)  # timeout 30 ms
        if duration < 0:
            return None
        return duration * 0.0343 / 2

    def fill_percent(self):
        """Devuelve (porcentaje_llenado, distancia_cm) o (None, None)."""
        d = self.distance_cm()
        if d is None:
            return None, None
        pct = (self.height_cm - d) / self.height_cm * 100
        pct = max(0, min(100, pct))
        return round(pct, 1), round(d, 1)


class TempHumiditySensor:
    """Sensor DHT22 (temperatura y humedad)."""

    def __init__(self, pin):
        self.sensor = dht.DHT22(Pin(pin))

    def read(self):
        """Devuelve (temperatura_C, humedad_%) o (None, None) si falla."""
        try:
            self.sensor.measure()
            return self.sensor.temperature(), self.sensor.humidity()
        except OSError:
            return None, None


class LidSensor:
    """
    Detecta apertura/cierre de la tapa con interrupción de hardware.
    El ISR hace lo mínimo (antirrebote) y delega el trabajo real al
    planificador con micropython.schedule().
    """

    def __init__(self, pin, on_change=None, debounce_ms=config.DEBOUNCE_MS):
        self.pin = Pin(pin, Pin.IN, Pin.PULL_UP)
        self.on_change = on_change
        self.debounce_ms = debounce_ms
        self._last_ms = 0
        self.pin.irq(trigger=Pin.IRQ_FALLING | Pin.IRQ_RISING, handler=self._isr)

    @property
    def is_open(self):
        """Pulsador presionado (nivel bajo) = tapa abierta."""
        return self.pin.value() == 0

    def _isr(self, pin):
        now = time.ticks_ms()
        if time.ticks_diff(now, self._last_ms) < self.debounce_ms:
            return
        self._last_ms = now
        if self.on_change:
            try:
                micropython.schedule(self._dispatch, 0)
            except RuntimeError:
                pass  # cola llena: se ignora el evento

    def _dispatch(self, _):
        self.on_change(self.is_open)
