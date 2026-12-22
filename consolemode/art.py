"""Finds cover art and logos online for tiles that have no good picture on the PC.

- Games: looks the name up in the Steam store (works for most PC games, even
  ones you got elsewhere) and saves the tall cover and wide background.
- Web apps (YouTube, Netflix…): saves the site's own app icon.
Everything is cached in %APPDATA%\\ConsoleMode\\art, so each lookup happens once.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ConsoleMode/1.0"
TIMEOUT = 8


def _get(url: str, limit: int = 4_000_000) -> bytes | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            if r.status != 200:
                return None
            return r.read(limit)
    except Exception as e:
        log.debug("fetch %s failed: %s", url, e)
        return None


def _norm(s: str) -> str:
    s = s.lower().replace("&", "and")
    s = re.sub(r"[™®©:'’\-–—!.,]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _is_image(data: bytes | None) -> bool:
    if not data or len(data) < 200:
        return False
    return data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] == b"RIFF" \
        or data[:4] == b"\x00\x00\x01\x00"


class ArtFinder:
    def __init__(self, folder: Path, enabled: bool = True):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.enabled = enabled
        self.index_path = folder / "index.json"
        try:
            self.index = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.index = {}
        self.lock = threading.Lock()

    def _save_index(self):
        with self.lock:
            try:
                self.index_path.write_text(json.dumps(self.index, indent=1), encoding="utf-8")
            except OSError:
                pass

    def _file(self, key: str, data: bytes) -> str:
        ext = ".png" if data[:4] == b"\x89PNG" else ".ico" if data[:4] == b"\x00\x00\x01\x00" else ".jpg"
        p = self.folder / (hashlib.md5(key.encode()).hexdigest()[:16] + ext)
        p.write_bytes(data)
        return str(p)

    # ------------------------------------------------------------- games
    def game_art(self, name: str) -> dict:
        """{'image': path, 'hero': path} or {} — cached, including misses."""
        key = "game:" + _norm(name)
        if key in self.index:
            return self.index[key]
        if not self.enabled:
            return {}
        out = {}
        q = urllib.parse.quote(name)
        raw = _get(f"https://store.steampowered.com/api/storesearch/?term={q}&cc=US&l=english")
        appid = None
        if raw:
            try:
                items = json.loads(raw).get("items", [])
            except ValueError:
                items = []
            want = _norm(name)
            for it in items:
                if _norm(it.get("name", "")) == want:
                    appid = it.get("id")
                    break
            if appid is None:
                for it in items:  # 'Rocket League®' vs 'Rocket League', 'X: Game of the Year'
                    n = _norm(it.get("name", ""))
                    if n.startswith(want + " ") and it.get("type") == "app":
                        appid = it.get("id")
                        break
        if appid:
            for kind, names in (("image", ["library_600x900_2x.jpg", "library_600x900.jpg", "header.jpg"]),
                                ("hero", ["library_hero.jpg"])):
                for fn in names:
                    for host in ("https://shared.akamai.steamstatic.com/store_item_assets/steam/apps",
                                 "https://cdn.cloudflare.steamstatic.com/steam/apps"):
                        data = _get(f"{host}/{appid}/{fn}")
                        if _is_image(data):
                            out[kind] = self._file(f"{key}:{kind}", data)
                            break
                    if kind in out:
                        break
        if raw is None:
            return out  # offline: try again next time instead of remembering a miss
        self.index[key] = out
        self._save_index()
        return out

    # -------------------------------------------------------------- sites
    def site_icon(self, url: str) -> str | None:
        host = urllib.parse.urlparse(url).netloc or url
        key = "site:" + host.lower()
        if key in self.index:
            return self.index[key] or None
        if not self.enabled:
            return None
        best = None
        page = _get(f"https://{host}/", 600_000)
        cands = []
        if page:
            html = page.decode("utf-8", "ignore")
            for m in re.finditer(r"<link\b[^>]*>", html, re.I):
                tag = m.group(0)
                rel = re.search(r'rel=["\']([^"\']+)', tag, re.I)
                href = re.search(r'href=["\']([^"\']+)', tag, re.I)
                if not rel or not href:
                    continue
                r = rel.group(1).lower()
                if "apple-touch-icon" in r or "icon" in r.split():
                    size = re.search(r'sizes=["\'](\d+)x', tag, re.I)
                    score = int(size.group(1)) if size else (180 if "apple" in r else 32)
                    if href.group(1).endswith(".svg"):
                        continue
                    cands.append((score, urllib.parse.urljoin(f"https://{host}/", href.group(1))))
        cands.sort(reverse=True)
        cands.append((0, f"https://{host}/apple-touch-icon.png"))
        cands.append((0, f"https://www.google.com/s2/favicons?domain={host}&sz=256"))
        for _, u in cands:
            data = _get(u, 2_000_000)
            if _is_image(data):
                best = self._file(key, data)
                break
        if best is None and page is None:
            return None  # offline: try again next time
        self.index[key] = best or ""
        self._save_index()
        return best


# ------------------------------------------------------------ brand logos
# Official sites for popular apps and for games that aren't on Steam. The
# site's own app icon is used as the tile's logo (the same icon a phone shows).
BRANDS = {
    # chat and social
    "discord": "discord.com", "whatsapp": "whatsapp.com", "telegram": "telegram.org", "signal": "signal.org",
    "slack": "slack.com", "microsoft teams": "teams.microsoft.com",
    "zoom": "zoom.us", "skype": "skype.com", "messenger": "messenger.com", "instagram": "instagram.com",
    "tiktok": "tiktok.com", "twitter": "x.com", "facebook": "facebook.com", "reddit": "reddit.com",
    "snapchat": "snapchat.com", "linkedin": "linkedin.com",
    # music and video
    "spotify": "spotify.com", "youtube": "youtube.com",
    "netflix": "netflix.com", "disney+": "disneyplus.com", "disney plus": "disneyplus.com",
    "prime video": "primevideo.com", "amazon prime video": "primevideo.com", "twitch": "twitch.tv",
    "crunchyroll": "crunchyroll.com", "apple music": "music.apple.com", "apple tv": "tv.apple.com", "vlc media player": "videolan.org", "vlc": "videolan.org", "plex": "plex.tv",
    "obs studio": "obsproject.com", "obs": "obsproject.com", "soundcloud": "soundcloud.com", "tidal": "tidal.com",
    "kick": "kick.com", "hulu": "hulu.com", "paramount+": "paramountplus.com",
    # browsers "brave": "brave.com", "opera": "opera.com", "vivaldi": "vivaldi.com", "arc": "arc.net",
    # launchers and gaming tools
    "steam": "store.steampowered.com", "epic games launcher": "epicgames.com", "riot client": "riotgames.com",
    "battle.net": "battle.net", "ea": "ea.com", "ea app": "ea.com", "ubisoft connect": "ubisoft.com",
    "gog galaxy": "gog.com", "xbox": "xbox.com", "rockstar games launcher": "rockstargames.com",
    "amazon games": "gaming.amazon.com",
    "medal": "medal.tv", "overwolf": "overwolf.com", "curseforge": "curseforge.com", "playnite": "playnite.link",
    "parsec": "parsec.app", "moonlight": "moonlight-stream.org", "ds4windows": "ds4-windows.com",
    "logitech g hub": "logitechg.com", "razer synapse": "razer.com", "corsair icue": "corsair.com",
    "steelseries gg": "steelseries.com",
    # games that aren't on Steam (or not under the same name)
    "valorant": "playvalorant.com", "league of legends": "leagueoflegends.com",
    "legends of runeterra": "playruneterra.com", "teamfight tactics": "teamfighttactics.leagueoflegends.com",
    "fortnite": "fortnite.com", "minecraft": "minecraft.net", "minecraft launcher": "minecraft.net",
    "roblox": "roblox.com", "roblox player": "roblox.com", "overwatch": "overwatch.blizzard.com",
    "overwatch 2": "overwatch.blizzard.com", "world of warcraft": "worldofwarcraft.blizzard.com",
    "diablo iv": "diablo4.blizzard.com", "hearthstone": "hearthstone.blizzard.com",
    "call of duty": "callofduty.com", "genshin impact": "genshin.hoyoverse.com",
    "honkai star rail": "hsr.hoyoverse.com", "zenless zone zero": "zenless.hoyoverse.com",
    "rocket league": "rocketleague.com", "fall guys": "fallguys.com", "osu!": "osu.ppy.sh", "osu": "osu.ppy.sh",
    # work and tools
    "visual studio code": "code.visualstudio.com", "vs code": "code.visualstudio.com",
    "notion": "notion.so", "obsidian": "obsidian.md", "figma": "figma.com", "canva": "canva.com", "outlook": "outlook.com", "onenote": "onenote.com",
    "onedrive": "onedrive.com", "google drive": "drive.google.com", "dropbox": "dropbox.com",
    "chatgpt": "chatgpt.com", "claude": "claude.ai", "github desktop": "desktop.github.com",
    "davinci resolve": "blackmagicdesign.com", "blender": "blender.org", "gimp": "gimp.org",
    "audacity": "audacityteam.org", "7-zip": "7-zip.org", "winrar": "win-rar.com",
    "nordvpn": "nordvpn.com", "proton vpn": "protonvpn.com", "bitwarden": "bitwarden.com",
    "1password": "1password.com", "anydesk": "anydesk.com", "teamviewer": "teamviewer.com",
}


def brand_site(name: str) -> str | None:
    n = _norm(name)
    if n in BRANDS:
        return BRANDS[n]
    for key in sorted(BRANDS, key=len, reverse=True):   # 'Call of Duty®: Black Ops 6' -> call of duty
        if len(key) > 3 and (n.startswith(key + " ") or n.startswith(key + ":")):
            return BRANDS[key]
    return None


def _site_icon_for(finder: "ArtFinder", site: str) -> str | None:
    host = site.partition("/")[0]   # a product page on a shared domain uses the domain's icon
    return finder.site_icon("https://" + host)


def brand_logo(finder: "ArtFinder", name: str) -> str | None:
    site = brand_site(name)
    return _site_icon_for(finder, site) if site else None


# ------------------------------------------------------- Epic's own art
def epic_catalog(path: Path | None = None) -> dict:
    """Epic keeps a local copy of its store catalog with links to each game's
    cover art. Returns {catalog item id: [(type, url), ...]}."""
    import base64
    import os
    path = path or Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Epic" / "EpicGamesLauncher" / \
        "Data" / "Catalog" / "catcache.bin"
    try:
        data = json.loads(base64.b64decode(path.read_bytes()))
    except (OSError, ValueError):
        return {}
    out = {}
    for entry in data if isinstance(data, list) else []:
        if isinstance(entry, dict) and entry.get("id"):
            out[entry["id"]] = [(k.get("type", ""), k.get("url", "")) for k in entry.get("keyImages", [])
                                if isinstance(k, dict) and k.get("url", "").startswith("https://")]
    return out


EPIC_TALL = ("DieselGameBoxTall", "OfferImageTall", "DieselStoreFrontTall", "Thumbnail")
EPIC_WIDE = ("DieselGameBox", "OfferImageWide", "DieselStoreFrontWide", "featuredMedia")


def epic_art(finder: "ArtFinder", catalog: dict, cid: str) -> dict:
    key = "epic:" + cid
    if key in finder.index:
        return finder.index[key]
    imgs = catalog.get(cid) or []
    if not imgs or not finder.enabled:
        return {}
    out = {}
    for kind, order in (("image", EPIC_TALL), ("hero", EPIC_WIDE)):
        for want in order:
            url = next((u for t, u in imgs if t == want), None)
            data = _get(url) if url else None
            if _is_image(data):
                out[kind] = finder._file(f"{key}:{kind}", data)
                break
    if out:
        finder.index[key] = out
        finder._save_index()
    return out


# ------------------------------------------------------- your own pictures
def user_logo(folder: Path, name: str) -> str | None:
    """A picture you put in %APPDATA%\\ConsoleMode\\logos named like the app
    (for example 'Discord.png') always wins."""
    want = _norm(name)
    try:
        files = list(folder.iterdir())
    except OSError:
        return None
    for f in files:
        if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".ico", ".webp", ".bmp") and _norm(f.stem) == want:
            return str(f)
    return None
