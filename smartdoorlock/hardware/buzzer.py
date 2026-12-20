"""Buzzer: short sounds to give feedback to the person at the door."""
from time import sleep

from gpiozero import OutputDevice, PWMOutputDevice


class Buzzer:
    def __init__(self, pin: int, passive: bool = True):
        self._passive = passive
        # A passive buzzer needs a PWM signal at the note frequency,
        # an active buzzer beeps on its own when powered.
        self._device = PWMOutputDevice(pin, frequency=2000) if passive else OutputDevice(pin)

    def tone(self, frequency: float, duration: float):
        if self._passive:
            self._device.frequency = frequency
            self._device.value = 0.5
        else:
            self._device.on()
        sleep(duration)
        self._device.off()

    def beep(self, duration=0.12, times=1, frequency=2000, gap=0.08):
        for _ in range(times):
            self.tone(frequency, duration)
            sleep(gap)

    def success(self):          # rising two-note sound
        self.tone(1568, 0.1)
        self.tone(2093, 0.15)

    def error(self):            # three low beeps
        self.beep(0.1, times=3, frequency=880)

    def ring(self):             # "ding-dong" doorbell
        self.tone(1319, 0.25)
        self.tone(1047, 0.35)

    def close(self):
        self._device.off()
        self._device.close()
