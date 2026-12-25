"""Notices when a text box gets focus, so the on-screen keyboard can pop up.

Uses Windows UI Automation through the optional 'uiautomation' package (works
in browsers and most modern apps). Without it, falls back to the classic text
cursor check, which only works in older-style apps such as Notepad.
"""
from __future__ import annotations

import logging
import threading
import time

from . import winapi

log = logging.getLogger(__name__)


class FocusWatcher(threading.Thread):
    def __init__(self, on_change, interval: float = 0.35):
        super().__init__(daemon=True)
        self.on_change = on_change      # called with True/False from this thread
        self.interval = interval
        self.stop_flag = False
        self.paused = False
        self._last = None

    def run(self):
        if not winapi.IS_WIN:
            return
        try:
            import uiautomation as auto
        except ImportError:
            auto = None
            log.info("uiautomation not installed; using the simple text-cursor check")
        if auto is not None:
            with auto.UIAutomationInitializerInThread():
                self._loop(lambda: self._uia_editable(auto))
        else:
            self._loop(winapi.caret_visible)

    def _loop(self, check):
        while not self.stop_flag:
            time.sleep(self.interval)
            if self.paused:
                continue
            try:
                now = bool(check())
            except Exception:
                now = False
            if now != self._last:
                self._last = now
                self.on_change(now)

    @staticmethod
    def _uia_editable(auto) -> bool:
        c = auto.GetFocusedControl()
        if c is None:
            return False
        ct = c.ControlTypeName
        if ct == "EditControl":
            try:
                vp = c.GetValuePattern()
                return not vp.IsReadOnly
            except Exception:
                return True
        if ct in ("DocumentControl", "ComboBoxControl"):
            try:
                return c.IsKeyboardFocusable and not c.GetValuePattern().IsReadOnly
            except Exception:
                return False
        return False
