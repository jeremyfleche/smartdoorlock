"""Step 2.2 - Print a message each time one of the two buttons is pressed.

Each button is wired between its GPIO and GND; the Pi's internal pull-up
resistor keeps the pin HIGH until the button pulls it LOW.
"""
from signal import pause
from gpiozero import Button
import config

doorbell = Button(config.DOORBELL_BUTTON_PIN, pull_up=True, bounce_time=0.05)
exit_btn = Button(config.EXIT_BUTTON_PIN, pull_up=True, bounce_time=0.05)

doorbell.when_pressed = lambda: print("Doorbell button pressed")
exit_btn.when_pressed = lambda: print("Red exit button pressed")

print("Press the buttons (Ctrl+C to quit)...")
pause()
