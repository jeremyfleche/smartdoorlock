"""128x64 OLED screen (GME12864, SSD1306/SH1106) on the I2C bus.

Layout:
  y 0-11   status bar: network icon + Wi-Fi name
  y 13-63  content: padlock on the left, two lines of text on the right
"""
import os
import threading

from PIL import ImageFont
from luma.core.interface.serial import i2c
from luma.core.render import canvas
from luma.oled.device import sh1106, ssd1306

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_PATH_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BAR_HEIGHT = 12


def _font(size: int, path: str = FONT_PATH):
    if os.path.exists(path):
        return ImageFont.truetype(path, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                       # old Pillow
        return ImageFont.load_default()


# --- Small drawings -------------------------------------------------------------
def _draw_wifi_icon(draw, x: int, y: int):
    """Wi-Fi symbol (dot + 2 arcs) about 11x9 pixels, top-left corner at (x, y)."""
    cx, cy = x + 5, y + 9
    for radius in (4, 7):
        draw.arc((cx - radius, cy - radius, cx + radius, cy + radius), 225, 315, fill="white")
    draw.rectangle((cx - 1, cy - 2, cx, cy - 1), fill="white")


def _draw_ethernet_icon(draw, x: int, y: int):
    """Network plug: a box with three pins."""
    draw.rectangle((x + 1, y + 2, x + 9, y + 9), outline="white")
    for pin_x in (x + 3, x + 5, x + 7):
        draw.line((pin_x, y + 4, pin_x, y + 6), fill="white")


def _draw_offline_icon(draw, x: int, y: int):
    """Small cross."""
    draw.line((x + 2, y + 2, x + 9, y + 9), fill="white", width=2)
    draw.line((x + 9, y + 2, x + 2, y + 9), fill="white", width=2)


def _draw_padlock(draw, opened: bool, cx: int = 22):
    """Padlock in the content area; the shackle rises when open."""
    top = 14 if opened else 20
    draw.arc((cx - 10, top, cx + 10, top + 20), 180, 360, fill="white", width=3)
    draw.line((cx - 10, top + 10, cx - 10, 36), fill="white", width=3)
    draw.line((cx + 10, top + 10, cx + 10, 29 if opened else 36), fill="white", width=3)
    draw.rectangle((cx - 15, 36, cx + 15, 62), fill="white")
    draw.ellipse((cx - 3, 43, cx + 3, 49), fill="black")          # keyhole
    draw.rectangle((cx - 1, 48, cx + 1, 56), fill="black")


class Display:
    def __init__(self, port: int, address: int, driver: str = "ssd1306"):
        device_class = sh1106 if driver == "sh1106" else ssd1306
        self._init_fonts()
        self._device = device_class(i2c(port=port, address=address))
        self._mutex = threading.Lock()

    def _init_fonts(self):
        self._big, self._small = _font(13), _font(11)
        self._bar = _font(10, FONT_PATH_REGULAR)
        self._network = ("offline", None)

    # --- Status bar ------------------------------------------------------------------
    def set_network(self, network):
        """network: ("wifi", ssid) | ("ethernet", None) | ("offline", None).
        Shown on the next drawing."""
        self._network = network

    def _draw_status_bar(self, draw):
        kind, ssid = self._network
        if kind == "wifi":
            _draw_wifi_icon(draw, 0, 0)
            label = ssid
        elif kind == "ethernet":
            _draw_ethernet_icon(draw, 0, 0)
            label = "Ethernet"
        else:
            _draw_offline_icon(draw, 0, 0)
            label = "No network"
        while label and draw.textlength(label, font=self._bar) > 128 - 15:
            label = label[:-1]                     # cut names too long for the screen
        draw.text((15, -1), label, font=self._bar, fill="white")
        draw.line((0, BAR_HEIGHT, 127, BAR_HEIGHT), fill="white")

    # --- Screens ------------------------------------------------------------------
    def _render(self, draw, opened, line1, line2):
        self._draw_status_bar(draw)
        if opened is None:                          # text only, full width
            draw.text((0, 20), line1, font=self._big, fill="white")
            draw.text((0, 42), line2, font=self._small, fill="white")
        else:
            _draw_padlock(draw, opened)
            draw.text((46, 22), line1[:10], font=self._big, fill="white")
            draw.text((46, 43), line2[:12], font=self._small, fill="white")

    def show(self, line1: str, line2: str = ""):
        """Status bar + two lines of text, full width."""
        with self._mutex, canvas(self._device) as draw:
            self._render(draw, None, line1, line2)

    def show_lock(self, opened: bool, line1: str, line2: str = ""):
        """Status bar + padlock on the left + two short lines on the right."""
        with self._mutex, canvas(self._device) as draw:
            self._render(draw, opened, line1, line2)

    def clear(self):
        with self._mutex:
            self._device.clear()

    def close(self):
        self._device.cleanup()             # clears the screen and releases the bus
