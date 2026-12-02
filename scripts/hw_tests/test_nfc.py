"""Step 2.6 - Read NFC/RFID tags with the HW-147 (PN532 V3) over I2C.

The two DIP switches on the HW-147 must be set to I2C mode:
switch 1 = ON, switch 2 = OFF (power cycle the module after changing them).
"""
import board
import busio
from adafruit_pn532.i2c import PN532_I2C

i2c = busio.I2C(board.SCL, board.SDA)
pn532 = PN532_I2C(i2c, debug=False)

ic, ver, rev, support = pn532.firmware_version
print(f"Found PN532 with firmware version {ver}.{rev}")
pn532.SAM_configuration()

print("Hold a tag near the reader (Ctrl+C to quit)...")
last_uid = None
while True:
    uid = pn532.read_passive_target(timeout=0.5)
    if uid is None:
        last_uid = None
        continue
    uid_hex = uid.hex().upper()
    if uid_hex != last_uid:          # print each tag once while it stays on the reader
        print(f"Tag UID: {uid_hex}")
        last_uid = uid_hex
