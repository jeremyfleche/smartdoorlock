"""Telegram notifications: send the visitor's photo to the owner and receive
his answer ("Open" / "Deny") from the buttons under the photo.

The Pi only makes outgoing HTTPS requests (long polling), so it works behind
any network (home Wi-Fi, phone hotspot, shared laptop connection) without
opening a port. Network problems never stop the door: every call is guarded.
"""
import json
import logging
import queue
import threading

import requests

log = logging.getLogger(__name__)

BUTTONS = {"inline_keyboard": [[
    {"text": "🔓 Open", "callback_data": "open"},
    {"text": "⛔ Deny", "callback_data": "deny"},
]]}


class TelegramNotifier:
    def __init__(self, token: str, chat_id: int):
        self.enabled = bool(token and chat_id)
        self._api = f"https://api.telegram.org/bot{token}/"
        self._chat_id = chat_id
        self.responses = queue.Queue()       # (message_id, "open" | "deny") read by main.py
        self._stop = threading.Event()
        self._offset = None

    # --- Low-level API calls --------------------------------------------------
    def _call(self, method: str, timeout: float = 15, **kwargs):
        reply = requests.post(self._api + method, timeout=timeout, **kwargs).json()
        if not reply.get("ok"):
            raise RuntimeError(f"{method}: {reply.get('description')}")
        return reply["result"]

    def _safe_call(self, method: str, **kwargs):
        """Like _call, but logs errors instead of raising them."""
        if not self.enabled:
            return None
        try:
            return self._call(method, **kwargs)
        except (requests.RequestException, RuntimeError, ValueError) as error:
            log.warning("Telegram %s failed: %s", method, error)
            return None

    @staticmethod
    def _in_background(function, *args, **kwargs):
        threading.Thread(target=function, args=args, kwargs=kwargs, daemon=True).start()

    # --- Public API -------------------------------------------------------------
    def start(self):
        """Start listening for button presses in a background thread."""
        if not self.enabled:
            log.warning("Telegram disabled: TELEGRAM_TOKEN / TELEGRAM_CHAT_ID missing in .env")
            return
        old = self._safe_call("getUpdates", data={"offset": -1, "timeout": 0})
        if old:                                   # ignore clicks made before startup
            self._offset = old[-1]["update_id"] + 1
        threading.Thread(target=self._poll, daemon=True, name="telegram").start()

    def stop(self):
        self._stop.set()

    def send_text(self, text: str):
        """Fire and forget: does not block the caller."""
        self._in_background(self._safe_call, "sendMessage",
                            data={"chat_id": self._chat_id, "text": text})

    def send_photo(self, photo_path, caption: str, with_buttons: bool = False):
        """Blocking call. Returns the Telegram message id, or None on failure."""
        if not self.enabled:
            return None
        data = {"chat_id": self._chat_id, "caption": caption}
        if with_buttons:
            data["reply_markup"] = json.dumps(BUTTONS)
        with open(photo_path, "rb") as photo:
            message = self._safe_call("sendPhoto", timeout=20, data=data, files={"photo": photo})
        return message["message_id"] if message else None

    def send_alert(self, photo_path, caption: str):
        """Photo without buttons, sent in the background."""
        self._in_background(self.send_photo, photo_path, caption)

    def resolve(self, message_id: int, text: str):
        """Replace the caption of a ring message; this also removes its buttons."""
        self._in_background(self._safe_call, "editMessageCaption",
                            data={"chat_id": self._chat_id, "message_id": message_id,
                                  "caption": text})

    # --- Background thread --------------------------------------------------------
    def _poll(self):
        while not self._stop.is_set():
            try:
                updates = self._call("getUpdates", timeout=35, data={
                    "offset": self._offset, "timeout": 25,
                    "allowed_updates": json.dumps(["callback_query"])})
            except (requests.RequestException, RuntimeError, ValueError) as error:
                log.warning("Telegram polling error: %s (retrying in 5 s)", error)
                self._stop.wait(5)
                continue
            for update in updates:
                self._offset = update["update_id"] + 1
                click = update.get("callback_query")
                if not click:
                    continue
                message = click.get("message") or {}
                # Security: only the owner's chat may open the door.
                if message.get("chat", {}).get("id") != self._chat_id:
                    log.warning("Ignored a button press from another chat")
                    continue
                self._safe_call("answerCallbackQuery", data={"callback_query_id": click["id"]})
                self.responses.put((message["message_id"], click.get("data")))
