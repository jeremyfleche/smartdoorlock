"""Vérifie tout le montage en une fois et affiche un résumé."""
from time import sleep, time
from gpiozero import LED, Button, OutputDevice, PWMOutputDevice
import config

resultats = {}

def etape(nom, fonction):
    print(f"\n--- {nom} ---")
    try:
        fonction()
        resultats[nom] = "OK"
    except Exception as e:
        resultats[nom] = f"ECHEC ({e})"

def test_led():
    led = LED(config.STATUS_LED_PIN)
    print("La LED doit clignoter 5 fois")
    led.blink(0.2, 0.2, n=5, background=False)
    led.close()

def test_buzzer():
    print("Le buzzer doit biper")
    if config.BUZZER_IS_PASSIVE:
        b = PWMOutputDevice(config.BUZZER_PIN, frequency=2000)
        b.value = 0.5
    else:
        b = OutputDevice(config.BUZZER_PIN)
        b.on()
    sleep(0.4)
    b.off()
    b.close()

def test_relais():
    r = OutputDevice(config.RELAY_PIN, active_high=not config.RELAY_ACTIVE_LOW,
                     initial_value=False)
    print("Le relais doit cliquer 2 fois (ON puis OFF)")
    sleep(0.5)
    r.on()
    sleep(1.5)
    r.off()
    r.close()

def test_oled():
    from luma.core.interface.serial import i2c
    from luma.core.render import canvas
    from luma.oled.device import sh1106, ssd1306
    driver = sh1106 if config.OLED_DRIVER == "sh1106" else ssd1306
    dev = driver(i2c(port=config.I2C_PORT, address=config.OLED_ADDRESS))
    dev.cleanup = lambda: None          # garder le texte affiché après le test
    with canvas(dev) as d:
        d.text((10, 25), "Montage OK !", fill="white")
    print("L'ecran doit afficher 'Montage OK !'")

def test_nfc():
    import board, busio
    from adafruit_pn532.i2c import PN532_I2C
    pn = PN532_I2C(busio.I2C(board.SCL, board.SDA), debug=False)
    _, ver, rev, _ = pn.firmware_version
    pn.SAM_configuration()
    print(f"PN532 trouve (firmware {ver}.{rev}). Approchez un badge (10 s)...")
    fin = time() + 10
    while time() < fin:
        uid = pn.read_passive_target(timeout=0.5)
        if uid:
            print(f"Badge lu : {uid.hex().upper()}")
            return
    raise RuntimeError("aucun badge lu en 10 s")

def test_boutons():
    vus = set()
    b1 = Button(config.DOORBELL_BUTTON_PIN, pull_up=True, bounce_time=0.05)
    b2 = Button(config.EXIT_BUTTON_PIN, pull_up=True, bounce_time=0.05)
    b1.when_pressed = lambda: (vus.add("sonnette"), print("Sonnette OK"))
    b2.when_pressed = lambda: (vus.add("rouge"), print("Bouton rouge OK"))
    print("Appuyez sur les DEUX boutons (15 s)...")
    fin = time() + 15
    while time() < fin and len(vus) < 2:
        sleep(0.1)
    b1.close()
    b2.close()
    if len(vus) < 2:
        raise RuntimeError(f"seulement : {', '.join(vus) or 'aucun'}")

etape("LED", test_led)
etape("Buzzer", test_buzzer)
etape("Relais", test_relais)
etape("Ecran OLED", test_oled)
etape("Lecteur NFC", test_nfc)
etape("Boutons", test_boutons)

print("\n========== RESUME ==========")
for nom, res in resultats.items():
    print(f"{nom:<12} {res}")
