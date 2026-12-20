"""Network status of the Pi, shown in the status bar of the screen."""
import re
import subprocess
from pathlib import Path

from smartdoorlock import config


def _decode_iw(text: str) -> str:
    """`iw` writes non-ASCII bytes as escapes: "J\\xc3\\xa9r\\xc3\\xa9my" -> "Jérémy"."""
    raw = re.sub(rb"\\x([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]),
                 text.encode("utf-8"))
    return raw.decode("utf-8", errors="replace")


def wifi_ssid(interface: str = config.WIFI_INTERFACE):
    """Name of the Wi-Fi network the Pi is connected to, or None."""
    try:
        output = subprocess.run(["iw", "dev", interface, "link"], capture_output=True,
                                text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("SSID:"):
            return _decode_iw(line[len("SSID:"):].strip()) or None
    return None


def ethernet_up(interface: str = config.ETH_INTERFACE) -> bool:
    """True if an Ethernet cable is plugged in and the link is up."""
    try:
        return Path(f"/sys/class/net/{interface}/operstate").read_text().strip() == "up"
    except OSError:
        return False


def status():
    """("wifi", ssid), ("ethernet", None) or ("offline", None)."""
    ssid = wifi_ssid()
    if ssid:
        return ("wifi", ssid)
    if ethernet_up():
        return ("ethernet", None)
    return ("offline", None)
