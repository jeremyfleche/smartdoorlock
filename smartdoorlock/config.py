"""Central configuration: GPIO pins, timings, access rules and secrets.

Every other module reads its settings from here, so the wiring or the
behaviour of the door can be changed without touching the code.
Secrets (Telegram token and chat id) are read from the .env file at the
project root, which is never committed to Git.
"""
from pathlib import Path

# --- Paths -----------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PHOTO_DIR = DATA_DIR / "photos"
DB_PATH = DATA_DIR / "smartdoorlock.db"
ENV_PATH = BASE_DIR / ".env"

# --- GPIO pins (BCM numbering, physical pin in the comment) ------------------
DOORBELL_BUTTON_PIN = 17   # pin 11 - outside "ring" button
EXIT_BUTTON_PIN = 27       # pin 13 - red button inside, opens the door
STATUS_LED_PIN = 22        # pin 15 - lit while the door is unlocked
BUZZER_PIN = 23            # pin 16
RELAY_PIN = 24             # pin 18 - relay module IN

RELAY_ACTIVE_LOW = False   # our relay module switches ON when IN is HIGH
BUZZER_IS_PASSIVE = True   # passive buzzer: needs a PWM tone

# --- I2C bus 1 (SDA = pin 3, SCL = pin 5) ------------------------------------
I2C_PORT = 1
OLED_ADDRESS = 0x3C        # PN532 NFC reader is at 0x24 on the same bus
OLED_DRIVER = "ssd1306"    # use "sh1106" if the picture is shifted

# --- Timings (seconds) -------------------------------------------------------
UNLOCK_SECONDS = 3         # keep short: 12 V solenoids heat up if held open
CARD_GONE_AFTER = 1.0      # badge counts as removed after this time unseen
MESSAGE_SECONDS = 2.5      # how long a message stays on the screen
RING_TIMEOUT = 60          # how long the owner has to answer a ring
RING_COOLDOWN = 10         # new rings are ignored during this time

# --- Access rules ------------------------------------------------------------
# Free-access and lockdown periods are stored in the database and edited in
# the dashboard (page "Schedule"). The door reloads them every few seconds.
SHARED_REFRESH = 5         # seconds between reloads of periods + heartbeat
COMMAND_MAX_AGE = 30       # dashboard "open" orders older than this are ignored

# --- Network status bar on the screen ----------------------------------------
WIFI_INTERFACE = "wlan0"
ETH_INTERFACE = "eth0"
NETWORK_REFRESH = 10       # seconds between network checks

# --- Web dashboard -----------------------------------------------------------
WEB_HOST = "0.0.0.0"       # reachable from the local network
WEB_PORT = 8000


# --- Secrets (.env) ----------------------------------------------------------
def load_env(path=ENV_PATH):
    """Read KEY=VALUE lines from the .env file into a dict."""
    env = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip("\"'")
    return env


_env = load_env()
TELEGRAM_TOKEN = _env.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = int(_env["TELEGRAM_CHAT_ID"]) if _env.get("TELEGRAM_CHAT_ID") else None
DASHBOARD_PASSWORD = _env.get("DASHBOARD_PASSWORD", "")
