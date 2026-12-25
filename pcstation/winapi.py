"""Thin Windows helpers (ctypes, no extra packages).

On other systems every function is a harmless no-op, so the logic can be
tested anywhere.
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys

log = logging.getLogger(__name__)

IS_WIN = sys.platform == "win32"
MAGIC = 0x0C0FFEE5  # stamped on every input we inject, so our own hook can ignore it

VK = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "shift": 0x10,
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "pause": 0x13, "capslock": 0x14,
    "esc": 0x1B, "escape": 0x1B, "space": 0x20, "pageup": 0x21, "pagedown": 0x22,
    "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "insert": 0x2D, "delete": 0x2E, "del": 0x2E,
    "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C, "apps": 0x5D, "menu": 0x5D, "sleep": 0x5F,
    "browser_back": 0xA6, "browser_forward": 0xA7, "browser_refresh": 0xA8,
    "browser_home": 0xAC, "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "media_next": 0xB0, "media_prev": 0xB1, "media_stop": 0xB2, "media_playpause": 0xB3,
    "lshift": 0xA0, "rshift": 0xA1, "lctrl": 0xA2, "rctrl": 0xA3, "lalt": 0xA4, "ralt": 0xA5,
}
for _i in range(1, 25):
    VK[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK[_c] = ord(_c.upper())
for _d in "0123456789":
    VK[_d] = ord(_d)

EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E,
            0x5B, 0x5C, 0x5D, 0xA3, 0xA5, 0x6F, 0x90} | set(range(0xA6, 0xB8))

VK_NAMES = {v: k for k, v in reversed(list(VK.items()))}

if IS_WIN:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class GUITHREADINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                    ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND),
                    ("hwndMenuOwner", wintypes.HWND), ("hwndMoveSize", wintypes.HWND),
                    ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]

    user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    user32.SendInput.restype = wintypes.UINT
    LowLevelKeyboardProc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.SetWindowsHookExW.argtypes = (ctypes.c_int, LowLevelKeyboardProc, wintypes.HINSTANCE, wintypes.DWORD)
    user32.SetWindowsHookExW.restype = wintypes.HHOOK
    user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int)
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
    user32.MapVirtualKeyW.restype = wintypes.UINT
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
    KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, KEYEVENTF_SCANCODE = 1, 2, 4, 8
    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
    MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000

    def _send(*inputs):
        arr = (INPUT * len(inputs))(*inputs)
        n = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
        if n != len(inputs):
            log.debug("SendInput sent %d of %d (err %d)", n, len(inputs), ctypes.get_last_error())

    def _mouse(flags, dx=0, dy=0, data=0):
        i = INPUT(type=INPUT_MOUSE)
        i.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, MAGIC)
        return i

    def _key(vk, up=False):
        flags = KEYEVENTF_KEYUP if up else 0
        if vk in EXTENDED:
            flags |= KEYEVENTF_EXTENDEDKEY
        scan = user32.MapVirtualKeyW(vk, 0) & 0xFF
        i = INPUT(type=INPUT_KEYBOARD)
        i.ki = KEYBDINPUT(vk, scan, flags, 0, MAGIC)
        return i

    def _uni(code, up=False):
        i = INPUT(type=INPUT_KEYBOARD)
        i.ki = KEYBDINPUT(0, code, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, MAGIC)
        return i


def mouse_move(dx: int, dy: int) -> None:
    if IS_WIN and (dx or dy):
        _send(_mouse(MOUSEEVENTF_MOVE, int(dx), int(dy)))


def mouse_button(button: str, down: bool) -> None:
    if IS_WIN:
        flags = MOUSEEVENTF[button][0 if down else 1]
        _send(_mouse(flags))


def mouse_wheel(vertical: int = 0, horizontal: int = 0) -> None:
    """Positive vertical scrolls up (away from you); positive horizontal scrolls right."""
    if not IS_WIN:
        return
    if vertical:
        _send(_mouse(MOUSEEVENTF_WHEEL, data=int(vertical)))
    if horizontal:
        _send(_mouse(MOUSEEVENTF_HWHEEL, data=int(horizontal)))


def key(vk: int, down: bool) -> None:
    if IS_WIN:
        _send(_key(vk, up=not down))


def key_combo(vks: list[int]) -> None:
    """Press keys in order and let go in reverse, e.g. [CTRL, TAB]."""
    if IS_WIN and vks:
        _send(*[_key(v) for v in vks], *[_key(v, up=True) for v in reversed(vks)])


def type_text(text: str) -> None:
    if not IS_WIN:
        return
    for ch in text:
        if ch == "\n":
            key_combo([VK["enter"]])
            continue
        if ch == "\b":
            key_combo([VK["backspace"]])
            continue
        data = ch.encode("utf-16-le")
        units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
        _send(*[_uni(u) for u in units], *[_uni(u, up=True) for u in units])


def cursor_pos() -> tuple[int, int]:
    if not IS_WIN:
        return (0, 0)
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


# ---- power -------------------------------------------------------------------

def sleep_pc() -> None:
    if IS_WIN:
        ctypes.WinDLL("powrprof").SetSuspendState(False, True, False)


def lock_pc() -> None:
    if IS_WIN:
        user32.LockWorkStation()


def screen_off() -> None:
    if IS_WIN:
        HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER = 0xFFFF, 0x0112, 0xF170
        user32.PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2)


# ---- windows -----------------------------------------------------------------

def set_no_activate(hwnd: int) -> None:
    """Make a window that never steals keyboard focus (for the on-screen keyboard)."""
    if not IS_WIN:
        return
    GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOPMOST, WS_EX_TOOLWINDOW = -20, 0x08000000, 0x8, 0x80
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW)


def foreground_window() -> int:
    return int(user32.GetForegroundWindow() or 0) if IS_WIN else 0


def bring_to_front(hwnd: int) -> None:
    """Best effort: Windows only lets the app that got the last input take focus,
    so we nudge the mouse by zero first."""
    if not IS_WIN or not hwnd:
        return
    _send(_mouse(MOUSEEVENTF_MOVE, 0, 0))
    user32.ShowWindow(hwnd, 5)
    if not user32.SetForegroundWindow(hwnd):
        fg = user32.GetForegroundWindow()
        t1 = user32.GetWindowThreadProcessId(fg, None)
        t2 = kernel32.GetCurrentThreadId()
        user32.AttachThreadInput(t2, t1, True)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(t2, t1, False)


def caret_visible() -> bool:
    """True when the focused classic Windows control shows a text cursor."""
    if not IS_WIN:
        return False
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not user32.GetGUIThreadInfo(0, ctypes.byref(info)):
        return False
    return bool(info.hwndCaret)


def single_instance(name: str = "PCStationSingleInstance") -> bool:
    """Returns False if another copy is already running."""
    if not IS_WIN:
        return True
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, name)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


_mutex = None


# ---- keyboard hook -----------------------------------------------------------

class KeyboardHook:
    """Low-level keyboard hook. callback(vk, scan, extended, down) -> True to block the key.

    Needs a Windows message loop on the same thread (the Qt main thread has one).
    Keys we injected ourselves are passed straight through.
    """

    def __init__(self, callback):
        self.callback = callback
        self._hook = None
        self._proc = None

    def start(self) -> bool:
        if not IS_WIN or self._hook:
            return bool(self._hook)
        WH_KEYBOARD_LL, LLKHF_INJECTED, LLKHF_EXTENDED = 13, 0x10, 0x01

        def proc(n_code, w_param, l_param):
            try:
                if n_code == 0:
                    kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if not (kb.flags & LLKHF_INJECTED) and kb.dwExtraInfo != MAGIC:
                        down = w_param in (0x100, 0x104)
                        if self.callback(int(kb.vkCode), int(kb.scanCode),
                                         bool(kb.flags & LLKHF_EXTENDED), down):
                            return 1
            except Exception:  # never let an error break the user's keyboard
                log.exception("keyboard hook")
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        self._proc = LowLevelKeyboardProc(proc)
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            log.warning("Keyboard hook failed (err %d)", ctypes.get_last_error())
        return bool(self._hook)

    def stop(self) -> None:
        if IS_WIN and self._hook:
            user32.UnhookWindowsHookEx(self._hook)
        self._hook = None


# ---- start at login ----------------------------------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_command() -> str:
    if getattr(sys, "frozen", False):   # the installed PCStation.exe
        return f'"{sys.executable}" --background'
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        cand = exe[:-10] + "pythonw.exe"
        if os.path.exists(cand):
            exe = cand
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PCStation.pyw")
    return f'"{exe}" "{script}" --background'


def get_start_at_login() -> bool:
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            for name in ("PCStation", "ConsoleMode"):   # the second is the app's name before 1.6
                try:
                    winreg.QueryValueEx(k, name)
                    return True
                except OSError:
                    pass
    except OSError:
        pass
    return False


def set_start_at_login(on: bool) -> None:
    if not IS_WIN:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "PCStation", 0, winreg.REG_SZ, startup_command())
        for name in ("ConsoleMode",) if on else ("PCStation", "ConsoleMode"):
            try:
                winreg.DeleteValue(k, name)
            except OSError:
                pass


def open_target(target: str) -> None:
    """Open a file, program, folder or link the way double-clicking would."""
    log.info("Opening %s", target)
    if IS_WIN:
        try:
            os.startfile(target)  # type: ignore[attr-defined]
            return
        except OSError:
            subprocess.Popen(target, shell=True)
    else:
        subprocess.Popen(["xdg-open", target])


# ---- big icons ---------------------------------------------------------------

def jumbo_icon(path: str) -> int:
    """Returns an HICON for a file's largest Windows icon (up to 256x256), or 0.
    The caller must free it with destroy_icon()."""
    if not IS_WIN:
        return 0
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitialize(None)

        class SHFILEINFOW(ctypes.Structure):
            _fields_ = [("hIcon", wintypes.HICON), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                        ("szDisplayName", wintypes.WCHAR * 260), ("szTypeName", wintypes.WCHAR * 80)]

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        info = SHFILEINFOW()
        SHGFI_SYSICONINDEX, SHGFI_PIDL = 0x4000, 0x8
        shell32.SHGetFileInfoW.argtypes = (ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(SHFILEINFOW),
                                           wintypes.UINT, wintypes.UINT)
        shell32.SHGetFileInfoW.restype = ctypes.c_size_t
        if path.lower().startswith("shell:"):
            # Store apps and anything else from the Start menu's app list
            pidl = ctypes.c_void_p()
            shell32.SHParseDisplayName.argtypes = (wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                                                   wintypes.DWORD, ctypes.c_void_p)
            if shell32.SHParseDisplayName(path, None, ctypes.byref(pidl), 0, None) != 0 or not pidl.value:
                return 0
            ok = shell32.SHGetFileInfoW(pidl, 0, ctypes.byref(info), ctypes.sizeof(info),
                                        SHGFI_SYSICONINDEX | SHGFI_PIDL)
            ole32.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
            ole32.CoTaskMemFree(pidl)
        else:
            ok = shell32.SHGetFileInfoW(ctypes.c_wchar_p(path), 0, ctypes.byref(info), ctypes.sizeof(info),
                                        SHGFI_SYSICONINDEX)
        if not ok:
            return 0
        iid = GUID(0x46EB5926, 0x582E, 0x4017, (ctypes.c_ubyte * 8)(0x9F, 0xDF, 0xE8, 0x99, 0x8D, 0xAA, 0x09, 0x50))
        ppv = ctypes.c_void_p()
        SHIL_JUMBO = 4
        shell32.SHGetImageList.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        if shell32.SHGetImageList(SHIL_JUMBO, ctypes.byref(iid), ctypes.byref(ppv)) != 0 or not ppv.value:
            return 0
        vtbl = ctypes.cast(ppv, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        get_icon = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, wintypes.UINT,
                                      ctypes.POINTER(wintypes.HICON))(vtbl[10])
        release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtbl[2])
        hicon = wintypes.HICON()
        hr = get_icon(ppv, info.iIcon, 0x1, ctypes.byref(hicon))  # ILD_TRANSPARENT
        release(ppv)
        return int(hicon.value or 0) if hr == 0 else 0
    except Exception:
        log.debug("jumbo icon failed for %s", path, exc_info=True)
        return 0


def destroy_icon(hicon: int) -> None:
    if IS_WIN and hicon:
        user32.DestroyIcon.argtypes = (wintypes.HICON,)
        user32.DestroyIcon(hicon)


def icon_pixels(hicon: int):
    """Reads an HICON into (width, height, BGRA bytes, top-down), or None."""
    if not IS_WIN or not hicon:
        return None
    gdi32 = ctypes.WinDLL("gdi32")

    class ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                    ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                    ("bmWidthBytes", ctypes.c_long), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                    ("bmBits", ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    gdi32.GetObjectW.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p)
    gdi32.GetDIBits.argtypes = (wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
    gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
    user32.GetDC.argtypes = (wintypes.HWND,)
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
    user32.GetIconInfo.argtypes = (wintypes.HICON, ctypes.c_void_p)
    ii = ICONINFO()
    if not user32.GetIconInfo(wintypes.HICON(hicon), ctypes.byref(ii)):
        return None
    try:
        if not ii.hbmColor:
            return None
        bm = BITMAP()
        gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(bm), ctypes.byref(bm))
        w, h = bm.bmWidth, bm.bmHeight
        hdr = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = (ctypes.c_ubyte * (w * h * 4))()
        hdc = user32.GetDC(None)
        gdi32.GetDIBits(hdc, ii.hbmColor, 0, h, buf, ctypes.byref(hdr), 0)
        data = bytearray(buf)
        if not any(data[3::4]):  # old icon without alpha: use the mask
            mbuf = (ctypes.c_ubyte * (w * h * 4))()
            gdi32.GetDIBits(hdc, ii.hbmMask, 0, h, mbuf, ctypes.byref(hdr), 0)
            for i in range(0, len(data), 4):
                data[i + 3] = 0 if mbuf[i] else 255
        user32.ReleaseDC(None, hdc)
        return w, h, bytes(data)
    finally:
        if ii.hbmColor:
            gdi32.DeleteObject(ii.hbmColor)
        if ii.hbmMask:
            gdi32.DeleteObject(ii.hbmMask)


def _bitmap_pixels(hbm):
    """(w, h, BGRA bytes) from an HBITMAP, top-down."""
    gdi32 = ctypes.WinDLL("gdi32")

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                    ("bmWidthBytes", ctypes.c_long), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                    ("bmBits", ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    gdi32.GetObjectW.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p)
    gdi32.GetDIBits.argtypes = (wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
    user32.GetDC.argtypes = (wintypes.HWND,)
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
    bm = BITMAP()
    if not gdi32.GetObjectW(hbm, ctypes.sizeof(bm), ctypes.byref(bm)):
        return None
    w, h = bm.bmWidth, abs(bm.bmHeight)
    if w <= 0 or h <= 0:
        return None
    hdr = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = (ctypes.c_ubyte * (w * h * 4))()
    hdc = user32.GetDC(None)
    got = gdi32.GetDIBits(hdc, hbm, 0, h, buf, ctypes.byref(hdr), 0)
    user32.ReleaseDC(None, hdc)
    if not got:
        return None
    data = bytearray(buf)
    if not any(data[3::4]):
        data[3::4] = b"\xff" * (w * h)
    return w, h, bytes(data)


def shell_image(path: str, size: int = 256):
    """The icon Windows itself shows for a file, shortcut or Start menu app,
    at up to `size` pixels: (w, h, premultiplied BGRA bytes) or None."""
    if not IS_WIN:
        return None
    try:
        shell32 = ctypes.WinDLL("shell32")
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitialize(None)

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

        iid = GUID(0xBCC18B79, 0xBA16, 0x442F, (ctypes.c_ubyte * 8)(0x80, 0xC4, 0x8A, 0x59, 0xC3, 0x0C, 0x46, 0x3B))
        shell32.SHCreateItemFromParsingName.argtypes = (wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                                        ctypes.POINTER(ctypes.c_void_p))
        shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
        ppv = ctypes.c_void_p()
        if shell32.SHCreateItemFromParsingName(path, None, ctypes.byref(iid), ctypes.byref(ppv)) != 0 or not ppv.value:
            return None
        vtbl = ctypes.cast(ppv, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        get_image = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, SIZE, ctypes.c_int,
                                       ctypes.POINTER(wintypes.HBITMAP))(vtbl[3])
        release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtbl[2])
        hbm = wintypes.HBITMAP()
        SIIGBF_BIGGERSIZEOK, SIIGBF_ICONONLY = 0x1, 0x4
        hr = get_image(ppv, SIZE(size, size), SIIGBF_ICONONLY | SIIGBF_BIGGERSIZEOK, ctypes.byref(hbm))
        release(ppv)
        if hr != 0 or not hbm.value:
            return None
        try:
            return _bitmap_pixels(hbm)
        finally:
            gdi32 = ctypes.WinDLL("gdi32")
            gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
            gdi32.DeleteObject(hbm)
    except Exception:
        log.debug("shell image failed for %s", path, exc_info=True)
        return None


def window_title(hwnd: int) -> str:
    if not IS_WIN or not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 256)
    return buf.value


def restart_pc() -> None:
    if IS_WIN:
        subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=0x08000000)


def shutdown_pc() -> None:
    if IS_WIN:
        subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=0x08000000)


def raise_topmost(hwnd: int) -> None:
    """Put a window at the very top without taking focus."""
    if IS_WIN and hwnd:
        HWND_TOPMOST, SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = -1, 0x1, 0x2, 0x10, 0x40
        user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, wintypes.UINT)
        user32.SetWindowPos(hwnd, wintypes.HWND(HWND_TOPMOST), 0, 0, 0, 0,
                            SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_SHOWWINDOW)


def process_running(exe_name: str) -> bool:
    """True if a program with this file name is running (e.g. steam.exe)."""
    if not IS_WIN:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/NH", "/FO", "CSV"],
                             capture_output=True, text=True, timeout=5, creationflags=0x08000000).stdout
        return exe_name.lower() in out.lower()
    except (OSError, subprocess.SubprocessError):
        return False


# ---- console-style windows ----------------------------------------------------
# Apps opened from the home screen are shown full screen with no window frame,
# so the desktop and taskbar stay out of sight (Windows tucks the taskbar away
# behind any window that covers the whole screen).

GWL_STYLE = -16
WS_CAPTION, WS_THICKFRAME = 0x00C00000, 0x00040000
WS_MINIMIZEBOX, WS_MAXIMIZEBOX, WS_SYSMENU = 0x00020000, 0x00010000, 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
SW_MAXIMIZE, SW_RESTORE = 3, 9


def _win_ready():
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.restype = ctypes.c_long
    user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, wintypes.UINT)


def top_windows() -> list[int]:
    """Visible, titled, normal app windows (no tool windows or popups)."""
    if not IS_WIN:
        return []
    out = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        try:
            if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4) and window_title(hwnd):  # 4 = owner
                ex = user32.GetWindowLongW(hwnd, -20)
                if not ex & WS_EX_TOOLWINDOW:
                    out.append(int(hwnd))
        except Exception:
            pass
        return True
    user32.EnumWindows(proto(cb), 0)
    return out


def window_pid(hwnd: int) -> int:
    if not IS_WIN or not hwnd:
        return 0
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def window_exe(hwnd: int) -> str:
    """File name of the program that owns a window, like 'msedge.exe'."""
    pid = window_pid(hwnd)
    if not pid:
        return ""
    h = kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(h)
    return ""


def window_class(hwnd: int) -> str:
    if not IS_WIN or not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _monitor_rect(hwnd: int):
    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]
    mon = user32.MonitorFromWindow(hwnd, 2)   # nearest
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    r = mi.rcMonitor
    return r.left, r.top, r.right, r.bottom


def window_rect(hwnd: int):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def covers_screen(hwnd: int) -> bool:
    if not IS_WIN or not hwnd:
        return False
    l, t, r, b = window_rect(hwnd)
    ml, mt, mr, mb = _monitor_rect(hwnd)
    return l <= ml and t <= mt and r >= mr and b >= mb


def make_fullscreen(hwnd: int, borderless: bool = True):
    """Fill the screen with a window. Returns what's needed to put it back."""
    if not IS_WIN or not hwnd:
        return None
    _win_ready()
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    rect = window_rect(hwnd)
    user32.ShowWindow(hwnd, SW_RESTORE)
    if borderless:
        user32.SetWindowLongW(hwnd, GWL_STYLE, style & ~(WS_CAPTION | WS_THICKFRAME))
        l, t, r, b = _monitor_rect(hwnd)
        user32.SetWindowPos(hwnd, None, l, t, r - l, b - t, 0x0020 | 0x0040 | 0x0004)  # FRAMECHANGED|SHOW|NOZORDER
    else:
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
    return {"style": style, "rect": rect, "borderless": borderless}


def restore_window(hwnd: int, saved: dict) -> None:
    """Put a window back the way it was before make_fullscreen()."""
    if not IS_WIN or not hwnd or not saved or not user32.IsWindow(hwnd):
        return
    _win_ready()
    if saved.get("borderless"):
        user32.SetWindowLongW(hwnd, GWL_STYLE, saved["style"])
        l, t, r, b = saved["rect"]
        user32.SetWindowPos(hwnd, None, l, t, r - l, b - t, 0x0020 | 0x0004 | 0x0010)
    else:
        user32.ShowWindow(hwnd, SW_RESTORE)


BROWSERS = ("msedge.exe", "chrome.exe", "brave.exe", "vivaldi.exe", "opera.exe")


def app_browser() -> str | None:
    """A Chromium browser that can show a web page as its own app window."""
    if not IS_WIN:
        return None
    pf = [os.environ.get(k, "") for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    for sub in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
                r"BraveSoftware\Brave-Browser\Application\brave.exe"):
        for base in pf:
            p = os.path.join(base, sub) if base else ""
            if p and os.path.exists(p):
                return p
    return None


def open_web_app(url: str) -> bool:
    """Open a web page as a full-screen app window, with no tabs or address bar."""
    exe = app_browser()
    if not exe:
        return False
    log.info("Opening %s as an app window in %s", url, os.path.basename(exe))
    try:
        subprocess.Popen([exe, f"--app={url}", "--start-fullscreen"], close_fds=True)
        return True
    except OSError:
        return False


def stop_old_copies() -> int:
    """Closes copies of PCStation (or Console Mode, its old name) left running from an older version
    (including the first version, which ran as a Python script). Returns how many."""
    if not IS_WIN:
        return 0
    me = os.getpid()
    ps = ("$me=%d; Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $me -and ("
          "($_.Name -in 'PCStation.exe','Console Mode.exe') -or ($_.Name -match '^pythonw?\\.exe$' -and $_.CommandLine -match 'PCStation|ConsoleMode')"
          ") } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $_.ProcessId }") % me
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                             capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout
        n = len([x for x in out.split() if x.strip().isdigit()])
        if n:
            log.info("Closed %d older copies of PCStation", n)
        return n
    except (OSError, subprocess.SubprocessError):
        return 0
