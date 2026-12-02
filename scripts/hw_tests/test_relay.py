"""Step 2.4 - Switch the relay (and the 12 V lock) on and off.

Do this test FIRST WITHOUT the 12 V supply connected: you should hear the
relay click and see its LED. Only then connect the 12 V lock circuit.
"""
from time import sleep
from gpiozero import OutputDevice
import config

relay = OutputDevice(
    config.RELAY_PIN,
    active_high=not config.RELAY_ACTIVE_LOW,
    initial_value=False,
)

print("Relay should be OFF now (lock closed). Waiting 3 s...")
sleep(3)
for i in range(3):
    print(f"[{i + 1}/3] Relay ON (unlock) for {config.UNLOCK_SECONDS} s")
    relay.on()
    sleep(config.UNLOCK_SECONDS)
    print("      Relay OFF (lock)")
    relay.off()
    sleep(2)

relay.close()
print("If ON and OFF were inverted, flip RELAY_ACTIVE_LOW in config.py.")
print("If the relay never switches OFF, see 'Relay stays on' in README.md.")
