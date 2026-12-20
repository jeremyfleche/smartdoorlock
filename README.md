# Smart Door Lock

Embedded Linux project — Team 12, University of Southern Denmark, Fall 2026
(Jérémy Flèche, Mathias Gredal, Péter András Török).

A Raspberry Pi 4 controls a door:

- **NFC badge** → access granted or denied, according to the access rules;
- **doorbell button** → a photo of the visitor is sent to the owner on Telegram,
  with **Open / Deny** buttons;
- **exit button** (inside) → opens the door;
- every event is stored in a **SQLite log** (with photos), for the dashboard and statistics;
- **free-access** and **lockdown** periods can be configured;
- a **web dashboard** (Flask) shows the door state, the access log with photos and
  statistics, manages badges and time periods, and can open the door.

## Hardware

| Component | Interface | Raspberry Pi pin |
|---|---|---|
| Doorbell button | GPIO17 | 11 |
| Exit button (red) | GPIO27 | 13 |
| Status LED (+ 330 Ω) | GPIO22 | 15 |
| Passive buzzer | GPIO23 (PWM) | 16 |
| Relay module (active-high) | GPIO24 | 18 (VCC on pin 2, 5 V) |
| OLED 128x64 (GME12864) | I2C 0x3C | SDA 3, SCL 5, 3.3 V |
| NFC reader HW-147 (PN532) | I2C 0x24 | SDA 3, SCL 5, 3.3 V |
| Camera (B) Rev 2.0 (OV5647) | CSI | CAMERA connector |
| 12 V solenoid lock | relay COM/NO + 1N4007 flyback diode | — |

## Project structure

```
smartdoorlock/
├── smartdoorlock/          # the program (Python package)
│   ├── config.py           # pins, timings, access rules, secrets from .env
│   ├── access.py           # access rules (pure logic, unit-tested)
│   ├── db.py               # SQLite: badges and access log
│   ├── notifier.py         # Telegram: photo + Open/Deny buttons
│   ├── network.py          # Wi-Fi name / Ethernet, for the screen's status bar
│   ├── main.py             # main loop
│   └── hardware/           # one driver per component
├── web/                    # dashboard: app.py (Flask), templates/, static/
├── scripts/manage_cards.py # add / list / disable badges, read the log
├── tests/                  # unit tests (no hardware needed)
├── deploy/                 # systemd service (start at boot)
└── data/                   # database and photos (created at runtime, not in Git)
```

## Installation (Raspberry Pi OS Bookworm)

```bash
sudo apt install -y i2c-tools python3-picamera2 python3-gpiozero python3-lgpio
sudo raspi-config nonint do_i2c 0
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file at the project root (never commit it):

```
TELEGRAM_TOKEN=123456789:AA...
TELEGRAM_CHAT_ID=123456789
DASHBOARD_PASSWORD=choose-a-password
```

Without the Telegram values the door still works, without notifications.
The dashboard refuses to start without a password.

## Usage

```bash
python scripts/manage_cards.py add "Alice"      # hold Alice's badge on the reader
python -m smartdoorlock.main                    # start the door
python scripts/manage_cards.py log              # last events
python -m web.app                               # dashboard: http://sdu-drone.local:8000
python -m unittest discover tests -v            # unit tests
```

The door and the dashboard are two separate programs sharing the SQLite database
(`data/smartdoorlock.db`). The dashboard never drives the hardware: to open the
door it writes a command in the `commands` table, executed by the door program
on its next loop. The door writes a heartbeat every 5 s so the dashboard knows
whether it is running.

## Start automatically at boot

```bash
sudo cp deploy/smartdoorlock.service deploy/smartdoorlock-web.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now smartdoorlock smartdoorlock-web
journalctl -u smartdoorlock -u smartdoorlock-web -f     # live logs
```
