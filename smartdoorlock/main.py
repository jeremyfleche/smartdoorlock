"""Smart Door Lock - main program.

Run from the project root:   python -m smartdoorlock.main

One loop, about 5 times per second:
  1. badge on the reader?      -> access.check_badge() -> open or deny
  2. doorbell pressed?         -> photo -> Telegram with Open / Deny buttons
  3. exit button pressed?      -> open from inside
  4. answers from Telegram?    -> open / deny / expire pending rings
  5. orders from the dashboard? -> open
  6. shared state: reload time periods, write heartbeat and door state
  7. refresh the idle screen

The loop never waits for the network: Telegram runs in background threads and
talks to the loop through queues.
"""
import os

os.environ.setdefault("LIBCAMERA_LOG_LEVELS", "*:ERROR")

import logging
import queue
import signal
import threading
import time
from datetime import datetime

from smartdoorlock import access, config, network
from smartdoorlock.db import Database
from smartdoorlock.hardware.buzzer import Buzzer
from smartdoorlock.hardware.camera import Camera
from smartdoorlock.hardware.display import Display
from smartdoorlock.hardware.inputs import Inputs
from smartdoorlock.hardware.lock import Lock
from smartdoorlock.hardware.nfc import NfcReader
from smartdoorlock.notifier import TelegramNotifier

log = logging.getLogger("smartdoorlock")


class SmartDoorLock:
    def __init__(self):
        self.db = Database()
        self.lock = Lock(config.RELAY_PIN, config.RELAY_ACTIVE_LOW, config.STATUS_LED_PIN)
        self.inputs = Inputs(config.DOORBELL_BUTTON_PIN, config.EXIT_BUTTON_PIN)
        self.buzzer = Buzzer(config.BUZZER_PIN, config.BUZZER_IS_PASSIVE)
        self.display = Display(config.I2C_PORT, config.OLED_ADDRESS, config.OLED_DRIVER)
        self.nfc = NfcReader()
        self.camera = Camera(config.PHOTO_DIR)
        self.notifier = TelegramNotifier(config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID)

        self.running = True
        self.current_uid = None        # badge currently on the reader
        self.last_badge_seen = 0.0
        self.last_ring = -config.RING_COOLDOWN
        self.rings_sent = queue.Queue()   # (event_id, message_id) from the sending thread
        self.pending_rings = {}           # message_id -> (event_id, deadline)
        self.screen_until = 0.0           # a temporary message is shown until then
        self.idle_screen = None           # what the idle screen currently shows
        self.free_periods = []            # time periods, reloaded from the database
        self.lockdown_periods = []
        self.last_shared_refresh = -config.SHARED_REFRESH
        self.door_state = None            # last state written for the dashboard
        self.network = None               # ("wifi", ssid) | ("ethernet", None) | ("offline", None)
        self.last_network_check = -config.NETWORK_REFRESH

    # --- Small helpers --------------------------------------------------------------
    def show_message(self, opened, line1, line2="", seconds=config.MESSAGE_SECONDS):
        self.display.show_lock(opened, line1, line2)
        self.screen_until = time.monotonic() + seconds
        self.idle_screen = None

    def open_door(self, line1, line2=""):
        self.lock.unlock(config.UNLOCK_SECONDS)
        self.show_message(True, line1, line2, seconds=config.UNLOCK_SECONDS)

    @staticmethod
    def relative(photo_path):
        """Photo path stored in the database, relative to data/."""
        return str(photo_path.relative_to(config.DATA_DIR))

    # --- 1. Badges ---------------------------------------------------------------------
    def handle_badge(self):
        uid = self.nfc.read_uid(timeout=0.2)       # also paces the loop (~5 Hz)
        now = time.monotonic()
        if uid:
            self.last_badge_seen = now
        elif self.current_uid and now - self.last_badge_seen > config.CARD_GONE_AFTER:
            self.current_uid = None                # badge removed from the reader
        if not uid or uid == self.current_uid:
            return                                 # nothing new: handle each badge once
        self.current_uid = uid

        card = self.db.find_card(uid)
        now_dt = datetime.now()
        decision = access.check_badge(card, now_dt, access.is_lockdown(now_dt, self.lockdown_periods))
        if decision.allowed:
            log.info("Access granted: %s (%s)", card["name"], uid)
            self.db.log_event("badge", "granted", uid, card["name"], detail=decision.reason)
            self.buzzer.success()
            self.open_door("Welcome", card["name"])
        else:
            name = card["name"] if card else None
            log.info("Access denied (%s): badge %s", decision.reason, uid)
            photo = self.camera.take_photo("denied")
            self.db.log_event("badge", "denied", uid, name, self.relative(photo), decision.reason)
            self.show_message(False, "Denied", decision.reason)
            self.buzzer.error()
            self.notifier.send_alert(
                photo, f"⚠️ Access denied ({decision.reason}) - badge {uid} at {datetime.now():%H:%M:%S}")
        self.last_badge_seen = time.monotonic()
        self.inputs.clear()

    # --- 2. Doorbell -------------------------------------------------------------------
    def handle_doorbell(self):
        if not self.inputs.doorbell_pressed():
            return
        now = time.monotonic()
        if now - self.last_ring < config.RING_COOLDOWN:
            log.info("Ring ignored (cooldown)")
            return
        self.last_ring = now

        if access.is_free_access(datetime.now(), self.free_periods):
            log.info("Doorbell during free access: opening")
            self.db.log_event("doorbell", "granted", detail="free access")
            self.buzzer.success()
            self.open_door("Come in", "Free access")
            return

        self.buzzer.ring()
        photo = self.camera.take_photo("ring")
        event_id = self.db.log_event("doorbell", "pending", photo=self.relative(photo))
        log.info("Doorbell rang (event %d)", event_id)
        if not self.notifier.enabled:
            self.db.update_event(event_id, "timeout", "notifications disabled")
            self.show_message(False, "No owner", "available")
            return
        self.show_message(False, "Ringing...", "Please wait", seconds=config.RING_TIMEOUT)
        threading.Thread(target=self._send_ring, args=(event_id, photo), daemon=True).start()

    def _send_ring(self, event_id, photo):
        """Runs in a background thread: sending a photo can take a few seconds."""
        caption = f"🔔 Someone is at the door ({datetime.now():%H:%M:%S})"
        message_id = self.notifier.send_photo(photo, caption, with_buttons=True)
        self.rings_sent.put((event_id, message_id))

    # --- 3. Exit button ----------------------------------------------------------------
    def handle_exit(self):
        if not self.inputs.exit_pressed() or self.lock.is_unlocked:
            return
        log.info("Exit button: opening")
        self.db.log_event("exit", "granted", detail="exit button")
        self.open_door("Goodbye")
        self.inputs.clear()

    # --- 4. Answers from Telegram ------------------------------------------------------
    def handle_notifier(self):
        # Rings that the background thread has finished sending
        while not self.rings_sent.empty():
            event_id, message_id = self.rings_sent.get_nowait()
            if message_id is None:
                self.db.update_event(event_id, "timeout", "notification failed")
                self.show_message(False, "Owner", "unreachable")
            else:
                self.pending_rings[message_id] = (event_id, time.monotonic() + config.RING_TIMEOUT)

        # Buttons pressed by the owner
        while not self.notifier.responses.empty():
            message_id, action = self.notifier.responses.get_nowait()
            pending = self.pending_rings.pop(message_id, None)
            stamp = datetime.now().strftime("%H:%M:%S")
            if pending is None:
                self.notifier.resolve(message_id, "⌛ This request has expired")
                continue
            event_id, _ = pending
            if action == "open":
                log.info("Owner opened the door (event %d)", event_id)
                self.db.update_event(event_id, "granted", "opened remotely")
                self.notifier.resolve(message_id, f"🔓 Door opened at {stamp}")
                self.buzzer.success()
                self.open_door("Welcome", "Door open")
            else:
                log.info("Owner denied access (event %d)", event_id)
                self.db.update_event(event_id, "denied", "denied remotely")
                self.notifier.resolve(message_id, f"⛔ Access denied at {stamp}")
                self.show_message(False, "Sorry", "No entry")
                self.buzzer.error()

        # Rings nobody answered in time
        now = time.monotonic()
        for message_id, (event_id, deadline) in list(self.pending_rings.items()):
            if now > deadline:
                del self.pending_rings[message_id]
                self.db.update_event(event_id, "timeout", "no answer")
                self.notifier.resolve(message_id, "⌛ No answer - request expired")
                self.show_message(False, "No answer", "Try later")

    # --- 5. Orders from the dashboard ------------------------------------------------
    def handle_commands(self):
        for action in self.db.take_commands(config.COMMAND_MAX_AGE):
            if action == "open":
                log.info("Door opened from the dashboard")
                self.db.log_event("remote", "granted", detail="dashboard")
                self.buzzer.success()
                self.open_door("Welcome", "Remote open")

    # --- 6. State shared with the dashboard -------------------------------------------
    def refresh_shared_state(self):
        state = "unlocked" if self.lock.is_unlocked else "locked"
        if state != self.door_state:
            self.db.set_status("door", state)
            self.door_state = state
        now = time.monotonic()
        if now - self.last_shared_refresh >= config.SHARED_REFRESH:
            self.last_shared_refresh = now
            self.free_periods = self.db.period_rules("free")
            self.lockdown_periods = self.db.period_rules("lockdown")
            self.db.set_status("heartbeat", "alive")      # the dashboard checks its date

    def refresh_network(self):
        """Check the network every few seconds and update the status bar."""
        now = time.monotonic()
        if now - self.last_network_check < config.NETWORK_REFRESH:
            return
        self.last_network_check = now
        current = network.status()
        if current != self.network:
            log.info("Network: %s", current[1] or current[0])
            self.network = current
            self.display.set_network(current)
            self.idle_screen = None                # redraw the idle screen with the new bar

    # --- 7. Idle screen ----------------------------------------------------------------
    def refresh_idle_screen(self):
        if time.monotonic() < self.screen_until or self.lock.is_unlocked:
            return
        now = datetime.now()
        if access.is_lockdown(now, self.lockdown_periods):
            screen = ("Lockdown", now.strftime("%H:%M"))
        elif access.is_free_access(now, self.free_periods):
            screen = ("Open", "Ring to enter")
        else:
            screen = ("Locked", now.strftime("%H:%M"))
        if screen != self.idle_screen:             # redraw only when something changes
            self.display.show_lock(False, *screen)
            self.idle_screen = screen

    # --- Main loop ---------------------------------------------------------------------
    def run(self):
        self.notifier.start()
        self.notifier.send_text("✅ Smart Door Lock started")
        log.info("Running. Ctrl+C to stop.")
        while self.running:
            self.refresh_shared_state()
            self.refresh_network()
            self.handle_badge()
            self.handle_doorbell()
            self.handle_exit()
            self.handle_notifier()
            self.handle_commands()
            self.refresh_idle_screen()

    def stop(self, *_):
        self.running = False

    def close(self):
        log.info("Stopping...")
        self.notifier.stop()
        for part in (self.lock, self.camera, self.buzzer, self.inputs, self.display, self.db):
            try:
                part.close()
            except Exception as error:          # keep closing the other parts
                log.warning("Error while closing %s: %s", type(part).__name__, error)


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    door = SmartDoorLock()
    signal.signal(signal.SIGTERM, door.stop)       # clean stop with systemd
    try:
        door.run()
    except KeyboardInterrupt:
        pass
    finally:
        door.close()


if __name__ == "__main__":
    main()
