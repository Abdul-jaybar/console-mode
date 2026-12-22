"""Remote setup: teaches the app each button of the media remote and lets you
pick what each one does."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from .. import config as C
from ..remote import BUTTONS, LearnSession

SLEEP_HOLD = {"tap": "launcher", "hold": "power:sleep", "hold_time": 2.0,
              "confirm": "Keep holding to sleep the PC"}
PRESETS = [
    ("Do nothing", "none"),
    ("Launcher, hold 2 s to sleep the PC", SLEEP_HOLD),
    ("Open the launcher", "launcher"),
    ("On-screen keyboard", "keyboard"),
    ("Arrow up", "key:up"), ("Arrow down", "key:down"), ("Arrow left", "key:left"), ("Arrow right", "key:right"),
    ("Enter", "key:enter"), ("Escape (back)", "key:esc"), ("Browser back", "key:browser_back"),
    ("Space (pause most players)", "key:space"), ("F (full screen)", "key:f"),
    ("Play / Pause", "media:playpause"), ("Next track", "media:next"), ("Previous track", "media:prev"),
    ("Volume up", "volume:up"), ("Volume down", "volume:down"), ("Mute", "volume:mute"),
    ("Open Netflix", "url:https://www.netflix.com/browse"), ("Open YouTube", "url:https://www.youtube.com"),
    ("Open Spotify", "url:https://open.spotify.com"), ("Open Disney+", "url:https://www.disneyplus.com"),
    ("Remote mouse mode", "remote_mouse"), ("Task view", "taskview"),
    ("Sleep the PC (hold 2 s)", {"hold": "power:sleep", "hold_time": 2.0, "confirm": "Keep holding to sleep the PC"}),
    ("Lock the PC", "power:lock"), ("Turn the screen off", "power:screenoff"),
]

STYLE = """
QWidget { background: #0b0e14; color: #eef1f6; font-size: 14px; }
QListWidget { background: #121620; border: none; border-radius: 12px; padding: 6px; }
QListWidget::item { padding: 8px 10px; border-radius: 8px; }
QListWidget::item:selected { background: #eef1f6; color: #0b0e14; }
QPushButton { background: #1b2130; border: none; border-radius: 18px; padding: 9px 18px; }
QPushButton:hover { background: #262e42; }
QPushButton#primary { background: #eef1f6; color: #0b0e14; font-weight: 600; }
QComboBox { background: #1b2130; border: none; border-radius: 10px; padding: 8px 12px; }
QLabel#prompt { font-size: 28px; font-weight: 600; }
QPlainTextEdit { background: #080a0f; border: none; border-radius: 12px; color: #8a93a6; padding: 8px; }
"""


class LearnWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle("Console Mode · Remote setup")
        self.setStyleSheet(STYLE)
        self.resize(980, 640)
        self.session: LearnSession | None = None
        self._advance_at = None

        self.list = QListWidget()
        self.list.setFixedWidth(280)
        for key, label in BUTTONS:
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, key)
            self.list.addItem(it)
        self.list.currentRowChanged.connect(self._pick)

        self.prompt = QLabel("")
        self.prompt.setObjectName("prompt")
        self.prompt.setWordWrap(True)
        self.status = QLabel("")
        self.status.setStyleSheet("color:#9aa3b5;")
        self.status.setWordWrap(True)

        self.action = QComboBox()
        for label, val in PRESETS:
            self.action.addItem(label, json.dumps(val))
        self.action.activated.connect(self._set_action)

        skip = QPushButton("Skip"); skip.clicked.connect(self._next)
        again = QPushButton("Try again"); again.clicked.connect(self._again)
        forget = QPushButton("Forget this button"); forget.clicked.connect(self._forget)
        done = QPushButton("Done"); done.setObjectName("primary"); done.clicked.connect(self.close)
        row = QHBoxLayout(); [row.addWidget(b) for b in (skip, again, forget)]; row.addStretch(); row.addWidget(done)

        self.log = QPlainTextEdit(); self.log.setReadOnly(True)
        mono = QFont("Consolas"); mono.setStyleHint(QFont.Monospace); mono.setPixelSize(12)
        self.log.setFont(mono)

        right = QVBoxLayout()
        right.addWidget(self.prompt)
        right.addWidget(self.status)
        right.addSpacing(18)
        lab = QLabel("What this button does"); lab.setStyleSheet("color:#9aa3b5;")
        right.addWidget(lab)
        right.addWidget(self.action)
        right.addSpacing(10)
        right.addLayout(row)
        right.addSpacing(10)
        lab2 = QLabel("What the PC receives (live)"); lab2.setStyleSheet("color:#9aa3b5;")
        right.addWidget(lab2)
        right.addWidget(self.log, 1)

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(20)
        root.addWidget(self.list)
        root.addLayout(right, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    # -------------------------------------------------------------- flow
    def start(self):
        if not self.app.remote.available:
            self.prompt.setText("The 'hidapi' package isn't installed")
            self.status.setText("Run setup.bat again, then reopen this screen. Buttons that act like keys can still be learned.")
        self.session = LearnSession(self.app.remote)
        self.app.remote_learning = True
        self._refresh_marks()
        self.list.setCurrentRow(self._first_unlearned())
        self.show(); self.raise_(); self.activateWindow()
        self.timer.start(30)

    def closeEvent(self, e):  # noqa: N802
        if self.session:
            self.session.close()
        self.session = None
        self.app.remote_learning = False
        self.timer.stop()
        C.save_learned(self.app.remote.learned)
        super().closeEvent(e)

    def _first_unlearned(self):
        learned = self.app.remote.learned
        for i, (k, _) in enumerate(BUTTONS):
            if k not in learned["hid"] and k not in learned["keys"]:
                return i
        return 0

    def _key(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _pick(self, row):
        if not self.session or row < 0:
            return
        key = self._key()
        self.session.arm(key)
        self._advance_at = None
        label = dict(BUTTONS)[key]
        self.prompt.setText(f"Press {label} on the remote")
        cur = self.app.cfg["remote"]["buttons"].get(key, "none")
        idx = self.action.findData(json.dumps(cur))
        if idx < 0:
            self.action.addItem(f"Your setting: {cur}", json.dumps(cur))
            idx = self.action.count() - 1
        self.action.setCurrentIndex(idx)

    def _next(self):
        self.list.setCurrentRow(min(self.list.count() - 1, self.list.currentRow() + 1))

    def _again(self):
        self._pick(self.list.currentRow())

    def _forget(self):
        k = self._key()
        self.app.remote.learned["hid"].pop(k, None)
        self.app.remote.learned["keys"].pop(k, None)
        C.save_learned(self.app.remote.learned)
        self._refresh_marks()
        self._again()

    def _set_action(self, idx):
        k = self._key()
        val = json.loads(self.action.itemData(idx))
        C.update("remote", ("buttons", k), val)
        self.app.reload_config()

    def _refresh_marks(self):
        learned = self.app.remote.learned
        for i in range(self.list.count()):
            it = self.list.item(i)
            k = it.data(Qt.UserRole)
            base = dict(BUTTONS)[k]
            it.setText(("✓  " if (k in learned["hid"] or k in learned["keys"]) else "    ") + base)

    def _tick(self):
        s = self.session
        if not s:
            return
        s.tick()
        if s.state == "quiet":
            self.status.setText("Keep your hands off the remote for a second while I listen…")
        elif s.state in ("waiting", "caught"):
            self.status.setText("Listening. If nothing happens, the button may only talk to the TV "
                                "(TV power, volume and mute usually do). Press Skip to move on.")
        elif s.state == "done" and s.result and self._advance_at is None:
            s.save_result(self._key())
            C.save_learned(self.app.remote.learned)
            self.status.setText(f"Got it: {s.result.get('label', '')}")
            self.app.sounds.play("select")
            self._refresh_marks()
            self._advance_at = 25  # about 0.75 s
        if self._advance_at is not None:
            self._advance_at -= 1
            if self._advance_at <= 0:
                self._advance_at = None
                if self.list.currentRow() < self.list.count() - 1:
                    self._next()
                else:
                    self.prompt.setText("All set")
        text = "\n".join(s.log[-14:])
        if text != self.log.toPlainText():
            self.log.setPlainText(text)
