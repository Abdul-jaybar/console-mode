"""PC volume, read and set directly when possible (pycaw), otherwise with the
volume keys (then the level can't be shown)."""
from __future__ import annotations

import logging

from . import winapi

log = logging.getLogger(__name__)


class Volume:
    def __init__(self):
        self.ep = None
        try:
            from ctypes import POINTER, cast

            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            dev = AudioUtilities.GetSpeakers()
            ep = getattr(dev, "EndpointVolume", None)
            if ep is None:
                iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                ep = cast(iface, POINTER(IAudioEndpointVolume))
            self.ep = ep
        except Exception as e:
            log.info("Direct volume control unavailable (%s); using volume keys", e)

    @property
    def exact(self) -> bool:
        return self.ep is not None

    def get(self) -> float | None:
        try:
            return float(self.ep.GetMasterVolumeLevelScalar()) if self.ep else None
        except Exception:
            return None

    def set(self, v: float) -> None:
        v = max(0.0, min(1.0, v))
        if self.ep:
            try:
                self.ep.SetMasterVolumeLevelScalar(v, None)
                if v > 0 and self.muted():
                    self.ep.SetMute(0, None)
                return
            except Exception:
                pass

    def step(self, d: int) -> None:
        cur = self.get()
        if cur is None:
            winapi.key_combo([winapi.VK["volume_up" if d > 0 else "volume_down"]])
        else:
            self.set(round((cur + 0.02 * d) * 50) / 50)

    def muted(self) -> bool:
        try:
            return bool(self.ep.GetMute()) if self.ep else False
        except Exception:
            return False

    def toggle_mute(self) -> None:
        if self.ep:
            try:
                self.ep.SetMute(0 if self.muted() else 1, None)
                return
            except Exception:
                pass
        winapi.key_combo([winapi.VK["volume_mute"]])
