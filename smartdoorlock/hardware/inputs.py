"""The two push buttons, wired between their GPIO and GND (internal pull-up)."""
import threading

from gpiozero import Button


class Inputs:
    """Button presses are detected in a background thread by gpiozero and stored
    as flags; the main loop reads each flag once with doorbell_pressed() / exit_pressed()."""

    def __init__(self, doorbell_pin: int, exit_pin: int, bounce_time: float = 0.05):
        self._doorbell = Button(doorbell_pin, pull_up=True, bounce_time=bounce_time)
        self._exit = Button(exit_pin, pull_up=True, bounce_time=bounce_time)
        self._doorbell_flag = threading.Event()
        self._exit_flag = threading.Event()
        self._doorbell.when_pressed = self._doorbell_flag.set
        self._exit.when_pressed = self._exit_flag.set

    @staticmethod
    def _pop(flag: threading.Event) -> bool:
        if flag.is_set():
            flag.clear()
            return True
        return False

    def doorbell_pressed(self) -> bool:
        return self._pop(self._doorbell_flag)

    def exit_pressed(self) -> bool:
        return self._pop(self._exit_flag)

    def clear(self):
        """Forget presses made while the door was busy (e.g. during an unlock)."""
        self._doorbell_flag.clear()
        self._exit_flag.clear()

    def close(self):
        self._doorbell.close()
        self._exit.close()
