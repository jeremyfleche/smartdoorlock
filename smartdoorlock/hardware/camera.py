"""Raspberry Pi Camera (B) Rev 2.0 - OV5647 on the CSI connector."""
import os

os.environ.setdefault("LIBCAMERA_LOG_LEVELS", "*:ERROR")   # hide libcamera INFO logs

from datetime import datetime
from pathlib import Path

from picamera2 import Picamera2


class Camera:
    """The camera is started once and stays on, so taking a photo is instant."""

    def __init__(self, photo_dir, size=(1296, 972)):
        self._dir = Path(photo_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._camera = Picamera2()
        self._camera.configure(self._camera.create_still_configuration(main={"size": size}))
        self._camera.start()

    def take_photo(self, label: str = "photo") -> Path:
        path = self._dir / f"{datetime.now():%Y%m%d_%H%M%S}_{label}.jpg"
        self._camera.capture_file(str(path))
        return path

    def close(self):
        self._camera.stop()
        self._camera.close()
