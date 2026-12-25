import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pcstation import config as C  # noqa: E402
from pcstation.actions import Actions, ButtonEngine, Output  # noqa: E402
from pcstation.games import parse_acf, parse_library_folders, scan_epic, scan_steam, scan_start_menu  # noqa: E402
from pcstation.mapper import DesktopMapper  # noqa: E402
from pcstation.remote import LearnSession, make_signature, match  # noqa: E402


class FakeOut(Output):
    def __init__(self):
        self.log = []

    def mouse_button(self, b, down): self.log.append(("mouse", b, down))
    def key(self, vk, down): self.log.append(("key", vk, down))
    def combo(self, vks): self.log.append(("combo", tuple(vks)))
    def text(self, s): self.log.append(("text", s))
    def open(self, t): self.log.append(("open", t))
    def sleep(self): self.log.append(("sleep",))
    def lock(self): self.log.append(("lock",))
    def screen_off(self): self.log.append(("screenoff",))


class FakeHooks:
    def __init__(self): self.log = []
    def open_launcher(self): self.log.append("open")
    def toggle_launcher(self): self.log.append("launcher")
    def toggle_quickmenu(self): self.log.append("quick")
    def toggle_keyboard(self): self.log.append("keyboard")
    def toggle_pause(self): self.log.append("pause")
    def toggle_remote_mouse(self): self.log.append("rmouse")
    def show_hold(self, label, f): self.log.append(("hold", round(f, 1)))
    def hide_hold(self): self.log.append("hidehold")
    def toast(self, t): self.log.append(("toast", t))


class Clock:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t


class FakePointer:
    def __init__(self): self.moves, self.wheels = [], []
    def move(self, dx, dy): self.moves.append((dx, dy))
    def wheel(self, v, h): self.wheels.append((v, h))


def make(cfg=None):
    out, hooks, clock = FakeOut(), FakeHooks(), Clock()
    acts = Actions(hooks, out)
    eng = ButtonEngine(acts, clock)
    ptr = FakePointer()
    m = DesktopMapper(cfg or C._merge(C.DEFAULTS, {}), eng, ptr, clock)
    return m, out, hooks, clock, ptr


def test_mouse_button_held_until_release():
    m, out, *_ = make()
    m.button("cross", True)
    m.button("cross", False)
    assert out.log == [("mouse", "left", True), ("mouse", "left", False)]


def test_ps_tap_and_hold():
    m, out, hooks, clock, _ = make()
    m.button("ps", True); clock.t += 0.2; m.tick(0.01); m.button("ps", False)
    assert hooks.log == ["quick"]
    hooks.log.clear()
    m.button("ps", True); clock.t += 0.5; m.tick(0.01); m.button("ps", False)
    assert hooks.log == ["open"]  # hold opens home and never closes it


def test_paused_ignores_everything_but_ps():
    m, out, hooks, clock, ptr = make()
    m.paused = True
    m.button("cross", True); m.touch(0, 0.5, 0.5, "down"); m.touch(0, 0.6, 0.5, "move")
    assert out.log == [] and ptr.moves == []
    m.button("ps", True); clock.t += 0.1; m.button("ps", False)
    assert hooks.log == ["quick"]


def test_arrow_repeat():
    m, out, hooks, clock, _ = make()
    m.button("dpad_down", True)
    clock.t += 0.41; m.tick(0.01)
    clock.t += 0.06; m.tick(0.01)
    m.button("dpad_down", False)
    downs = [e for e in out.log if e[0] == "key" and e[2]]
    assert len(downs) == 3 and out.log[-1] == ("key", 0x28, False)


def test_touchpad_moves_cursor_and_two_finger_scrolls():
    m, out, hooks, clock, ptr = make()
    m.touch(0, 0.50, 0.50, "down")
    clock.t += 0.01
    m.touch(0, 0.52, 0.50, "move")
    assert ptr.moves and ptr.moves[-1][0] > 20 and ptr.moves[-1][1] == 0
    m.touch(1, 0.60, 0.50, "down")
    for k in range(1, 6):
        clock.t += 0.01
        m.touch(0, 0.52, 0.50 - 0.02 * k, "move")
        m.touch(1, 0.60, 0.50 - 0.02 * k, "move")
    assert ptr.wheels, "two fingers should scroll"
    assert all(v < 0 for v, h in ptr.wheels)  # natural scroll: fingers up -> page down


def test_two_finger_click_is_right_click():
    m, out, hooks, clock, ptr = make()
    m.touch(0, 0.3, 0.5, "down"); m.touch(1, 0.6, 0.5, "down")
    m.button("touchpad", True); m.button("touchpad", False)
    assert out.log == [("mouse", "right", True), ("mouse", "right", False)]
    m.touch(1, 0.6, 0.5, "up")
    m.button("touchpad", True); m.button("touchpad", False)
    assert out.log[-2:] == [("mouse", "left", True), ("mouse", "left", False)]


def test_stick_moves_mouse_and_triggers_act_as_buttons():
    m, out, hooks, clock, ptr = make()
    m.axis("leftx", 1.0)
    m.tick(0.016)
    assert ptr.moves and ptr.moves[-1][0] > 10
    m.axis("l2", 0.9); m.axis("l2", 0.1)
    assert ("key", 0xA6, True) in out.log and ("key", 0xA6, False) in out.log


def test_actions_parse():
    out, hooks = FakeOut(), FakeHooks()
    a = Actions(hooks, out)
    a.run("keys:ctrl+shift+tab"); a.run("media:playpause"); a.run("url:https://x.test"); a.run("power:sleep")
    a.run("keys:nope+zz")
    assert out.log[0] == ("combo", (0x11, 0x10, 0x09))
    assert out.log[1] == ("combo", (0xB3,))
    assert ("open", "https://x.test") in out.log and ("sleep",) in out.log
    assert hooks.log[-1][0] == "toast"


def test_hold_to_confirm_sleep():
    out, hooks, clock = FakeOut(), FakeHooks(), Clock()
    eng = ButtonEngine(Actions(hooks, out), clock)
    b = C.DEFAULTS["remote"]["buttons"]["ps"]
    eng.down("ps", b); clock.t += 1.0; eng.tick(); eng.up("ps")
    assert ("sleep",) not in out.log and "launcher" in hooks.log
    assert any(isinstance(e, tuple) and e[0] == "hold" for e in hooks.log)
    hooks.log.clear(); out.log.clear()
    eng.down("ps", b); clock.t += 2.05; eng.tick(); eng.up("ps")
    assert ("sleep",) in out.log and "launcher" not in hooks.log


def test_released_early_taps():
    out, hooks, clock = FakeOut(), FakeHooks(), Clock()
    eng = ButtonEngine(Actions(hooks, out), clock)
    eng.down("ps", C.DEFAULTS["remote"]["buttons"]["ps"]); clock.t += 0.3; eng.tick(); eng.up("ps")
    assert hooks.log[-1] == "launcher" and ("sleep",) not in out.log


# ---------------------------------------------------------------- remote

def test_signature_and_match():
    idle = [1, 0, 0, 0, 0x55]
    press = [1, 0, 0x24, 0, 0x55]
    sig = make_signature(press, idle, idle, noisy=set())
    assert sig == {"rid": 1, "bytes": {"2": 0x24}}
    sigs = {"netflix": {**sig, "dev": "d"}, "combo": {"rid": 1, "bytes": {"2": 0x24, "3": 1}, "dev": "d"}}
    assert match(press, sigs) == {"netflix"}
    assert match([1, 0, 0x24, 1, 0x55], sigs) == {"combo"}
    assert match([2, 0, 0x24, 0, 0], sigs) == set()


class FakeRemote:
    def __init__(self):
        self.learned = {"hid": {}, "keys": {}}
        self.on_raw = None
        self.listen_all = False
    def scan(self): pass


def test_learn_session_flow(monkeypatch):
    import pcstation.remote as R
    t = [0.0]
    monkeypatch.setattr(R.time, "monotonic", lambda: t[0])
    rem = FakeRemote()
    s = LearnSession(rem)
    s.arm("netflix")
    for k in range(5):  # idle chatter: byte 4 is a counter, so it is 'noisy'
        s.raw("hid", "054C:0CE7:000C:0001", [1, 0, 0, 0, k]); t[0] += 0.3
    t[0] += 0.1
    s.tick()
    assert s.state == "waiting"
    s.raw("hid", "054C:0CE7:000C:0001", [1, 0, 0, 0, 9])     # only noise: ignored
    assert s.state == "waiting"
    s.raw("hid", "054C:0CE7:000C:0001", [1, 0, 0x40, 0, 10])  # press
    s.raw("hid", "054C:0CE7:000C:0001", [1, 0, 0, 0, 11])     # release
    assert s.state == "done" and s.result["bytes"] == {"2": 0x40}
    s.save_result("netflix")
    assert rem.learned["hid"]["netflix"]["dev"] == "054C:0CE7:000C:0001"
    # a key-type button
    s.arm("playpause")
    s.raw("key", "keyboard", (0xB3, 0x22, True, True))
    assert s.result["type"] == "key" and s.result["vk"] == 0xB3


# ----------------------------------------------------------------- games

def test_steam_and_epic_and_start_menu(tmp_path):
    steam = tmp_path / "Steam"
    (steam / "steamapps").mkdir(parents=True)
    lib2 = tmp_path / "Lib2"
    (lib2 / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n "0"\n {\n  "path"  "%s"\n }\n "1"\n {\n  "path"  "%s"\n }\n}\n'
        % (str(steam).replace("\\", "\\\\"), str(lib2).replace("\\", "\\\\")))
    (steam / "steamapps" / "appmanifest_10.acf").write_text('"AppState"\n{\n "appid" "10"\n "name" "Counter-Strike"\n "LastPlayed" "50"\n}')
    (lib2 / "steamapps" / "appmanifest_228980.acf").write_text('"AppState"\n{\n "appid" "228980"\n "name" "Steamworks Common Redistributables"\n}')
    (lib2 / "steamapps" / "appmanifest_20.acf").write_text('"AppState"\n{\n "appid" "20"\n "name" "Hades"\n "LastPlayed" "99"\n}')
    art = steam / "appcache" / "librarycache" / "20"
    art.mkdir(parents=True)
    (art / "library_600x900.jpg").write_bytes(b"x")
    games = scan_steam(steam)
    assert [g.name for g in games] == ["Hades", "Counter-Strike"]
    assert games[0].target == "steam://rungameid/20" and games[0].image.endswith("library_600x900.jpg")

    epic = tmp_path / "Manifests"
    epic.mkdir()
    (epic / "a.item").write_text(json.dumps({"DisplayName": "Fortnite", "CatalogNamespace": "fn", "CatalogItemId": "id1",
                                             "AppName": "Fortnite", "AppCategories": ["public", "games"]}))
    (epic / "b.item").write_text(json.dumps({"DisplayName": "Some Plugin", "CatalogNamespace": "x", "CatalogItemId": "y",
                                             "AppName": "Z", "AppCategories": ["plugins"]}))
    eg = scan_epic(epic)
    assert len(eg) == 1 and eg[0].target.startswith("com.epicgames.launcher://apps/fn%3Aid1%3AFortnite")

    sm = tmp_path / "Programs"
    (sm / "Tools").mkdir(parents=True)
    (sm / "Spotify.lnk").write_text("")
    (sm / "Tools" / "Uninstall Tools.lnk").write_text("")
    assert [i.name for i in scan_start_menu([sm])] == ["Spotify"]


def test_parsers():
    assert parse_library_folders('"path"\t\t"D:\\\\Games\\\\Steam"') == ["D:\\Games\\Steam"]
    assert parse_acf('"appid" "5"\n"name" "X"')["name"] == "X"


def test_config_merge_keeps_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"controller": {"buttons": {"cross": "key:enter"}, "mouse_speed": 2}}))
    cfg = C.load(p)
    assert cfg["controller"]["buttons"]["cross"] == "key:enter"
    assert cfg["controller"]["buttons"]["circle"] == "key:esc"
    assert cfg["controller"]["mouse_speed"] == 2 and cfg["remote"]["enabled"] is False
    C.update("remote", ("buttons", "mic"), "keyboard", p)
    assert C.load(p)["remote"]["buttons"]["mic"] == "keyboard"
    assert C.load(p)["controller"]["buttons"]["cross"] == "key:enter"


def test_game_detection_and_app_order(tmp_path, monkeypatch):
    import pcstation.games as G
    sm = tmp_path / "Programs"
    (sm / "Riot Games").mkdir(parents=True)
    (sm / "Riot Games" / "VALORANT.lnk").write_bytes("C:\\Riot Games\\Riot Client\\RiotClientServices.exe".encode("utf-16-le"))
    (sm / "Epic Games Launcher.lnk").write_text("")
    (sm / "Discord Inc").mkdir()
    (sm / "Discord Inc" / "Discord.lnk").write_text("")
    (sm / "Audacity.lnk").write_text("")
    monkeypatch.setattr(G, "start_menu_dirs", lambda: [sm])
    monkeypatch.setattr(G, "scan_steam", lambda root=None: [])
    monkeypatch.setattr(G, "scan_epic", lambda d=None: [])
    cfg = C._merge(C.DEFAULTS, {})
    games, apps = G.collect(cfg)
    assert [g.name for g in games] == ["VALORANT", "Epic Games Launcher"]
    names = [a.name for a in apps]
    assert names[:4] == ["YouTube", "Netflix", "File Explorer", "Settings"]
    assert names.index("Discord") < names.index("Audacity")


def test_art_finder_parses_steam_and_site(tmp_path, monkeypatch):
    import pcstation.art as A
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 400
    calls = []

    def fake_get(url, limit=0):
        calls.append(url)
        if "storesearch" in url:
            return json.dumps({"items": [{"id": 1, "name": "Rocket League Sideswipe", "type": "app"},
                                         {"id": 252950, "name": "Rocket League®", "type": "app"}]}).encode()
        if "/252950/library_600x900_2x.jpg" in url or "/252950/library_hero.jpg" in url:
            return b"\xff\xd8\xff" + b"0" * 400
        if url == "https://www.example.com/":
            return b'<link rel="icon" href="/fav.ico"><link rel="apple-touch-icon" sizes="180x180" href="/touch.png">'
        if url.endswith("/touch.png"):
            return png
        return None
    monkeypatch.setattr(A, "_get", fake_get)
    f = A.ArtFinder(tmp_path)
    art = f.game_art("Rocket League")
    assert art["image"].endswith(".jpg") and art["hero"].endswith(".jpg")
    n = len(calls)
    assert f.game_art("Rocket League") == art and len(calls) == n   # cached
    assert f.site_icon("https://www.example.com/browse").endswith(".png")
    monkeypatch.setattr(A, "_get", lambda url, limit=0: None)
    g = A.ArtFinder(tmp_path / "x")
    assert g.game_art("Offline Game") == {} and "game:offline game" not in g.index


def test_old_settings_file_no_longer_freezes_ps(tmp_path):
    """Version 1 wrote every default into config.json, which froze PS = open/close home."""
    p = tmp_path / "config.json"
    old = json.loads(json.dumps(C.DEFAULTS))
    old["controller"]["buttons"]["ps"] = {"tap": "launcher", "hold": "pause_controls", "hold_time": 0.8}
    old["remote"]["enabled"] = True
    old["controller"]["mouse_speed"] = 3.5          # a real change of theirs
    old.pop("config_version", None)
    p.write_text(json.dumps(old))
    cfg = C.load(p)
    assert cfg["controller"]["buttons"]["ps"]["tap"] == "quickmenu"
    assert cfg["controller"]["buttons"]["ps"]["hold"] == "home"
    assert cfg["remote"]["enabled"] is False
    assert cfg["controller"]["mouse_speed"] == 3.5
    saved = json.loads(p.read_text())
    assert saved["config_version"] == C.CONFIG_VERSION and "ps" not in saved.get("controller", {}).get("buttons", {})
    assert C.load(p)["controller"]["mouse_speed"] == 3.5   # second load changes nothing


def test_themes_render_and_seasonal():
    from datetime import date
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage, QPainter
    from pcstation.ui import themes as TH
    QApplication.instance() or QApplication([])
    assert TH.seasonal(date(2026, 12, 21)) == "christmas" and TH.seasonal(date(2026, 10, 5)) == "spooky"
    assert TH.get("seasonal").key in TH.BY_KEY and TH.get("nope").key == "midnight"
    assert [k for k, _, _ in TH.choices()][0] == "seasonal" and len(TH.choices()) == len(TH.SCENES) + 1
    for sc in TH.SCENES:
        img = QImage(320, 180, QImage.Format_ARGB32_Premultiplied)
        q = QPainter(img); sc.back(q, 320, 180, 3.0, 180 / 1080); sc.front(q, 320, 180, 3.0, 180 / 1080); q.end()
        assert not sc.thumb(160, 90).isNull()


def test_theme_picker_moves_and_keeps_original():
    from PySide6.QtWidgets import QApplication
    from pcstation.ui.launcher import LauncherView
    QApplication.instance() or QApplication([])
    v = LauncherView()
    v.open_picker("aurora")
    assert v.picker_key() == "aurora"
    assert v.picker_move(1) and v.picker_key() != "aurora"
    while v.picker_move(1):
        pass
    assert not v.picker_move(1) and v.picker["orig"] == "aurora"
    v.close_picker()
    assert v.picker is None


def test_logo_sources(tmp_path):
    import base64
    from pcstation import art
    assert art.brand_site("VALORANT") == "playvalorant.com"
    assert art.brand_site("Call of Duty®: Black Ops 6") == "callofduty.com"
    assert art.brand_site("Some Unknown Tool") is None
    (tmp_path / "Discord.png").write_bytes(b"x")
    assert art.user_logo(tmp_path, "discord").endswith("Discord.png")
    cat = [{"id": "abc", "keyImages": [{"type": "DieselGameBoxTall", "url": "https://cdn.example/tall.jpg"},
                                       {"type": "Thumbnail", "url": "http://insecure/skip.jpg"}]}]
    f = tmp_path / "catcache.bin"
    f.write_bytes(base64.b64encode(json.dumps(cat).encode()))
    assert art.epic_catalog(f) == {"abc": [("DieselGameBoxTall", "https://cdn.example/tall.jpg")]}


def test_options_opens_menu_and_respects_game_mode():
    m, out, hooks, clock, _ = make()
    m.button("options", True); clock.t += 0.1; m.tick(0.01); m.button("options", False)
    assert hooks.log == ["quick"]
    hooks.log.clear()
    m.button("options", True); clock.t += 0.5; m.tick(0.01); m.button("options", False)
    assert hooks.log == ["open"]
    hooks.log.clear()
    m.paused = True                     # in a game, a tap of Options is the game's pause button
    m.button("options", True); clock.t += 0.1; m.tick(0.01); m.button("options", False)
    assert hooks.log == []
    m.button("options", True); clock.t += 0.7; m.tick(0.01); m.button("options", False)
    assert hooks.log == ["quick"]


def test_settings_come_over_from_console_mode(tmp_path, monkeypatch):
    """The app was called Console Mode before 1.6; its settings must survive the new name."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    old = tmp_path / "ConsoleMode"
    (old / "logos").mkdir(parents=True)
    (old / "logos" / "Discord.png").write_bytes(b"x")
    (old / "config.json").write_text(json.dumps({"config_version": C.CONFIG_VERSION, "look": {"theme": "aurora"}}))
    assert C.load()["look"]["theme"] == "aurora"
    new = tmp_path / "PCStation"
    assert (new / "logos" / "Discord.png").exists() and (old / "config.json").exists()
    C.update("look", "theme", "ember")
    assert C.load()["look"]["theme"] == "ember"          # copied once, never over newer changes
    assert json.loads((old / "config.json").read_text())["look"]["theme"] == "aurora"


def test_new_install_starts_clean(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert C.load()["look"]["theme"] == "seasonal" and (tmp_path / "PCStation" / "config.json").exists()
