"""Settings for PCStation.

The settings live in %APPDATA%\\PCStation\\config.json. Anything missing from
that file falls back to DEFAULTS below, so the file only needs the lines you
want to change. Remote buttons you teach the app are kept separately in
learned.json in the same folder.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
from pathlib import Path

log = logging.getLogger(__name__)

APP_NAME = "PCStation"
OLD_APP_NAME = "ConsoleMode"   # the app's name before version 1.6

# Action strings (see README "Actions" for the full list):
#   mouse:left|right|middle      key:<name>        keys:ctrl+shift+tab
#   text:<words>                 url:<address>     run:<program or file>
#   home (open the home screen)  launcher (open/close it)  quickmenu  keyboard  pause_controls  taskview
#   media:playpause|next|prev|stop   volume:up|down|mute
#   power:sleep|lock|screenoff   none
# A binding can also be {"tap": ..., "hold": ..., "hold_time": 0.8,
#   "confirm": "Keep holding to sleep"}.

DEFAULTS: dict = {
    "controller": {
        "buttons": {
            "cross": "mouse:left",
            "circle": "key:esc",
            "square": "key:enter",
            "triangle": "keyboard",
            "dpad_up": "key:up",
            "dpad_down": "key:down",
            "dpad_left": "key:left",
            "dpad_right": "key:right",
            "l1": "keys:ctrl+shift+tab",
            "r1": "keys:ctrl+tab",
            "l2": "key:browser_back",
            "r2": "key:browser_forward",
            "create": "taskview",
            "options": {"tap": "quickmenu", "hold": "home", "hold_time": 0.45},
            "l3": "key:win",
            "r3": "mouse:middle",
            "mic": "volume:mute",
            "ps": {"tap": "quickmenu", "hold": "home", "hold_time": 0.45},
            "touchpad_click": "mouse:left",
            "touchpad_click_two_fingers": "mouse:right",
        },
        "left_stick": "mouse",        # mouse | scroll | none
        "right_stick": "scroll",      # mouse | scroll | none
        "stick_deadzone": 0.15,
        "mouse_speed": 1.0,           # stick cursor speed
        "touchpad_speed": 1.0,
        "touchpad_acceleration": 1.0,
        "scroll_speed": 1.0,
        "natural_scroll": True,       # two fingers up = page moves up, like a laptop
        "tap_to_click": False,
        "lightbar": "theme",   # "theme" follows the home screen theme, or a colour like "#2f6bff"
        "rumble": True,               # haptic clicks and pulses
        "adaptive_triggers": True,    # a light click in L2/R2 while the home screen is open
        "pause_when_game_starts": True,
    },
    "remote": {
        "enabled": False,   # media remote support is switched off
        # Extra HID devices to listen to, as "VID:PID" hex, e.g. "054C:0CE7".
        "extra_devices": [],
        "buttons": {
            "ps": {"tap": "launcher", "hold": "power:sleep", "hold_time": 2.0,
                   "confirm": "Keep holding to sleep the PC"},
            "up": "key:up",
            "down": "key:down",
            "left": "key:left",
            "right": "key:right",
            "enter": "key:enter",
            "back": "key:esc",
            "options": "remote_mouse",
            "mic": "key:f",
            "playpause": "media:playpause",
            "rewind": "key:left",
            "fastforward": "key:right",
            "netflix": "url:https://www.netflix.com/browse",
            "youtube": "url:https://www.youtube.com",
            "spotify": "url:https://open.spotify.com",
            "disney": "url:https://www.disneyplus.com",
        },
    },
    "keyboard": {
        "auto_popup": True,   # show the keyboard when a text box gets focus (best effort)
    },
    "launcher": {
        "user_name": "",
        "scan_steam": True,
        "scan_epic": True,
        "scan_start_menu": True,
        "online_art": True,        # fetch cover art and logos for tiles that have none (cached)
        # Your own entries: {"name": "...", "target": "path, URL or steam://...",
        #                    "image": "optional picture path", "game": true}
        "games": [],
        "apps": [
            {"name": "YouTube", "target": "https://www.youtube.com"},
            {"name": "Netflix", "target": "https://www.netflix.com/browse"},
            {"name": "File Explorer", "target": "explorer.exe"},
            {"name": "Settings", "target": "ms-settings:"},
        ],
        "hidden": [],
    },
    "look": {
        # seasonal | midnight | christmas | aurora | sakura | autumn | fireflies | deepsea |
        # nebula | neonrain | synthwave | ember | spooky
        "theme": "seasonal",
        "brand_logos": True,   # use each app's and game's own logo from its website when there is one
        "console_launch": True,  # open apps full screen with no frame, and websites as app windows
    },
    "sounds": True,
    "gpu": True,   # draw the launcher with the graphics card (smoother); set false if it shows black
}


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / APP_NAME
    if not d.exists():
        d.mkdir(parents=True, exist_ok=True)
        bring_old_settings(Path(base) / OLD_APP_NAME, d)
    return d


def bring_old_settings(old: Path, new: Path) -> list[str]:
    """The app was called Console Mode before 1.6. Copy its settings over the
    first time PCStation runs, and leave the old folder as it was. Art and
    sounds are left out, because the app makes those again by itself."""
    done = []
    for name in ("config.json", "learned.json", "steam-tip-shown", "logos"):
        src = old / name
        try:
            if src.is_dir():
                shutil.copytree(src, new / name, dirs_exist_ok=True)
            elif src.is_file():
                shutil.copy2(src, new / name)
            else:
                continue
            done.append(name)
        except OSError as e:
            log.error("Could not bring over %s: %s", src, e)
    return done


def config_path() -> Path:
    return config_dir() / "config.json"


def learned_path() -> Path:
    return config_dir() / "learned.json"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "buttons":
            out[k] = _merge(out[k], v)
        elif k == "buttons" and isinstance(v, dict) and isinstance(out.get(k), dict):
            merged = dict(out[k])
            merged.update(v)
            out[k] = merged
        else:
            out[k] = copy.deepcopy(v)
    return out


CONFIG_VERSION = 3

# Values that earlier versions wrote into config.json by themselves. Version 1
# copied every default into the file, which froze old defaults (like the PS
# button closing the home screen). They are removed when the file is loaded.
OLD_DEFAULTS = {
    ("controller", "buttons", "ps"): [{"tap": "launcher", "hold": "pause_controls", "hold_time": 0.8},
                                      {"tap": "quickmenu", "hold": "launcher", "hold_time": 0.45}],
    ("remote", "enabled"): [True],
    ("controller", "lightbar"): ["#2f6bff"],
    ("controller", "buttons", "options"): ["mouse:right"],
}


def _leaves(d: dict, prefix=()):
    for k, v in d.items():
        if isinstance(v, dict) and k != "ps" and not (prefix and prefix[-1] == "buttons"):
            yield from _leaves(v, prefix + (k,))
        else:
            yield prefix + (k,), v


def _get(d: dict, path):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def _drop(d: dict, path) -> None:
    node = d
    for k in path[:-1]:
        node = node.get(k)
        if not isinstance(node, dict):
            return
    node.pop(path[-1], None)
    # tidy empty sections
    for i in range(len(path) - 1, 0, -1):
        parent = _get(d, path[:i - 1]) if i > 1 else d
        if isinstance(parent, dict) and parent.get(path[i - 1]) == {}:
            parent.pop(path[i - 1])


def migrate(user: dict) -> tuple[dict, bool]:
    """Keep only what the person actually changed."""
    if user.get("config_version", 1) >= CONFIG_VERSION:
        return user, False
    out = copy.deepcopy(user)
    for path, value in list(_leaves(user)):
        if path == ("config_version",):
            continue
        if value == _get(DEFAULTS, path) or value in OLD_DEFAULTS.get(path, []):
            _drop(out, path)
    out["config_version"] = CONFIG_VERSION
    return out, True


def load(path: Path | None = None) -> dict:
    path = path or config_path()
    user: dict = {}
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            log.error("Could not read %s (%s); using defaults", path, e)
        else:
            user, changed = migrate(user)
            if changed:
                log.info("Settings file tidied: kept only your own changes")
                try:
                    path.write_text(json.dumps(user, indent=2), encoding="utf-8")
                except OSError:
                    pass
    else:
        save_defaults(path)
    return _merge(DEFAULTS, user)


def save_defaults(path: Path | None = None) -> None:
    """Start the settings file with nothing in it but a version number, and put a
    full reference copy of the defaults beside it to read (not edit)."""
    path = path or config_path()
    try:
        path.write_text(json.dumps({"config_version": CONFIG_VERSION}, indent=2), encoding="utf-8")
        (path.parent / "defaults-reference.json").write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
    except OSError as e:
        log.error("Could not write %s: %s", path, e)


def update(section: str, key: str, value, path: Path | None = None) -> None:
    """Change one setting in the user's file, keeping everything else."""
    path = path or config_path()
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError:
            data = {}
    data.setdefault(section, {})
    if isinstance(key, tuple):
        node = data[section]
        for part in key[:-1]:
            node = node.setdefault(part, {})
        node[key[-1]] = value
    else:
        data[section][key] = value
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_learned(path: Path | None = None) -> dict:
    path = path or learned_path()
    if not path.exists():
        return {"hid": {}, "keys": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("hid", {})
        data.setdefault("keys", {})
        return data
    except (OSError, ValueError) as e:
        log.error("Could not read %s: %s", path, e)
        return {"hid": {}, "keys": {}}


def save_learned(data: dict, path: Path | None = None) -> None:
    path = path or learned_path()
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
