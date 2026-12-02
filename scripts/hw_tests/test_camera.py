"""Step 2.7 - Take a photo with the Raspberry Pi Camera (B) Rev 2.0 (OV5647).

The lens focus is adjustable: turn the lens gently if the picture is blurry.
Copy test.jpg to your laptop (scp) to look at it.
"""
from time import sleep
from picamera2 import Picamera2

picam2 = Picamera2()
picam2.configure(picam2.create_still_configuration(main={"size": (1296, 972)}))
picam2.start()
sleep(2)                      # let auto-exposure settle
picam2.capture_file("test.jpg")
picam2.stop()
print("Saved test.jpg")
