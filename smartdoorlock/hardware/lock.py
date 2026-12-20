"""Solenoid lock driven by the relay module, plus the status LED."""
import threading

from gpiozero import LED, OutputDevice


class Lock:
    """unlock() returns immediately: a timer locks the door again afterwards,
    so the main loop keeps reading badges and buttons while the door is open."""

    def __init__(self, relay_pin: int, active_low: bool = False, led_pin: int = None):
        self._relay = OutputDevice(relay_pin, active_high=not active_low, initial_value=False)
        self._led = LED(led_pin) if led_pin is not None else None
        self._timer = None
        self._mutex = threading.Lock()      # unlock() and the timer run in different threads

    def unlock(self, seconds: float):
        with self._mutex:
            if self._timer:
                self._timer.cancel()
            self._relay.on()
            if self._led:
                self._led.on()
            self._timer = threading.Timer(seconds, self.lock)
            self._timer.daemon = True
            self._timer.start()

    def lock(self):
        with self._mutex:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            self._relay.off()
            if self._led:
                self._led.off()

    @property
    def is_unlocked(self) -> bool:
        return bool(self._relay.value)

    def close(self):
        self.lock()
        self._relay.close()
        if self._led:
            self._led.close()
