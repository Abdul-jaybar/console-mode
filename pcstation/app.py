"""PCStation: ties the controller, the remote and the overlays together."""
from __future__ import annotations

import logging
import os
import sys
import threading
import time

from PySide6.QtCore import QFileSystemWatcher, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import config as C
from . import winapi
from .actions import Actions, ButtonEngine
from . import art as art_mod
from . import __version__
from .art import ArtFinder
from .ui import themes as TH
from .audio import Volume
from .haptics import Haptics
from .focus import FocusWatcher
from .games import Item, collect
from .mapper import DesktopMapper
from .remote import NAV, RemoteInput
from .ui.keyboard import KeyboardWindow
from .ui.launcher import make_launcher
from .ui.quickmenu import Entry, QuickMenuWindow
from .ui.splash import SplashWindow
from .ui.sounds import Sounds
from .ui.toast import ToastWindow

log = logging.getLogger(__name__)

DIRS = {"dpad_up": (0, -1), "dpad_down": (0, 1), "dpad_left": (-1, 0), "dpad_right": (1, 0),
        "up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


class NavRepeat:
    """Fires once when a direction starts, then repeats faster the longer it's held."""

    def __init__(self, fire):
        self.fire = fire
        self.dir = None
        self.next = 0.0
        self.count = 0

    def set(self, d):
        if d == self.dir:
            return
        self.dir = d
        if d:
            self.fire(d)
            self.count = 0
            self.next = time.monotonic() + 0.34

    def tick(self):
        if self.dir and time.monotonic() >= self.next:
            self.fire(self.dir)
            self.count += 1
            self.next = time.monotonic() + max(0.045, 0.11 - self.count * 0.008)


def stick_dir(x, y, was):
    th = 0.45 if was else 0.62
    if max(abs(x), abs(y)) < th:
        return None
    return (1 if x > 0 else -1, 0) if abs(x) > abs(y) else (0, 1 if y > 0 else -1)


class ConsoleApp(QObject):
    games_ready = Signal(object, object)
    focus_changed = Signal(bool)

    def __init__(self, qapp: QApplication, background: bool = False):
        super().__init__()
        self.qapp = qapp
        self.background = background
        self.cfg = C.load()
        self.sounds = Sounds(C.config_dir() / "sounds", self.cfg.get("sounds", True))
        self.art = ArtFinder(C.config_dir() / "art", self.cfg["launcher"].get("online_art", True))
        self.actions = Actions(self)
        self.mapper = DesktopMapper(self.cfg, ButtonEngine(self.actions))
        self.remote_engine = ButtonEngine(self.actions)
        self.remote = RemoteInput(self.cfg, C.load_learned(), self.remote_button, self._remote_blocks)
        self.remote_learning = False
        self.remote_mouse = False
        self.remote_mouse_dir = None
        self.remote_mouse_t = 0.0
        self.toast_win = ToastWindow(winapi.set_no_activate)
        self.quick = QuickMenuWindow(winapi.set_no_activate)
        self.splash = SplashWindow(winapi.set_no_activate)
        self.volume = Volume()
        self._quick_hold_t0 = None
        self.keyboard = KeyboardWindow(winapi.set_no_activate)
        self.keyboard.typed.connect(self._typed)
        self.launcher = make_launcher(self.cfg.get("gpu", True))()
        self.launcher.activated.connect(self._activate)
        self.launcher.hidden.connect(self._launcher_hidden)
        self.launcher.quit_requested.connect(self.quit)
        self.launcher.view.user_name = self.cfg["launcher"].get("user_name") or _first_name()
        self._apply_look(animate=False)
        self._console_windows, self._last_console, self._lw = {}, None, None
        self._settings_from_quick = False
        self.launcher.view.version = __version__
        if winapi.get_start_at_login():
            winapi.set_start_at_login(True)   # points Windows at this version, not an older copy
        self.games, self.apps = [], []
        self._scan_time = 0.0
        self.games_ready.connect(self._set_games)
        self.focus_changed.connect(self._focus)
        self.prev_window = 0
        self.launched = False
        self.last_pad = 0.0
        self.nav_pad = NavRepeat(self._nav)
        self.nav_stick = NavRepeat(self._nav)
        self.nav_remote = NavRepeat(self._nav)
        self._stick_was = None
        self._axes = {"leftx": 0.0, "lefty": 0.0}
        self._trig = {}
        self._swipe = 0.0
        self.learn_win = None

        from .pad import PadReader  # imported late: SDL settings must be set first
        self.pad = PadReader(self)
        if not self.pad.start():
            self.toast("Controller support didn't start. See the log file.")
        self.haptics = Haptics(self.pad, self.cfg)
        self.haptics.base_light = self._lightbar()
        # Media remote support is switched off (it did not work on this PC).
        self.focus = FocusWatcher(lambda on: self.focus_changed.emit(on))
        if self.cfg["keyboard"].get("auto_popup", True):
            self.focus.start()

        self._last = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._poll)
        self.timer.start(4)

        self.watcher = QFileSystemWatcher([str(C.config_path())])
        self.watcher.fileChanged.connect(lambda _: QTimer.singleShot(200, self.reload_config))
        self._make_tray()
        self._scan_async()
        QTimer.singleShot(350, self._startup)

    def _startup(self):
        """The opening moment: chime, emblem, and the controller wakes up with it,
        then straight into the home screen (unless it started quietly with Windows)."""
        if not self.background:
            QTimer.singleShot(2000, self.open_launcher)
        QTimer.singleShot(3000, self._check_steam)
        self.splash.play(self._screen())
        self.sounds.play("boot")
        if self.launcher.view.scene.key == "christmas":
            QTimer.singleShot(1500, lambda: self.sounds.play("jingle"))
        self.haptics.play("boot")
        self.haptics.light_pulse("#ffffff", 1400)
        self.haptics.player_sweep()

    # =============================================================== loop
    def _poll(self):
        now = time.perf_counter()
        dt = min(0.05, now - self._last)
        self._last = now
        self.pad.poll()
        self.remote.poll()
        for n in (self.nav_pad, self.nav_stick, self.nav_remote):
            n.tick()
        self.mapper.tick(dt)
        self.remote_engine.tick()
        self._remote_mouse_tick(dt)
        if self._quick_hold_t0 is not None:
            frac = (time.monotonic() - self._quick_hold_t0) / 1.2
            self.quick.view.hold = min(1.0, frac)
            if frac >= 1.0:
                self._quick_hold_t0 = None
                self.quick.view.hold = 0
                self._quick_run(self.quick.view.current(), confirmed=True)
        if self.launcher.isVisible():
            self.launcher.view.battery = self.pad.battery()
            if self.launcher.view.hold_active and self.launcher.view.hold_fraction() >= 1.0:
                item = self.launcher.view.current()
                self.launcher.view.cancel_hold()
                self._run_item(item)

    def _overlay(self):
        if self.quick.is_open():
            return "quick"
        if self.launcher.is_open():
            return "launcher"
        if self.keyboard.is_open():
            return "keyboard"
        return None

    # ====================================================== controller in
    def pad_connected(self, name):
        self.haptics.set_base(self._lightbar())
        bat = self.pad.battery()
        extra = {"low": " · battery low", "empty": " · battery empty"}.get(bat, "")
        self.toast(f"Controller connected{extra}")
        self.sounds.play("toggle_on")
        self.haptics.play("toggle")
        self.haptics.light_pulse("#ffffff", 700)
        self.haptics.player_sweep()

    def pad_disconnected(self):
        self.mapper.release_all()
        self.toast("Controller disconnected")

    def pad_button(self, name, down):
        self.last_pad = time.monotonic()
        ov = self._overlay()
        if name in SYSTEM_BUTTONS:
            log.info("%s %s (showing: %s, binding: %s)", name, "down" if down else "up", ov or "desktop",
                     self.cfg["controller"]["buttons"].get(name))
        if name in SYSTEM_BUTTONS or ov is None:
            self.mapper.button(name, down)
            return
        if ov == "quick":
            self._quick_button(name, down)
        elif ov == "launcher":
            self._launcher_button(name, down)
        elif ov == "keyboard":
            if not self._keyboard_button(name, down):
                self.mapper.button(name, down)

    def pad_axis(self, name, value):
        ov = self._overlay()
        if ov and name in ("leftx", "lefty"):
            self.mapper.axes[name] = 0.0
            ax = self._axes
            ax[name] = value
            d = stick_dir(ax["leftx"], ax["lefty"], self._stick_was)
            self._stick_was = d
            self.nav_stick.set(d)
            if abs(value) > 0.3:
                self.last_pad = time.monotonic()
            return
        if ov in ("launcher", "quick"):
            if name in ("l2", "r2") and ov == "launcher":
                # triggers switch sections, with a click you can feel
                was = self._trig.get(name, False)
                now = value > (0.35 if was else 0.6)
                if now != was:
                    self._trig[name] = now
                    if now:
                        self._switch_tab(-1 if name == "l2" else 1)
                return
            self.mapper.axes[name] = 0.0
            return
        self.mapper.axis(name, value)

    def pad_touch(self, finger, x, y, kind):
        self.last_pad = time.monotonic()
        if self._overlay() == "quick":
            return
        if self._overlay() == "launcher":
            # a horizontal swipe on the touchpad scrolls the row
            if kind == "down":
                self._swipe_x = x
            elif kind == "move" and hasattr(self, "_swipe_x"):
                dx = (x - self._swipe_x) * 1920
                if abs(dx) > 150:
                    self._nav((1 if dx > 0 else -1, 0))
                    self._swipe_x = x
            return
        self.mapper.touch(finger, x, y, kind)

    # --------------------------------------------------------- launcher
    def _welcome(self):
        """Once per version: a short card that says how to get around."""
        flag = C.config_dir() / f"welcome-{__version__}"
        if flag.exists():
            return False
        self.launcher.view.show_notice(f"Welcome to PCStation {__version__}", [
            "Tap Options for the menu, hold Options for this home screen.",
            "Themes and Settings are in the menu and under Controls.",
            "Apps open full screen. Hold Options to come back here.",
            f"This version number shows at the bottom left: {__version__}.",
        ])
        try:
            flag.write_text("shown")
        except OSError:
            pass
        return True

    def _check_steam(self):
        """Steam's own controller support can fight with PCStation; explain once."""
        if self._welcome():
            if not self.launcher.isVisible():
                self.open_launcher()
            return     # the Steam tip waits for the next start, one card at a time
        flag = C.config_dir() / "steam-tip-shown"
        if flag.exists() or not winapi.process_running("steam.exe"):
            return
        log.info("Steam is running; showing the Steam Input tip")
        self.launcher.view.show_notice("Steam is open", [
            "Steam's controller support can move the cursor and take the PS button",
            "at the same time as PCStation. To stop that, in Steam:",
            "1. Open Steam > Settings > Controller.",
            "2. Turn off Steam Input for PlayStation controllers.",
            "3. Turn off Guide Button Focuses Steam.",
        ])
        try:
            flag.write_text("shown")
        except OSError:
            pass
        if not self.launcher.isVisible():
            self.open_launcher()

    def _launcher_button(self, name, down):
        v = self.launcher.view
        if v.notice:   # a tip card is open: Cross or Circle closes it
            if down and name in ("cross", "circle"):
                v.notice = None
                self.sounds.play("select"); self.haptics.play("select")
            return
        if name in DIRS and name.startswith("dpad"):
            self.nav_pad.set(DIRS[name] if down else None)
            return
        if v.picker:
            if down and name in ("cross", "circle"):
                self._picker_button(name)
            return
        if v.loading:
            if down and name == "circle":
                v.stop_loading()          # stop waiting; the app is still shown full screen when it opens
                self.sounds.play("back"); self.haptics.play("back")
            return
        if not down:
            if name == "cross" and v.hold_active:
                v.cancel_hold()
            return
        if name == "cross":
            if v.focus == "rail":
                v.leave_rail()
                self.sounds.play("select"); self.haptics.play("select")
                return
            item = v.current()
            if item and item.extra.get("hold"):
                v.start_hold()
                self.haptics.play("tick")
            elif item:
                v.press_fx()
                self._run_item(item)
        elif name == "circle":
            if v.focus == "rail":
                v.leave_rail()
                self.sounds.play("back"); self.haptics.play("back")
                return
            self.sounds.play("back")
            self.haptics.play("back")
            self.close_launcher()
        elif name in ("l1", "r1"):
            self._switch_tab(-1 if name == "l1" else 1)
        elif name == "triangle":
            v.enter_rail() if v.focus == "row" else v.leave_rail()
            self.sounds.play("tab"); self.haptics.play("tab")

    def _switch_tab(self, d):
        if self.launcher.view.switch_tab(d):
            self.sounds.play("tab")
            self.haptics.play("tab")
        else:
            self.sounds.play("bump")
            self.haptics.play("bump")

    def _nav(self, d):
        ov = self._overlay()
        dx, dy = d
        if ov == "launcher":
            v = self.launcher.view
            if v.picker:
                if dx and v.picker_move(dx):
                    self.sounds.play("move"); self.haptics.play("tick")
                    self._picker_preview()
                elif dx:
                    self.sounds.play("bump"); self.haptics.play("bump")
                return
            if v.focus == "rail":
                if dy:
                    self._switch_tab(dy)
                elif dx > 0:
                    v.leave_rail()
                    self.sounds.play("tab"); self.haptics.play("tab")
                return
            if dx < 0 and v.sel[v.tab] == 0:
                v.enter_rail()                      # past the first tile: into the sidebar
                self.sounds.play("tab"); self.haptics.play("tab")
                return
            if dy:
                self._switch_tab(dy)
                return
            if v.move(dx):
                self.sounds.play("move")
                self.haptics.play("tick")
            else:
                self.sounds.play("bump")
                self.haptics.play("bump")
        elif ov == "quick":
            qv = self.quick.view
            e = qv.current()
            if dx and e is not None and e.key.startswith("set:") and e.kind in ("slider", "choice"):
                self._settings_adjust(e, dx)
            elif dx and e is not None and e.kind == "slider":
                self.volume.step(dx)
                e.value = self.volume.get()
                self.sounds.play("slider"); self.haptics.play("slider")
            elif dy:
                if qv.move(dy):
                    self._quick_hold_t0 = None; qv.hold = 0
                    self.sounds.play("move"); self.haptics.play("tick")
                else:
                    self.sounds.play("bump"); self.haptics.play("bump")
        elif ov == "keyboard":
            self.keyboard.view.nav(dx, dy)
            self.sounds.play("move")
            self.haptics.play("key")

    # ------------------------------------------------------- quick menu
    def toggle_quickmenu(self):
        if self.quick.is_open():
            self.close_quickmenu()
        else:
            self.open_quickmenu()

    def open_quickmenu(self):
        self.mapper.release_all()
        v = self.quick.view
        v.battery = self.pad.battery()
        v.now_title = "" if self.launcher.isVisible() else winapi.window_title(winapi.foreground_window())
        v.title, v.subtitle = "", ""
        self._settings_from_quick = False
        v.set_entries(self._quick_entries())
        v.sel = 0
        self.quick.open_on(self._screen())
        hw = int(self.quick.winId())
        for ms in (0, 90, 250, 600):     # keep it above full-screen apps that grab the top spot
            QTimer.singleShot(ms, lambda: winapi.raise_topmost(hw))
        self.sounds.play("panel")
        self.haptics.play("panel")
        self.haptics.light_pulse("#9fb8ff", 500)

    def close_quickmenu(self):
        self._quick_hold_t0 = None
        self.nav_pad.set(None); self.nav_stick.set(None)
        self.quick.close_animated()
        self.sounds.play("panel_close")
        self.haptics.play("close")

    def _quick_entries(self):
        vol = self.volume.get()
        paused = self.mapper.paused
        return [
            Entry("home", "Home", "home", sub="Games and apps"),
            Entry("keyboard", "Keyboard", "keyboard"),
            Entry("volume", "Volume", "volume", "slider", vol),
            Entry("mute", "Mute", "mute", "toggle", 1.0 if self.volume.muted() else 0.0),
            Entry("game", "Game mode", "gamepad", "toggle", 1.0 if paused else 0.0,
                  "Controller goes to the game" if paused else "Controller drives the desktop"),
            Entry("theme", "Theme", "palette", sub=TH.get(self._theme_key()).name),
            Entry("taskview", "Switch apps", "windows"),
            Entry("settings", "Settings", "settings"),
            Entry("close", "Close this app", "close"),
            Entry("lock", "Lock", "lock"),
            Entry("sleep", "Sleep", "moon", "hold", sub="Hold ✕"),
            Entry("restart", "Restart", "restart", "hold", sub="Hold ✕"),
            Entry("shutdown", "Turn off", "power", "hold", sub="Hold ✕"),
            Entry("quit", "Quit PCStation", "exit", sub="Closes the app completely"),
        ]

    def _quick_button(self, name, down):
        qv = self.quick.view
        if name.startswith("dpad"):
            self.nav_pad.set(DIRS[name] if down else None)
            return
        if name == "cross":
            e = qv.current()
            if e is None:
                return
            if not down:
                if self._quick_hold_t0 is not None:
                    self._quick_hold_t0 = None
                    qv.hold = 0
                return
            qv.press.snap(0.95); qv.press.set(1.0)
            if e.kind == "hold":
                self._quick_hold_t0 = time.monotonic()
                self.haptics.play("tick")
            else:
                self._quick_run(e)
        elif name == "circle" and down:
            qv = self.quick.view
            if qv.title and self._settings_from_quick:    # Settings opened from the menu: go back to it
                qv.title, qv.subtitle = "", ""
                self._settings_from_quick = False
                qv.set_entries(self._quick_entries())
                qv.sel = next((i for i, e in enumerate(qv.entries) if e.key == "settings"), 0)
                qv.hy.snap(qv.sel); qv.stagger.start()
                self.sounds.play("back"); self.haptics.play("back")
            else:
                self.close_quickmenu()

    def _quick_run(self, e, confirmed=False):
        if e is None:
            return
        k = e.key
        if k == "home":
            self.quick.close_animated()
            QTimer.singleShot(120, self.open_launcher)
            return
        if k == "settings":
            self.open_settings(from_quick=True)
            return
        if k.startswith("set:"):
            self._settings_run(e)
            return
        if k == "theme":
            self.quick.close_animated()
            QTimer.singleShot(120, lambda: (self.launcher.is_open() or self.open_launcher(),
                                            QTimer.singleShot(450, self.open_theme_picker)))
            return
        if k == "keyboard":
            self.quick.close_animated()
            QTimer.singleShot(150, lambda: self.keyboard.is_open() or self.toggle_keyboard())
            self.sounds.play("select"); self.haptics.play("select")
            return
        if k == "volume":
            return
        if k == "mute":
            self.volume.toggle_mute()
            e.value = 1.0 if self.volume.muted() else (0.0 if self.volume.exact else 1.0 - e.value)
            self.sounds.play("toggle_on" if e.value else "toggle_off"); self.haptics.play("toggle")
            return
        if k == "game":
            self.toggle_pause(quiet=True)
            e.value = 1.0 if self.mapper.paused else 0.0
            e.sub = "Controller goes to the game" if self.mapper.paused else "Controller drives the desktop"
            self.sounds.play("toggle_on" if e.value else "toggle_off"); self.haptics.play("toggle")
            return
        self.sounds.play("select"); self.haptics.play("select")
        self.quick.close_animated()
        later = {"quit": self.quit,
                 "taskview": lambda: self.actions.run("taskview"),
                 "close": lambda: self.actions.run("keys:alt+f4"),
                 "lock": lambda: self.actions.run("power:lock"),
                 "sleep": lambda: self.actions.run("power:sleep"),
                 "restart": lambda: winapi.restart_pc(),
                 "shutdown": lambda: winapi.shutdown_pc()}
        fn = later.get(k)
        if fn and (e.kind != "hold" or confirmed):
            QTimer.singleShot(260, fn)

    def toggle_launcher(self):
        if self.launcher.is_open():
            self.sounds.play("close")
            self.close_launcher()
        else:
            self.open_launcher()

    def open_launcher(self):
        if self.launcher.isVisible() and not self.launcher.view.closing:
            return
        if self.keyboard.is_open():
            self.keyboard.close_animated()
        self.mapper.release_all()
        self.prev_window = winapi.foreground_window()
        self.launched = False
        v = self.launcher.view
        lc = self._last_console
        v.back_label = f"Back to {lc[1]}" if lc and lc[0] == self.prev_window and len(lc[1]) < 22 else ""
        v.status = "Desktop controls are paused for gaming. Pick Desktop to turn them back on." if self.mapper.paused else ""
        self._set_tabs()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.launcher.open_on(screen)
        winapi.bring_to_front(int(self.launcher.winId()))
        if self.quick.is_open():
            self.quick.close_animated()
        self.sounds.play("open")
        self.haptics.play("open")
        self.haptics.light_pulse("#ffffff", 650)
        self.haptics.triggers("click")
        if time.monotonic() - self._scan_time > 90:
            self._scan_async()

    def close_launcher(self):
        v = self.launcher.view
        if v.picker:   # leaving without choosing keeps the theme you had
            orig = v.picker["orig"]
            v.close_picker()
            self._apply_look(key=orig)
        self.nav_pad.set(None); self.nav_stick.set(None); self.nav_remote.set(None)
        self.launcher.close_animated()
        self.haptics.triggers("off")

    def _launcher_hidden(self):
        self.haptics.triggers("off")
        if not self.launched and self.prev_window:
            winapi.bring_to_front(self.prev_window)

    def _set_tabs(self):
        controls = self._control_items()
        self.launcher.view.set_tabs([("Games", self.games), ("Apps", self.apps), ("Controls", controls)])

    def _control_items(self):
        paused = self.mapper.paused
        startup = winapi.get_start_at_login()
        A = lambda name, glyph, action, hint="", verb="Open", hold=False: Item(  # noqa: E731
            name, kind="action", glyph=glyph, action=action, extra={"hint": hint, "verb": verb, "hold": hold})
        return [
            A("Desktop", "desktop", "desktop", "Back to your desktop" + (" and turn controls back on" if paused else ""), "Go"),
            A("Keyboard", "keyboard", "keyboard", "Type with the controller", "Show"),
            A("Task view", "windows", "taskview", "See all open windows", "Show"),
            A("Close window", "close", "closewindow", "Closes the window behind this screen", "Close it"),
            A("Resume controls" if paused else "Game mode", "play" if paused else "pause", "pause",
              "Controller drives the desktop again" if paused else "Stop moving the mouse so games get the controller",
              "Turn on" if paused else "Turn on"),
            A("Themes", "palette", "themes", "Now: " + TH.get(self._theme_key()).name +
              (" (seasonal)" if self._theme_key() == "seasonal" else ""), "Choose"),
            A("Settings", "settings", "settings", "Themes, speeds, sounds, vibration and more", "Open"),
            A("Start with Windows", "grid", "startup", "On" if startup else "Off", "Turn off" if startup else "Turn on"),
            A("Lock", "lock", "lock", "Lock the PC", "Lock"),
            A("Sleep", "moon", "sleep", "Hold ✕ to put the PC to sleep", "Hold to sleep", hold=True),
            A("Quit PCStation", "exit", "quit", "Closes the app completely", "Quit"),
        ]

    def _run_item(self, item: Item):
        if item is None:
            return
        if item.kind == "action":
            self.sounds.play("select")
            self._action_item(item.action)
            return
        self.sounds.play("launch")
        self.haptics.play("launch")
        self.haptics.light_pulse("#ffffff", 900)
        self.haptics.triggers("off")
        self.launched = True
        console = bool((self.cfg.get("look") or {}).get("console_launch", True)) and winapi.IS_WIN
        self.launcher.view.launch(item, wait=console)
        if console:
            self._watch_launch(item)
        if item.kind == "game" and self.cfg["controller"].get("pause_when_game_starts", True):
            if not self.mapper.paused:
                self.toggle_pause(quiet=True)
        elif item.kind == "app" and self.mapper.paused:
            self.toggle_pause(quiet=True)
        QTimer.singleShot(60, lambda: self._open_item(item))

    # -------------------------------------------- console-style launching
    def _open_item(self, item):
        t = item.target
        console = bool((self.cfg.get("look") or {}).get("console_launch", True))
        if console and t.lower().startswith(("http://", "https://")) and winapi.open_web_app(t):
            return
        winapi.open_target(t)

    def _watch_launch(self, item):
        """Waits for the app's window, then shows it full screen with no frame,
        so it looks like it opened inside PCStation."""
        self._lw = {"item": item, "before": set(winapi.top_windows()), "t0": time.monotonic(),
                    "limit": 40.0 if item.kind == "game" else 15.0, "found": None, "seen": 0}
        if not hasattr(self, "_lw_timer"):
            self._lw_timer = QTimer(self)
            self._lw_timer.timeout.connect(self._launch_poll)
        self._lw_timer.start(250)

    def _launch_poll(self):
        lw = getattr(self, "_lw", None)
        if not lw:
            self._lw_timer.stop()
            return
        me = os.getpid()
        fg = winapi.foreground_window()
        new = [h for h in winapi.top_windows() if h not in lw["before"] and winapi.window_pid(h) != me]
        pick = fg if fg in new else (new[0] if new else None)
        if pick is None and fg and winapi.window_pid(fg) != me and fg != self.prev_window and fg not in lw["before"]:
            pick = fg
        if pick is None and fg and winapi.window_pid(fg) != me and time.monotonic() - lw["t0"] > 2.5 \
                and fg != self.prev_window:
            pick = fg          # the app was already open and came to the front
        if pick is not None:
            lw["seen"] = lw["seen"] + 1 if pick == lw["found"] else 1
            lw["found"] = pick
            if lw["seen"] >= 2 or lw["item"].kind == "game":   # wait a moment so splash screens can pass
                self._present(pick, lw["item"])
                self._lw = None
                self._lw_timer.stop()
                return
        if time.monotonic() - lw["t0"] > lw["limit"]:
            log.info("No window seen for %s; showing the desktop", lw["item"].name)
            self._lw = None
            self._lw_timer.stop()
            self.launcher.view.stop_loading()

    def _present(self, hwnd, item):
        exe, cls = winapi.window_exe(hwnd), winapi.window_class(hwnd)
        log.info("Showing %s full screen (%s, %s)", item.name, exe, cls)
        try:
            if item.kind == "game":
                pass                                    # games choose their own full screen mode
            elif exe in winapi.BROWSERS:
                if not winapi.covers_screen(hwnd):
                    QTimer.singleShot(500, lambda: (winapi.bring_to_front(hwnd), winapi.key(0x7A, True),
                                                    winapi.key(0x7A, False)))   # F11: full screen web app
            elif cls == "ApplicationFrameWindow" or item.extra.get("launcher"):
                self._console_windows[hwnd] = winapi.make_fullscreen(hwnd, borderless=False)
            elif not winapi.covers_screen(hwnd):
                self._console_windows[hwnd] = winapi.make_fullscreen(hwnd, borderless=True)
        except Exception:
            log.exception("could not make %s full screen", item.name)
        self._last_console = (hwnd, item.name)
        v = self.launcher.view
        waiting = v.loading
        v.stop_loading()
        if waiting or not self.launcher.isVisible():   # don't jump over home if you went back to it
            QTimer.singleShot(350, lambda: winapi.bring_to_front(hwnd))

    def _restore_console_windows(self):
        for hwnd, saved in list(getattr(self, "_console_windows", {}).items()):
            try:
                winapi.restore_window(hwnd, saved)
            except Exception:
                pass
        self._console_windows = {}

    def _activate(self, item):
        self._run_item(item)

    def _action_item(self, a):
        if a == "themes":
            self.open_theme_picker()
            return
        if a == "desktop":
            if self.mapper.paused:
                self.toggle_pause()
            self.close_launcher()
        elif a == "keyboard":
            self.close_launcher()
            QTimer.singleShot(220, self.toggle_keyboard)
        elif a == "taskview":
            self.close_launcher()
            QTimer.singleShot(260, lambda: self.actions.run("taskview"))
        elif a == "closewindow":
            prev = self.prev_window
            self.close_launcher()
            QTimer.singleShot(280, lambda: (winapi.bring_to_front(prev), self.actions.run("keys:alt+f4")))
        elif a == "pause":
            self.toggle_pause()
            self._set_tabs_keep()
        elif a == "remote_setup":
            self.close_launcher()
            QTimer.singleShot(250, self.open_remote_setup)
        elif a == "settings":
            self.open_settings()
        elif a == "startup":
            winapi.set_start_at_login(not winapi.get_start_at_login())
            self.toast("Starts with Windows" if winapi.get_start_at_login() else "Won't start with Windows")
            self._set_tabs_keep()
        elif a == "lock":
            self.close_launcher()
            QTimer.singleShot(250, lambda: self.actions.run("power:lock"))
        elif a == "sleep":
            self.close_launcher()
            QTimer.singleShot(400, lambda: self.actions.run("power:sleep"))
        elif a == "quit":
            self.close_launcher()
            QTimer.singleShot(300, self.quit)

    def _set_tabs_keep(self):
        v = self.launcher.view
        tab, sel = v.tab, list(v.sel)
        self._set_tabs()
        v.tab, v.sel = tab, sel
        v._reset_row(snap=True)

    # --------------------------------------------------------- keyboard
    def toggle_keyboard(self, auto=False):
        if self.keyboard.is_open():
            self.keyboard.close_animated()
            self.sounds.play("close")
        else:
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            self.keyboard.open_on(screen, auto=auto)
            self.sounds.play("open" if not auto else "toggle")

    def _keyboard_button(self, name, down) -> bool:
        """Returns True if the keyboard used the button."""
        kb = self.keyboard.view
        if name.startswith("dpad"):
            self.nav_pad.set(DIRS[name] if down else None)
            return True
        handled = {"cross", "square", "triangle", "circle", "l1", "r1", "l2", "r2"}
        if name not in handled:
            return False
        if not down:
            return True
        if name == "cross":
            out = kb.activate()
            if out:
                self._typed(out)
            else:
                self.sounds.play("type")
        elif name == "square":
            kb.press.snap(0.94); kb.press.set(1.0)
            self._typed("BACK")
            self.sounds.play("delete")
        elif name == "triangle":
            self._typed(" ")
        elif name == "circle":
            self.toggle_keyboard()
        elif name == "l1":
            self._typed("LEFT")
        elif name == "r1":
            self._typed("RIGHT")
        elif name == "l2":
            kb.toggle_shift(); self.sounds.play("toggle")
        elif name == "r2":
            self._typed("ENTER")
        return True

    def _typed(self, out: str):
        cmds = {"BACK": "key:backspace", "ENTER": "key:enter", "LEFT": "key:left", "RIGHT": "key:right"}
        if out == "CLOSE":
            self.toggle_keyboard()
            return
        if out != "BACK":
            self.sounds.play("type")
        self.haptics.play("key")
        if out in cmds:
            self.actions.run(cmds[out])
        else:
            winapi.type_text(out)

    def _focus(self, editable: bool):
        if not self.cfg["keyboard"].get("auto_popup", True) or self.launcher.isVisible():
            return
        recent = time.monotonic() - self.last_pad < 20 and self.pad.connected()
        if editable and recent and not self.keyboard.is_open() and not self.mapper.paused:
            self.toggle_keyboard(auto=True)
        elif not editable and self.keyboard.is_open() and self.keyboard.auto_shown:
            self.keyboard.close_animated()

    # ----------------------------------------------------------- remote
    def _remote_blocks(self, name) -> bool:
        b = self.cfg["remote"]["buttons"].get(name, "none")
        return b != "passthrough"

    def remote_button(self, name, down):
        if self.remote_learning:
            return
        ov = self._overlay()
        if ov and name in NAV:
            if name in DIRS:
                self.nav_remote.set(DIRS[name] if down else None)
                return
            if ov == "launcher":
                v = self.launcher.view
                if name == "enter":
                    item = v.current()
                    if down and item and item.extra.get("hold"):
                        v.start_hold()
                    elif down and item:
                        self._run_item(item)
                    elif not down and v.hold_active:
                        v.cancel_hold()
                elif name == "back" and down:
                    self.sounds.play("back")
                    self.close_launcher()
            elif ov == "keyboard" and down:
                if name == "enter":
                    out = self.keyboard.view.activate()
                    if out:
                        self._typed(out)
                elif name == "back":
                    self.toggle_keyboard()
            return
        if self.remote_mouse and name in ("up", "down", "left", "right", "enter", "back"):
            if name in DIRS:
                self.remote_mouse_dir = DIRS[name] if down else None
                self.remote_mouse_t = 0.0
            else:
                winapi.mouse_button("left" if name == "enter" else "right", down)
            return
        binding = self.cfg["remote"]["buttons"].get(name, "none")
        if down:
            self.remote_engine.down(name, binding)
        else:
            self.remote_engine.up(name)

    def toggle_remote_mouse(self):
        self.remote_mouse = not self.remote_mouse
        self.remote_mouse_dir = None
        self.sounds.play("toggle")
        self.toast("Remote mouse on: arrows move, Enter clicks" if self.remote_mouse else "Remote mouse off")

    def _remote_mouse_tick(self, dt):
        if not (self.remote_mouse and self.remote_mouse_dir):
            return
        self.remote_mouse_t += dt
        speed = 260 + min(1.0, self.remote_mouse_t / 1.2) ** 2 * 1300
        dx, dy = self.remote_mouse_dir
        self.mapper._move(dx * speed * dt, dy * speed * dt)

    def open_remote_setup(self):
        from .ui.learn import LearnWindow
        if self.learn_win is None:
            self.learn_win = LearnWindow(self)
        self.learn_win.start()

    # ------------------------------------------------------------ hooks
    def toggle_pause(self, quiet=False):
        self.mapper.paused = not self.mapper.paused
        self.mapper.release_all()
        paused = self.mapper.paused
        self.haptics.set_base("#1a1f2b" if paused else self._lightbar())
        if not quiet:
            self.sounds.play("toggle_on" if paused else "toggle_off")
            self.haptics.play("toggle")
        self.toast("Game mode on · hold Options for the menu" if paused else "Desktop controls on")

    def show_hold(self, label, fraction):
        self.toast_win.hold(self._screen(), label, fraction)

    def hide_hold(self):
        self.toast_win.end_hold()

    def toast(self, text):
        self.toast_win.toast(self._screen(), text)

    def _screen(self):
        return QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()

    # ----------------------------------------------------------- misc
    # ---------------------------------------------------------- settings
    # (section, key, label, sub, kind, extra) — every row saves straight to the settings file
    SETTINGS = [
        ("look", "theme", "Theme", "Left and right to change", "choice", None),
        ("look", "console_launch", "Open apps full screen", "Like a console, no window frames", "toggle", None),
        ("look", "brand_logos", "Brand logos", "Official logos from each app's website", "toggle", None),
        ("", "sounds", "Sounds", "Menu sounds and the startup chime", "toggle", None),
        ("controller", "rumble", "Vibration", "Little clicks and pulses in the controller", "toggle", None),
        ("controller", "lightbar", "Light bar matches theme", "", "toggle", None),
        ("controller", "touchpad_speed", "Touchpad speed", "", "slider", (0.4, 2.5)),
        ("controller", "mouse_speed", "Stick cursor speed", "", "slider", (0.4, 2.5)),
        ("controller", "scroll_speed", "Scroll speed", "", "slider", (0.4, 2.5)),
        ("controller", "natural_scroll", "Natural scrolling", "Two fingers up moves the page up", "toggle", None),
        ("keyboard", "auto_popup", "Keyboard pops up by itself", "When you select a text box", "toggle", None),
        ("controller", "pause_when_game_starts", "Game mode for games", "Games get the controller to themselves", "toggle", None),
        ("", "startup", "Start with Windows", "Runs quietly until you need it", "toggle", None),
        ("", "advanced", "Advanced settings file", "Button mapping and lists, for experts", "action", None),
    ]

    def _get_setting(self, sec, key):
        if key == "startup":
            return winapi.get_start_at_login()
        node = self.cfg if not sec else self.cfg.get(sec, {})
        return node.get(key, C.DEFAULTS.get(sec, {}).get(key) if sec else C.DEFAULTS.get(key))

    def _settings_entries(self):
        out = []
        for sec, key, label, sub, kind, rng in self.SETTINGS:
            val = self._get_setting(sec, key)
            e = Entry(f"set:{sec}:{key}", label, {"theme": "palette", "rumble": "gamepad", "sounds": "volume", "startup": "power",
                                                    "advanced": "settings", "console_launch": "windows",
                                                    "brand_logos": "grid", "lightbar": "gamepad",
                                                    "auto_popup": "keyboard", "pause_when_game_starts": "pause",
                                                    "natural_scroll": "desktop"}.get(key, "sliders"),
                      kind, sub=sub)
            if kind == "toggle":
                e.value = 1.0 if ((val == "theme") if key == "lightbar" else bool(val)) else 0.0
            elif kind == "slider":
                lo, hi = rng
                e.value = max(0.0, min(1.0, (float(val) - lo) / (hi - lo)))
                e.text = f"{float(val):.1f}×"
            elif kind == "choice":
                k = self._theme_key()
                e.text = TH.get(k).name + (" (seasonal)" if k == "seasonal" else "")
            out.append(e)
        return out

    def open_settings(self, from_quick=False):
        qv = self.quick.view
        self._settings_from_quick = from_quick
        qv.title, qv.subtitle = "Settings", f"PCStation {__version__}  ·  changes save as you go"
        qv.set_entries(self._settings_entries())
        qv.sel = 0
        qv.hy.snap(0)
        qv.stagger.start()
        if not self.quick.is_open():
            self.quick.open_on(self._screen())
            winapi.raise_topmost(int(self.quick.winId()))
        self.sounds.play("panel"); self.haptics.play("panel")

    def _save_setting(self, sec, key, value):
        if key == "startup":
            winapi.set_start_at_login(bool(value))
            return
        if sec:
            C.update(sec, key, value)
            self.cfg.setdefault(sec, {})[key] = value
        else:
            path = C.config_path()
            import json as _json
            try:
                data = _json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
            except ValueError:
                data = {}
            data[key] = value
            path.write_text(_json.dumps(data, indent=2), encoding="utf-8")
            self.cfg[key] = value
        self.mapper.set_config(self.cfg)
        self.haptics.cfg = self.cfg
        self.sounds.enabled = bool(self.cfg.get("sounds", True)) and bool(self.sounds.paths)
        self.launcher.view.brand_first = bool((self.cfg.get("look") or {}).get("brand_logos", True))

    def _settings_run(self, e):
        _, sec, key = e.key.split(":", 2)
        if key == "advanced":
            self.close_quickmenu()
            if winapi.IS_WIN:
                import subprocess
                QTimer.singleShot(250, lambda: subprocess.Popen(["notepad.exe", str(C.config_path())]))
            return
        if key == "theme":
            self.quick.close_animated()
            QTimer.singleShot(120, lambda: (self.launcher.is_open() or self.open_launcher(),
                                            QTimer.singleShot(450, self.open_theme_picker)))
            return
        if e.kind == "toggle":
            on = e.value < 0.5
            if key == "lightbar":
                value = "theme" if on else "#2f6bff"
            else:
                value = on
            self._save_setting(sec, key, value)
            e.value = 1.0 if on else 0.0
            if key == "lightbar" and not self.mapper.paused:
                self.haptics.set_base(self._lightbar())
            self.sounds.play("toggle_on" if on else "toggle_off"); self.haptics.play("toggle")

    def _settings_adjust(self, e, dx):
        _, sec, key = e.key.split(":", 2)
        if e.kind == "choice" and key == "theme":
            keys = [k for k, _, _ in TH.choices()]
            cur = self._theme_key()
            i = (keys.index(cur) if cur in keys else 0) + dx
            i %= len(keys)
            self._save_setting("look", "theme", keys[i])
            self._apply_look()
            e.text = TH.get(keys[i]).name + (" (seasonal)" if keys[i] == "seasonal" else "")
            self.sounds.play("move1"); self.haptics.play("tick")
            self.haptics.light_pulse(self.launcher.view.scene.light, 500)
            return
        rng = next(r for s_, k_, *_rest, r in self.SETTINGS if k_ == key)
        lo, hi = rng
        val = float(self._get_setting(sec, key)) + 0.1 * dx
        val = round(max(lo, min(hi, val)), 2)
        self._save_setting(sec, key, val)
        e.value = (val - lo) / (hi - lo)
        e.text = f"{val:.1f}×"
        self.sounds.play("slider"); self.haptics.play("slider")

    # ------------------------------------------------------------ themes
    def _theme_key(self) -> str:
        return (self.cfg.get("look") or {}).get("theme", "seasonal")

    def _lightbar(self) -> str:
        lb = self.cfg["controller"].get("lightbar", "theme")
        return self.launcher.view.scene.light if lb == "theme" else lb

    def _apply_look(self, animate=True, key=None):
        v = self.launcher.view
        v.set_scene(TH.get(key or self._theme_key()), animate=animate)
        v.brand_first = bool((self.cfg.get("look") or {}).get("brand_logos", True))
        if hasattr(self, "haptics") and not self.mapper.paused:
            self.haptics.set_base(self._lightbar())

    def open_theme_picker(self):
        v = self.launcher.view
        v.open_picker(self._theme_key())
        self.sounds.play("panel"); self.haptics.play("panel")

    def _picker_preview(self):
        v = self.launcher.view
        v.set_scene(TH.get(v.picker_key()))
        self.haptics.light_pulse(v.scene.light, 500)

    def _picker_button(self, name):
        v = self.launcher.view
        if name == "cross":
            key = v.picker_key()
            C.update("look", "theme", key)
            self.cfg.setdefault("look", {})["theme"] = key
            v.close_picker()
            self._apply_look()
            self.sounds.play("jingle" if v.scene.key == "christmas" else "theme"); self.haptics.play("launch")
            self.haptics.light_pulse("#ffffff", 900)
            log.info("Theme set to %s", key)
        elif name == "circle":
            orig = v.picker["orig"]
            v.close_picker()
            self._apply_look(key=orig)
            self.sounds.play("panel_close"); self.haptics.play("back")

    def reload_config(self):
        self.cfg = C.load()
        self.mapper.set_config(self.cfg)
        if not self.launcher.view.picker:
            self._apply_look()
        self.haptics.cfg = self.cfg
        self.remote.cfg = self.cfg
        self.sounds.enabled = bool(self.cfg.get("sounds", True)) and bool(self.sounds.paths)
        if str(C.config_path()) not in self.watcher.files():
            self.watcher.addPath(str(C.config_path()))
        log.info("Settings reloaded")

    def _scan_async(self):
        self._scan_time = time.monotonic()

        def work():
            try:
                g, a = collect(self.cfg)
            except Exception:
                log.exception("scan failed")
                return
            self.games_ready.emit(g, a)
            # then fill in missing cover art and logos (your own pictures, Epic's
            # catalog, the Steam store, and each brand's own site; all cached)
            changed = False
            mine = C.config_dir() / "logos"
            mine.mkdir(parents=True, exist_ok=True)
            epic = art_mod.epic_catalog() if any(it.extra.get("epic_id") for it in g) else {}
            for it in g + a:
                own = art_mod.user_logo(mine, it.name)
                if own:
                    if it.kind == "game" and not it.extra.get("launcher"):
                        it.image = own
                    else:
                        it.extra["logo"] = own
                        for k in ("_icon", "_bleed", "_accent"):
                            it.extra.pop(k, None)
                    it.extra["own"] = True
                    changed = True
            for it in g:
                if it.image or it.extra.get("launcher"):
                    continue
                art = art_mod.epic_art(self.art, epic, it.extra["epic_id"]) if it.extra.get("epic_id") else {}
                if not art.get("image"):
                    art = self.art.game_art(it.name)
                if art.get("image"):
                    it.image, it.hero = art["image"], art.get("hero") or it.hero
                    changed = True
            for it in g + a:
                if it.extra.get("own") or it.image:
                    continue
                t = it.target.lower()
                logo = self.art.site_icon(it.target) if t.startswith(("http://", "https://")) else \
                    art_mod.brand_logo(self.art, it.name)
                if logo:
                    it.extra["brand_logo"] = logo
                    for k in ("_icon", "_bleed", "_accent"):
                        it.extra.pop(k, None)
                    changed = True
            if changed:
                self.games_ready.emit(g, a)
        threading.Thread(target=work, daemon=True).start()

    def _set_games(self, games, apps):
        self.games, self.apps = games, apps
        log.info("Found %d games and %d apps", len(games), len(apps))
        if self.launcher.isVisible():
            self._set_tabs_keep()
        # load the first icons quietly in the background so the launcher opens instantly
        self._warm = [i for i in (games[:40] + apps[:60]) if i.icon_from and "_icon" not in i.extra]
        self._warm_timer = QTimer(self)
        self._warm_timer.timeout.connect(self._warm_one)
        self._warm_timer.start(15)

    def _warm_one(self):
        if not self._warm:
            self._warm_timer.stop()
            return
        if self.launcher.isVisible():
            return  # don't compete with the animation
        self.launcher.view._windows_icon(self._warm.pop(0), 0)

    def _make_tray(self):
        ip = _asset("app.ico")
        if ip:
            icon = QIcon(ip)
        else:
            pm = QPixmap(64, 64)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor(238, 241, 246)); p.setPen(Qt.NoPen)
            p.drawRoundedRect(4, 4, 56, 56, 16, 16)
            p.end()
            icon = QIcon(pm)
        self.tray = QSystemTrayIcon(icon)
        self.tray.setToolTip(f"PCStation {__version__} is open · right-click to quit")
        m = QMenu()
        for label, fn in (("Open home", self.open_launcher), ("Quick menu", self.toggle_quickmenu),
                          ("On-screen keyboard", self.toggle_keyboard),
                          ("Game mode on / off", self.toggle_pause),
                          ("Edit settings", lambda: winapi.open_target(str(C.config_path()))),
                          ("Open log", lambda: winapi.open_target(str(C.config_dir() / "pcstation.log")))):
            act = QAction(label, m); act.triggered.connect(fn); m.addAction(act)
        start = QAction("Start with Windows", m)
        start.setCheckable(True)
        start.setChecked(winapi.get_start_at_login())
        start.toggled.connect(winapi.set_start_at_login)
        m.addAction(start)
        m.addSeparator()
        q = QAction("Quit", m); q.triggered.connect(self.quit); m.addAction(q)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.open_launcher() if r == QSystemTrayIcon.Trigger else None)
        self._tray_menu = m
        self.tray.show()

    def quit(self):
        self._restore_console_windows()   # leave apps as normal windows again
        self.mapper.release_all()
        self.remote_engine.release_all()
        self.remote.stop()
        self.focus.stop_flag = True
        self.tray.hide()
        self.qapp.quit()


SYSTEM_BUTTONS = ("ps", "options")   # always open the quick menu (tap) or home (hold), whatever is showing


def _asset(name: str) -> str | None:
    """Path to a bundled file, both when run from source and from the .exe."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, "assets", name)
    return p if os.path.exists(p) else None


def _set_app_id():
    """So Windows groups the taskbar button under PCStation's own icon."""
    if winapi.IS_WIN:
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PCStation.App")
        except Exception:
            pass


def _first_name() -> str:
    n = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    return n.split(".")[0].split(" ")[0].capitalize()


def setup_logging():
    from logging.handlers import RotatingFileHandler
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = RotatingFileHandler(C.config_dir() / "pcstation.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stderr and "pythonw" not in (sys.executable or "").lower():
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)


def _send_to_running(argv) -> bool:
    """If this same version of PCStation is already running, hand it this
    command and return True. An older copy still running (which would keep
    showing the old version) is closed so this one can take over."""
    # before 1.6 the app was called Console Mode and answered to that name
    _replace_running("ConsoleMode", argv)
    return _replace_running("PCStation", argv)


def _replace_running(server: str, argv) -> bool:
    from PySide6.QtNetwork import QLocalSocket
    sock = QLocalSocket()
    sock.connectToServer(server)
    if not sock.waitForConnected(300):
        return False
    sock.write(f"hello {__version__} {' '.join(argv) or '--launcher'}".encode())
    sock.waitForBytesWritten(300)
    reply = ""
    if sock.waitForReadyRead(900):
        reply = bytes(sock.readAll()).decode(errors="ignore")
    sock.disconnectFromServer()
    if reply.strip() == f"v {__version__}":
        return True
    log.info("An older copy is running (%s); replacing it", reply.strip() or "no answer")
    if not reply:
        winapi.stop_old_copies()      # versions before 1.4 can't be asked to quit
    import time as _t
    for _ in range(30):               # wait until the old copy has let go
        probe = QLocalSocket()
        probe.connectToServer(server)
        if not probe.waitForConnected(100):
            break
        probe.disconnectFromServer()
        _t.sleep(0.1)
    else:
        winapi.stop_old_copies()
    return False


def _listen(app: "ConsoleApp"):
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer("PCStation")
    server = QLocalServer(app)
    server.listen("PCStation")

    def on_conn():
        c = server.nextPendingConnection()
        if c is None:
            return
        def read():
            cmd = bytes(c.readAll()).decode(errors="ignore")
            if cmd.startswith("hello "):
                c.write(f"v {__version__}".encode())
                c.flush()
                if cmd.split()[1] != __version__:
                    log.info("A different version (%s) is starting; handing over to it", cmd.split()[1])
                    QTimer.singleShot(150, app.quit)
                    return
            if "--learn" in cmd:
                app.open_remote_setup()
            elif "--launcher" in cmd:
                app.open_launcher()   # opening the app again brings the home screen back
            else:
                app.toast("PCStation is already open")
        c.readyRead.connect(read)
    server.newConnection.connect(on_conn)
    app._server = server


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    setup_logging()
    # smooth, vsynced drawing for the launcher
    from PySide6.QtGui import QSurfaceFormat
    fmt = QSurfaceFormat.defaultFormat()
    fmt.setSwapInterval(1)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qapp = QApplication(sys.argv[:1])
    if _send_to_running(argv):
        log.info("Already running; passed on %s", argv)
        return 0
    qapp.setQuitOnLastWindowClosed(False)
    qapp.setApplicationName("PCStation")
    icon_path = _asset("app.ico")
    if icon_path:
        qapp.setWindowIcon(QIcon(icon_path))
    _set_app_id()
    log.info("PCStation %s starting", __version__)
    app = ConsoleApp(qapp, background="--background" in argv)
    _listen(app)
    return qapp.exec()
