"""Step 2.5 - Draw some text on the GME12864 OLED (128x64, I2C)."""
from time import sleep
from luma.core.interface.serial import i2c
from luma.core.render import canvas
from luma.oled.device import ssd1306, sh1106
import config

serial = i2c(port=config.I2C_PORT, address=config.OLED_ADDRESS)
driver = sh1106 if config.OLED_DRIVER == "sh1106" else ssd1306
device = driver(serial)

with canvas(device) as draw:
    draw.rectangle(device.bounding_box, outline="white")
    draw.text((8, 10), "BOULANGERIE", fill="white")
    draw.text((8, 30), f"Driver: {config.OLED_DRIVER}", fill="white")
    draw.text((8, 45), "OLED test OK", fill="white")

print("Text should be visible for 10 s.")
print("Shifted / noisy picture? Set OLED_DRIVER = 'sh1106' in config.py.")
sleep(10)
