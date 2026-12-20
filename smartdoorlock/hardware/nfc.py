"""PN532 NFC reader (HW-147) on the I2C bus, address 0x24.
DIP switches in I2C mode: switch 1 ON, switch 2 OFF."""
import logging

import board
import busio
from adafruit_pn532.i2c import PN532_I2C

log = logging.getLogger(__name__)


class NfcReader:
    def __init__(self):
        self._pn532 = PN532_I2C(busio.I2C(board.SCL, board.SDA), debug=False)
        _, version, revision, _ = self._pn532.firmware_version
        log.info("PN532 found, firmware %d.%d", version, revision)
        self._pn532.SAM_configuration()

    def read_uid(self, timeout: float = 0.2):
        """Return the UID of the badge on the reader as a hex string, or None."""
        try:
            uid = self._pn532.read_passive_target(timeout=timeout)
        except (OSError, RuntimeError) as error:   # loose wire, I2C glitch...
            log.warning("NFC read error: %s", error)
            return None
        return uid.hex().upper() if uid else None
