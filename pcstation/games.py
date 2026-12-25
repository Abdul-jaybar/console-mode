"""Finds games and apps for the launcher: Steam, Epic, Start menu shortcuts,
plus anything listed in the settings."""
from __future__ import annotations

import glob
import json
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

SKIP_STEAM = re.compile(r"(redistributable|steamworks|proton|steam linux runtime|steamvr|"
                        r"dedicated server|soundtrack|sdk\b|benchmark)", re.I)
SKIP_LNK = re.compile(r"(uninstall|readme|read me|help|manual|documentation|website|"
                      r"release notes|license|support|on the web|\bfaq\b|debug|safe mode)", re.I)


@dataclass
class Item:
    name: str
    target: str = ""
    kind: str = "app"            # game | app | action
    image: str | None = None     # square/portrait cover art
    hero: str | None = None      # wide background art
    icon_from: str | None = None # file to take the Windows icon from
    action: str | None = None    # for built-in actions
    glyph: str | None = None     # icon drawn by the app for actions
    source: str = ""
    extra: dict = field(default_factory=dict)


# ------------------------------------------------------------------ Steam

def steam_root() -> Path | None:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = Path(winreg.QueryValueEx(k, "SteamPath")[0])
            if p.exists():
                return p
    except (OSError, ImportError):
        pass
    for guess in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        if Path(guess).exists():
            return Path(guess)
    return None


def parse_library_folders(text: str) -> list[str]:
    return [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', text)]


def parse_acf(text: str) -> dict:
    return dict(re.findall(r'^\s*"(\w+)"\s+"([^"]*)"', text, re.M))


def _steam_art(root: Path, appid: str, names: list[str]) -> str | None:
    cache = root / "appcache" / "librarycache"
    for n in names:
        for pattern in (f"{appid}_{n}", f"{appid}/{n}", f"{appid}/*/{n}"):
            hits = glob.glob(str(cache / pattern))
            if hits:
                return hits[0]
    return None


def scan_steam(root: Path | None = None) -> list[Item]:
    root = root or steam_root()
    if not root:
        return []
    libs = {str(root)}
    lf = root / "steamapps" / "libraryfolders.vdf"
    if lf.exists():
        libs.update(parse_library_folders(lf.read_text(encoding="utf-8", errors="ignore")))
    items, seen = [], set()
    for lib in libs:
        for acf in glob.glob(str(Path(lib) / "steamapps" / "appmanifest_*.acf")):
            try:
                d = parse_acf(Path(acf).read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            appid, name = d.get("appid"), d.get("name")
            if not appid or not name or appid in seen or SKIP_STEAM.search(name):
                continue
            seen.add(appid)
            items.append(Item(
                name=name, target=f"steam://rungameid/{appid}", kind="game", source="Steam",
                image=_steam_art(root, appid, ["library_600x900.jpg", "library_600x900_2x.jpg", "header.jpg"]),
                hero=_steam_art(root, appid, ["library_hero.jpg", "library_hero_2x.jpg"]),
                extra={"last": int(d.get("LastPlayed", d.get("LastUpdated", "0")) or 0)},
            ))
    items.sort(key=lambda i: -i.extra.get("last", 0))
    return items


# ------------------------------------------------------------------- Epic

def scan_epic(manifest_dir: Path | None = None) -> list[Item]:
    manifest_dir = manifest_dir or Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / \
        "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    items = []
    for f in glob.glob(str(manifest_dir / "*.item")):
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8", errors="ignore"))
        except (OSError, ValueError):
            continue
        if "games" not in [c.lower() for c in d.get("AppCategories", ["games"])]:
            continue
        ns, cid, app = d.get("CatalogNamespace"), d.get("CatalogItemId"), d.get("AppName")
        if not (ns and cid and app):
            continue
        exe = os.path.join(d.get("InstallLocation", ""), d.get("LaunchExecutable", ""))
        items.append(Item(
            name=d.get("DisplayName", app), kind="game", source="Epic",
            target=f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app}?action=launch&silent=true",
            icon_from=exe if os.path.exists(exe) else None,
            extra={"epic_id": cid},
        ))
    return items


# ------------------------------------------------------------- Start menu

def start_menu_dirs() -> list[Path]:
    out = []
    for env, sub in (("PROGRAMDATA", r"Microsoft\Windows\Start Menu\Programs"),
                     ("APPDATA", r"Microsoft\Windows\Start Menu\Programs")):
        base = os.environ.get(env)
        if base and Path(base, sub).exists():
            out.append(Path(base, sub))
    return out


GAME_PATH = re.compile(r"(riot games|riotclientservices|\\steamapps\\common|epic games\\|xboxgames|"
                       r"gog galaxy\\games|gog games|ubisoft game launcher\\games|\\ea games\\|"
                       r"battle\.net\\|blizzard|rockstar games\\|\\games\\)", re.I)
LAUNCHERS = re.compile(r"^(epic games launcher|steam|riot client|ea|ea app|origin|ubisoft connect|battle\.net|"
                       r"gog galaxy|xbox|rockstar games launcher|amazon games|playnite)$", re.I)
GAME_NAMES = re.compile(r"(valorant|league of legends|fortnite|minecraft|roblox|overwatch|apex legends|"
                        r"call of duty|genshin|honkai|rocket league|counter-strike|dota|fifa|ea sports|"
                        r"grand theft auto|gta|forza|halo|elden ring|cyberpunk|the sims|warzone|marvel rivals)", re.I)

# Apps people usually want near the front of the row
POPULAR = ["discord", "spotify", "google chrome", "chrome", "microsoft edge", "firefox", "brave", "opera",
           "netflix", "youtube", "whatsapp", "telegram", "microsoft teams", "teams", "zoom", "vlc media player",
           "obs studio", "file explorer", "settings", "xbox", "steam", "epic games launcher", "riot client"]


def _lnk_text(path: Path) -> str:
    try:
        raw = path.read_bytes()[:8192]
    except OSError:
        return ""
    return raw.decode("latin-1", "ignore") + raw.decode("utf-16-le", "ignore")


def classify(name: str, hint_text: str = "", folder: str = "") -> str:
    if LAUNCHERS.match(name.strip()):
        return "launcher"
    if GAME_NAMES.search(name) or GAME_PATH.search(hint_text) or GAME_PATH.search(folder + "\\"):
        return "game"
    return "app"


def scan_start_menu(dirs: list[Path] | None = None) -> list[Item]:
    items, seen = [], set()
    for d in dirs if dirs is not None else start_menu_dirs():
        for lnk in d.rglob("*.lnk"):
            name = lnk.stem
            if SKIP_LNK.search(name) or name.lower() in seen:
                continue
            seen.add(name.lower())
            kind = classify(name, _lnk_text(lnk), lnk.parent.name)
            items.append(Item(name=name, target=str(lnk), kind="game" if kind != "app" else "app",
                              icon_from=str(lnk), source="Launcher" if kind == "launcher" else
                              ("PC game" if kind == "game" else "Start menu"),
                              extra={"launcher": kind == "launcher"}))
    items.sort(key=lambda i: i.name.lower())
    return items


def scan_start_apps() -> list[Item]:
    """Every app in the Start menu's app list, Microsoft Store apps included."""
    if os.name != "nt":
        return []
    import subprocess
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"],
            capture_output=True, timeout=20, creationflags=0x08000000)  # no console window
        data = json.loads(out.stdout.decode("utf-8", "ignore") or "[]")
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        log.info("Start apps list unavailable: %s", e)
        return []
    if isinstance(data, dict):
        data = [data]
    logos = store_logos() if any("!" in (d.get("AppID") or "") for d in data) else {}
    items = []
    for d in data:
        name, appid = (d.get("Name") or "").strip(), (d.get("AppID") or "").strip()
        if not name or not appid or SKIP_LNK.search(name) or appid.lower().startswith(("http:", "https:")):
            continue
        if appid.lower().endswith((".txt", ".chm", ".pdf", ".url", ".html", ".htm")):
            continue
        target = "shell:AppsFolder\\" + appid
        kind = classify(name, appid)
        items.append(Item(name=name, target=target, kind="game" if kind != "app" else "app", icon_from=target,
                          source="Launcher" if kind == "launcher" else ("PC game" if kind == "game" else "App"),
                          extra={"launcher": kind == "launcher"}))
        fam = appid.split("!")[0] if "!" in appid else None
        if fam and fam in logos:
            items[-1].extra["logo"] = logos[fam]
    return items


def _best_asset(folder: Path, rel: str) -> str | None:
    """Store apps ship each logo at several sizes (Logo.scale-400.png,
    Logo.targetsize-256.png...). Pick the biggest real file."""
    rel = rel.replace("\\", "/")
    base = folder / rel
    stem, ext = base.stem, base.suffix or ".png"
    cands = []
    try:
        for f in base.parent.iterdir():
            n = f.name.lower()
            if not n.startswith(stem.lower()) or not n.endswith(ext.lower()):
                continue
            if "contrast-" in n or "altform-lightunplated" in n:
                continue
            m = re.search(r"(?:scale|targetsize)-(\d+)", n)
            size = int(m.group(1)) if m else 100
            if "targetsize" in n:
                size *= 4    # targetsize-256 is a full 256px icon, scale-400 of a 44px logo is 176px
            if "altform-unplated" in n:
                size += 1    # prefer the version without the coloured plate
            cands.append((size, str(f)))
    except OSError:
        return None
    return max(cands)[1] if cands else None


def store_logos() -> dict:
    """{package family name: path to its biggest logo} for Microsoft Store apps."""
    if os.name != "nt":
        return {}
    import subprocess
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-AppxPackage | Where-Object {-not $_.IsFramework} | "
             "Select-Object PackageFamilyName,InstallLocation | ConvertTo-Json -Compress"],
            capture_output=True, timeout=30, creationflags=0x08000000)
        data = json.loads(out.stdout.decode("utf-8", "ignore") or "[]")
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        log.info("Store app list unavailable: %s", e)
        return {}
    if isinstance(data, dict):
        data = [data]
    logos = {}
    for d in data:
        fam, loc = d.get("PackageFamilyName"), d.get("InstallLocation")
        if not fam or not loc:
            continue
        try:
            xml = (Path(loc) / "AppxManifest.xml").read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for attr in ("Square150x150Logo", "Square44x44Logo", "Logo"):
            m = re.search(attr + r'="([^"]+)"', xml)
            if m:
                best = _best_asset(Path(loc), m.group(1))
                if best:
                    logos[fam] = best
                    break
    return logos


def _popular_rank(item: Item) -> tuple:
    n = item.name.lower()
    for i, p in enumerate(POPULAR):
        if n == p or n.startswith(p + " "):
            return (0, i, n)
    return (1, 0, n)


# ----------------------------------------------------------------- all

def _custom(entries, kind) -> list[Item]:
    out = []
    for e in entries or []:
        if not isinstance(e, dict) or not e.get("name"):
            continue
        k = "game" if e.get("game", kind == "game") else "app"
        t = e.get("target", "")
        out.append(Item(name=e["name"], target=t, kind=k, image=e.get("image"),
                        hero=e.get("hero"), source="Yours",
                        icon_from=t if t and os.path.exists(t) else None))
    return out


def collect(cfg: dict) -> tuple[list[Item], list[Item]]:
    lc = cfg["launcher"]
    hidden = {h.lower() for h in lc.get("hidden", [])} | {"pcstation", "uninstall pcstation", "console mode", "uninstall console mode"}
    games = _custom(lc.get("games"), "game")
    apps = _custom(lc.get("apps"), "app")
    try:
        if lc.get("scan_steam", True):
            games += scan_steam()
        if lc.get("scan_epic", True):
            games += scan_epic()
    except Exception:
        log.exception("Game scan failed")
    found: list[Item] = []
    try:
        if lc.get("scan_start_menu", True):
            found = scan_start_menu()
            names = {i.name.lower() for i in found}
            found += [i for i in scan_start_apps() if i.name.lower() not in names]
    except Exception:
        log.exception("Start menu scan failed")
    known = {i.name.lower() for i in games + apps}
    for it in found:
        if it.name.lower() in known:
            continue
        known.add(it.name.lower())
        (games if it.kind == "game" else apps).append(it)
    # games first, launchers after them; apps: your list, then popular ones, then A to Z
    games.sort(key=lambda g: 1 if g.extra.get("launcher") else 0)
    custom = [a for a in apps if a.source == "Yours"]
    rest = sorted([a for a in apps if a.source != "Yours"], key=_popular_rank)
    apps = custom + rest
    games = [g for g in games if g.name.lower() not in hidden]
    apps = [a for a in apps if a.name.lower() not in hidden]
    return games, apps
