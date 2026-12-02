"""Step 2.1 - Blink the status LED 5 times."""
from time import sleep
from gpiozero import LED
import config

led = LED(config.STATUS_LED_PIN)
print(f"Blinking LED on GPIO{config.STATUS_LED_PIN}...")
for _ in range(10):
    led.on()
    sleep(0.1)
    led.off()
    sleep(0.1)
print("Done. If nothing lit up, flip the LED (long leg = +, towards the GPIO).")
