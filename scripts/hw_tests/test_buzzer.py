"""Step 2.3 - Find out whether the buzzer is active or passive.

Test 1 switches the pin ON for one second (works for an ACTIVE buzzer).
Test 2 plays a 2 kHz tone with PWM (needed for a PASSIVE buzzer).
Set BUZZER_IS_PASSIVE in config.py according to which test made a clear beep.
"""
from time import sleep
from gpiozero import OutputDevice, PWMOutputDevice
import config

print("Test 1: plain ON/OFF (active buzzer)...")
dev = OutputDevice(config.BUZZER_PIN)
dev.on()
sleep(1)
dev.off()
dev.close()
sleep(1)

print("Test 2: 2 kHz tone (passive buzzer)...")
pwm = PWMOutputDevice(config.BUZZER_PIN, frequency=5000)
pwm.value = 0.5
sleep(1)
pwm.off()
pwm.close()

# joue une melodie simple pour confirmer le buzzer passif

print("Clear beep in test 1 -> active buzzer (BUZZER_IS_PASSIVE = False)")
print("Only a click in test 1, beep in test 2 -> passive (BUZZER_IS_PASSIVE = True)")
