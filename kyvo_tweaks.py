"""KYVØ TWEAKS v1.3 - safe Windows PC tweaks (single file, no extra packages needed)."""
import os
import io
import re
import csv
import sys
import json
import glob
import time
import shutil
import ctypes
import platform
import tempfile
import threading
import subprocess
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

try:
    import winreg
except ImportError:  # lets the file be opened on non-Windows without crashing
    winreg = None

VERSION = "1.3"
TIKTOK_URL = "https://www.tiktok.com/@coach.kyvofn"
TIKTOK_HANDLE = "@coach.kyvofn"

# ---------- look ----------
BG = "#0a0a0a"
CARD = "#141414"
RED = "#b3122b"
RED_HOVER = "#d01a38"
GREY = "#2a2a2a"
GREY_HOVER = "#3a3a3a"
FG = "#eaeaea"
MUTED = "#8a8a8a"
FONT = "Segoe UI"

# ---------- state (used for Undo) ----------
APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "KyvoTweaks")
STATE_FILE = os.path.join(APP_DIR, "state.json")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
NEED_ADMIN = "This one needs administrator rights. Press 'Run as administrator' in the sidebar, then try again."

HKCU = winreg.HKEY_CURRENT_USER if winreg else None
DWORD = winreg.REG_DWORD if winreg else 4
SZ = winreg.REG_SZ if winreg else 1


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW, timeout=120)


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def mb(n):
    return f"{n / 1024**2:.1f} MB"


# ---------- system info ----------
class MEMSTATUS(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def windows_name():
    try:
        b = sys.getwindowsversion().build
        return f"Windows {'11' if b >= 22000 else '10'} - build {b}"
    except Exception:
        return platform.platform()


def cpu_name():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return " ".join(winreg.QueryValueEx(k, "ProcessorNameString")[0].split())
    except Exception:
        return platform.processor() or "Unknown"


def memory_info():
    """returns (text, fraction_used)"""
    try:
        m = MEMSTATUS()
        m.dwLength = ctypes.sizeof(MEMSTATUS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return f"{m.ullTotalPhys / 1024**3:.0f} GB - {m.dwMemoryLoad}% used", m.dwMemoryLoad / 100
    except Exception:
        return "Unavailable", 0


def drive_info():
    try:
        d = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        return f"{d.free / 1024**3:.0f} GB free of {d.total / 1024**3:.0f} GB", (d.total - d.free) / d.total
    except Exception:
        return "Unavailable", 0


# ---------- file cleaning helper ----------
def _wipe(base):
    """Deletes everything inside base (keeps base itself). Skips anything in use. Returns bytes freed."""
    freed = 0
    if not base or not os.path.isdir(base):
        return 0
    for root, dirs, files in os.walk(base, topdown=False):
        for f in files:
            p = os.path.join(root, f)
            try:
                size = os.path.getsize(p)
                os.remove(p)
                freed += size
            except Exception:
                pass  # in use or no permission - skipped safely
        for d in dirs:
            try:
                os.rmdir(os.path.join(root, d))
            except Exception:
                pass
    return freed


def _remove_files(pattern):
    freed = 0
    for p in glob.glob(pattern):
        try:
            size = os.path.getsize(p)
            os.remove(p)
            freed += size
        except Exception:
            pass
    return freed


# ---------- registry helpers (current user only) ----------
def _read(path, name):
    try:
        with winreg.OpenKey(HKCU, path) as k:
            v, t = winreg.QueryValueEx(k, name)
            return [v, t]
    except OSError:
        return None


def _write(path, name, value, typ):
    with winreg.CreateKey(HKCU, path) as k:
        winreg.SetValueEx(k, name, 0, typ, value)


def _delete(path, name):
    try:
        with winreg.OpenKey(HKCU, path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def reg_apply(key, entries, msg):
    """entries: list of (path, name, value, type). Remembers the ORIGINAL values for Undo."""
    state = load_state()
    if key not in state:  # applying twice never overwrites the original values
        state[key] = [[p, n, _read(p, n)] for p, n, _, _ in entries]
        save_state(state)
    for p, n, v, t in entries:
        _write(p, n, v, t)
    return msg


def reg_undo(key, msg):
    state = load_state()
    saved = state.get(key)
    if not saved:
        return "Nothing to undo yet."
    for p, n, prev in saved:
        if prev is None:
            _delete(p, n)
        else:
            _write(p, n, prev[0], prev[1])
    state.pop(key, None)
    save_state(state)
    return msg


# ---------- essentials ----------
def clear_temp():
    paths = [tempfile.gettempdir(), os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Temp")]
    freed = sum(_wipe(p) for p in paths)
    return f"Cleared {mb(freed)} of temp files (files in use were skipped)."


def flush_dns():
    r = run(["ipconfig", "/flushdns"])
    return "DNS cache flushed." if r.returncode == 0 else "Could not flush DNS: " + (r.stdout or r.stderr).strip()


GAMEBAR_KEY = r"Software\Microsoft\GameBar"


def game_mode_apply():
    state = load_state()
    prev = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, GAMEBAR_KEY) as k:
            prev = winreg.QueryValueEx(k, "AutoGameModeEnabled")[0]
    except OSError:
        pass
    if "game_mode_prev" not in state:  # keep the ORIGINAL value even if applied twice
        state["game_mode_prev"] = prev
        save_state(state)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, GAMEBAR_KEY) as k:
        winreg.SetValueEx(k, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1)
    return "Game Mode turned on."


def game_mode_undo():
    state = load_state()
    if "game_mode_prev" not in state:
        return "Nothing to undo yet."
    prev = state.pop("game_mode_prev")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, GAMEBAR_KEY) as k:
        if prev is None:
            try:
                winreg.DeleteValue(k, "AutoGameModeEnabled")
            except OSError:
                pass
        else:
            winreg.SetValueEx(k, "AutoGameModeEnabled", 0, winreg.REG_DWORD, int(prev))
    save_state(state)
    return "Game Mode setting restored."


HIGH_PERF = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"


def active_plan():
    out = run(["powercfg", "/getactivescheme"]).stdout
    m = re.search(r"([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})", out)
    return m.group(1) if m else None


def power_apply():
    prev = active_plan()
    r = run(["powercfg", "/setactive", HIGH_PERF])
    if r.returncode != 0:
        return "High Performance plan isn't available on this PC, so nothing was changed."
    state = load_state()
    if prev and prev.lower() != HIGH_PERF and "power_prev" not in state:
        state["power_prev"] = prev  # keep the ORIGINAL plan even if applied twice
        save_state(state)
    return "High Performance power plan is now active."


def power_undo():
    state = load_state()
    prev = state.get("power_prev")
    if not prev:
        return "Nothing to undo yet."
    r = run(["powercfg", "/setactive", prev])
    if r.returncode == 0:
        state.pop("power_prev", None)
        save_state(state)
        return "Previous power plan restored."
    return "Could not restore the previous power plan."


# ---------- startup apps (current user only) ----------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def list_startup():
    items = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                items.append((name, str(val)))
                i += 1
    except OSError:
        pass
    return items


def startup_enabled(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as k:
            return winreg.QueryValueEx(k, name)[0][0] % 2 == 0
    except OSError:
        return True


def set_startup(name, enabled):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, bytes([2 if enabled else 3]) + b"\x00" * 11)


# ---------- gaming tweaks ----------
GAMEDVR = [
    (r"System\GameConfigStore", "GameDVR_Enabled", 0, DWORD),
    (r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0, DWORD),
]
MOUSE_KEY = r"Control Panel\Mouse"
MOUSE_NAMES = ("MouseSpeed", "MouseThreshold1", "MouseThreshold2")


def _spi_mouse(a, b, c):
    arr = (ctypes.c_int * 3)(a, b, c)
    ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 3)  # SPI_SETMOUSE, update + broadcast


def mouse_accel_off():
    state = load_state()
    if "mouse_prev" not in state:
        state["mouse_prev"] = {n: _read(MOUSE_KEY, n) for n in MOUSE_NAMES}
        save_state(state)
    for n in MOUSE_NAMES:
        _write(MOUSE_KEY, n, "0", SZ)
    _spi_mouse(0, 0, 0)
    return "Mouse acceleration is off (Enhance pointer precision disabled)."


def mouse_accel_undo():
    state = load_state()
    prev = state.get("mouse_prev")
    if not prev:
        return "Nothing to undo yet."
    defaults = {"MouseSpeed": "1", "MouseThreshold1": "6", "MouseThreshold2": "10"}
    vals = []
    for n in MOUSE_NAMES:
        if prev.get(n) is None:
            _delete(MOUSE_KEY, n)
            vals.append(int(defaults[n]))
        else:
            _write(MOUSE_KEY, n, prev[n][0], prev[n][1])
            vals.append(int(prev[n][0]))
    _spi_mouse(*vals)
    state.pop("mouse_prev", None)
    save_state(state)
    return "Mouse acceleration setting restored."


# (name, SPI_GET code, SPI_SET code)
SPI_BOOLS = [
    ("menu", 0x1002, 0x1003), ("combo", 0x1004, 0x1005), ("listbox", 0x1006, 0x1007),
    ("selfade", 0x1014, 0x1015), ("tooltip", 0x1016, 0x1017), ("client", 0x1042, 0x1043),
]


class ANIMINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]


def _spi_get_bool(code):
    b = ctypes.c_int(0)
    ctypes.windll.user32.SystemParametersInfoW(code, 0, ctypes.byref(b), 0)
    return b.value


def _spi_set_bool(code, on):
    ctypes.windll.user32.SystemParametersInfoW(code, 0, ctypes.c_void_p(1 if on else 0), 3)


def _min_animate(get=None):
    info = ANIMINFO(ctypes.sizeof(ANIMINFO), 0 if get is None else get)
    if get is None:
        ctypes.windll.user32.SystemParametersInfoW(0x0048, ctypes.sizeof(ANIMINFO), ctypes.byref(info), 0)
        return info.iMinAnimate
    ctypes.windll.user32.SystemParametersInfoW(0x0049, ctypes.sizeof(ANIMINFO), ctypes.byref(info), 3)
    return get


def animations_off():
    state = load_state()
    if "anim_prev" not in state:
        prev = {name: _spi_get_bool(g) for name, g, _ in SPI_BOOLS}
        prev["minanimate"] = _min_animate()
        state["anim_prev"] = prev
        save_state(state)
    for _, _, s in SPI_BOOLS:
        _spi_set_bool(s, False)
    _min_animate(0)
    return "Window, menu and list animations are off."


def animations_undo():
    state = load_state()
    prev = state.get("anim_prev")
    if not prev:
        return "Nothing to undo yet."
    for name, _, s in SPI_BOOLS:
        _spi_set_bool(s, bool(prev.get(name, 1)))
    _min_animate(int(prev.get("minanimate", 1)))
    state.pop("anim_prev", None)
    save_state(state)
    return "Animation settings restored."


# ---------- windows feel (registry, current user only) ----------
CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
REG_TWEAKS = {
    "gamedvr": GAMEDVR,
    "transparency": [
        (r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", 0, DWORD),
    ],
    "menudelay": [
        (r"Control Panel\Desktop", "MenuShowDelay", "20", SZ),
    ],
    "startdelay": [
        (r"Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize", "StartupDelayInMSec", 0, DWORD),
    ],
    "tips": [(CDM, n, 0, DWORD) for n in (
        "SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled", "SubscribedContent-310093Enabled",
        "SubscribedContent-338393Enabled", "SubscribedContent-353694Enabled", "SubscribedContent-353696Enabled",
        "SystemPaneSuggestionsEnabled", "SoftLandingEnabled")
    ] + [(r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowSyncProviderNotifications", 0, DWORD)],
    "storagesense": [
        (r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", n, v, DWORD)
        for n, v in (("01", 1), ("04", 1), ("08", 1), ("256", 30), ("2048", 0))
    ],
}


def reg_pair(key, on_msg, off_msg):
    return (lambda: reg_apply(key, REG_TWEAKS[key], on_msg),
            lambda: reg_undo(key, off_msg))


# ---------- cleanup ----------
def hibernate_off():
    if not is_admin():
        return NEED_ADMIN
    size = 0
    try:
        size = os.path.getsize(os.path.join(os.environ.get("SystemDrive", "C:") + "\\", "hiberfil.sys"))
    except Exception:
        pass
    r = run(["powercfg", "/h", "off"])
    if r.returncode != 0:
        return "Could not turn hibernation off: " + (r.stdout or r.stderr).strip()
    return f"Hibernation is off{f' - freed about {mb(size)}' if size else ''}."


def hibernate_on():
    if not is_admin():
        return NEED_ADMIN
    r = run(["powercfg", "/h", "on"])
    return "Hibernation is back on." if r.returncode == 0 else "Could not turn hibernation on."


def svc_running(name):
    return "RUNNING" in run(["sc", "query", name]).stdout.upper()


def clear_update_cache():
    if not is_admin():
        return NEED_ADMIN
    path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "SoftwareDistribution", "Download")
    was_wu, was_bits = svc_running("wuauserv"), svc_running("bits")
    run(["net", "stop", "wuauserv"])
    run(["net", "stop", "bits"])
    freed = _wipe(path)
    if was_bits:
        run(["net", "start", "bits"])
    if was_wu:
        run(["net", "start", "wuauserv"])
    return f"Cleared {mb(freed)} of downloaded update files. Windows re-downloads anything it still needs."


def clear_thumbs():
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Explorer")
    freed = _remove_files(os.path.join(base, "thumbcache_*.db")) + _remove_files(os.path.join(base, "iconcache_*.db"))
    return f"Cleared {mb(freed)} of thumbnail cache (files in use were skipped). Windows rebuilds it as you browse."


def clear_browser_cache():
    local = os.environ.get("LOCALAPPDATA", "")
    roots = {
        "Edge": os.path.join(local, "Microsoft", "Edge", "User Data"),
        "Chrome": os.path.join(local, "Google", "Chrome", "User Data"),
    }
    freed = 0
    found = []
    for name, root in roots.items():
        if not os.path.isdir(root):
            continue
        found.append(name)
        for prof in glob.glob(os.path.join(root, "Default")) + glob.glob(os.path.join(root, "Profile *")):
            for sub in ("Cache", "Code Cache", "GPUCache"):
                freed += _wipe(os.path.join(prof, sub))
    if not found:
        return "No Edge or Chrome cache folders found."
    return f"Cleared {mb(freed)} of cache from {' and '.join(found)}. Logins, history and bookmarks were not touched."


def clear_dumps():
    win = os.environ.get("WINDIR", r"C:\Windows")
    local = os.environ.get("LOCALAPPDATA", "")
    pdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    freed = 0
    for p in (os.path.join(local, "CrashDumps"),
              os.path.join(pdata, "Microsoft", "Windows", "WER", "ReportArchive"),
              os.path.join(pdata, "Microsoft", "Windows", "WER", "ReportQueue"),
              os.path.join(win, "Minidump")):
        freed += _wipe(p)
    freed += _remove_files(os.path.join(win, "MEMORY.DMP"))
    note = "" if is_admin() else " Run as administrator to clear the system-wide ones too."
    return f"Cleared {mb(freed)} of crash dumps and error reports.{note}"


def empty_recycle_bin():
    res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)  # no confirm, no progress UI, no sound
    return "Recycle Bin emptied." if res == 0 else "Recycle Bin was already empty (or couldn't be emptied)."


# ---------- gaming: power plans ----------
ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
PLAN_NOTES = {
    "balanced": "Windows default. Saves power when idle and speeds up when needed.",
    "power saver": "Slows your PC down to save battery. Not great for gaming.",
    "high performance": "Keeps your CPU ready for action. Good for gaming; uses more power.",
    "ultimate performance": "Removes tiny delays and keeps the CPU on full alert. Best on desktops; uses the most power.",
}


def parse_plans(text):
    plans = []
    for m in re.finditer(r"([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})\s+\((.+?)\)(\s*\*)?", text):
        plans.append((m.group(1).lower(), m.group(2), bool(m.group(3))))
    return plans


def list_plans():
    return parse_plans(run(["powercfg", "/list"]).stdout)


def set_plan(guid, name):
    prev = active_plan()
    r = run(["powercfg", "/setactive", guid])
    if r.returncode != 0:
        return f"Couldn't switch to {name}."
    state = load_state()
    if prev and prev.lower() != guid.lower() and "power_prev" not in state:
        state["power_prev"] = prev  # only the very first original plan is remembered
        save_state(state)
    return f"Power plan switched to {name}."


def add_plan(guid, name):
    r = run(["powercfg", "/duplicatescheme", guid])
    return f"Added the {name} plan." if r.returncode == 0 else f"Windows didn't allow adding {name} on this PC."


# ---------- gaming: background apps ----------
PROTECTED = {
    "explorer.exe", "dwm.exe", "winlogon.exe", "csrss.exe", "svchost.exe", "services.exe", "lsass.exe",
    "smss.exe", "wininit.exe", "sihost.exe", "taskhostw.exe", "ctfmon.exe", "fontdrvhost.exe",
    "searchhost.exe", "searchapp.exe", "searchui.exe", "startmenuexperiencehost.exe",
    "shellexperiencehost.exe", "textinputhost.exe", "applicationframehost.exe", "runtimebroker.exe",
    "systemsettings.exe", "securityhealthsystray.exe", "securityhealthservice.exe", "msmpeng.exe",
    "taskmgr.exe", "kyvo_tweaks.exe", "python.exe", "pythonw.exe", "conhost.exe", "widgets.exe",
    "lockapp.exe", "logonui.exe", "audiodg.exe", "wudfhost.exe", "system", "registry",
}
IGNORE_TITLES = {"n/a", "n/v", "", "default ime", "msctfime ui", "gdi+ window", "program manager"}


def list_user_apps():
    """Apps of the current user that have a window: [(exe, window title, MB, instances)] biggest first."""
    r = run(["tasklist", "/FO", "CSV", "/NH", "/V"])
    me = os.environ.get("USERNAME", "").lower()
    apps = {}
    for row in csv.reader(io.StringIO(r.stdout)):
        if len(row) < 9:
            continue
        name, pid, _, _, mem, _, user, _, title = row[:9]
        if name.lower() in PROTECTED or pid == str(os.getpid()):
            continue
        if not user.lower().endswith("\\" + me) or title.strip().lower() in IGNORE_TITLES:
            continue
        kb = int(re.sub(r"\D", "", mem) or 0)
        a = apps.setdefault(name, {"title": title, "kb": 0, "count": 0})
        a["kb"] += kb
        a["count"] += 1
    return sorted(((n, a["title"], a["kb"] / 1024, a["count"]) for n, a in apps.items()), key=lambda x: -x[2])


def close_apps(names, force=False):
    before = memory_info()[1]
    closed = []
    for n in names:
        if n.lower() in PROTECTED:
            continue
        cmd = ["taskkill"] + (["/F"] if force else []) + ["/IM", n]
        if run(cmd).returncode == 0:
            closed.append(n.replace(".exe", ""))
    time.sleep(2)
    after = memory_info()[1]
    if not closed:
        return "Nothing was closed (the apps refused, or had already exited)."
    return f"{'Force closed' if force else 'Asked to close'}: {', '.join(closed)}. Memory in use: {before * 100:.0f}% -> {after * 100:.0f}%."


# ---------- gaming: Windows game settings (plain-language switches) ----------
GB = r"Software\Microsoft\GameBar"
DX_PATH = r"Software\Microsoft\DirectX\UserGpuPreferences"
DX_NAME = "DirectXUserGlobalSettings"


def _dx_parse(v):
    d = {}
    for part in str(v).split(";"):
        if "=" in part:
            k, val = part.split("=", 1)
            d[k.strip()] = val.strip()
    return d


def _dx_value(on):
    r = _read(DX_PATH, DX_NAME)
    d = _dx_parse(r[0]) if r else {}
    d["SwapEffectUpgradeEnable"] = "1" if on else "0"
    return "".join(f"{k}={v};" for k, v in d.items())


GAME_SETTINGS = [
    {"id": "game_mode", "title": "Windows Game Mode", "rec": True, "default_on": True,
     "plain": "Tells Windows to focus on your game and hold back things like update installs while you play.",
     "entries": [(GB, "AutoGameModeEnabled", 1, 0, DWORD)]},
    {"id": "bg_rec", "title": "Background game recording", "rec": False, "default_on": True,
     "plain": "Windows quietly records your last moments of gameplay so you can save clips. That costs a little "
              "performance. Turn it off if you don't clip with Game Bar.",
     "entries": [(r"System\GameConfigStore", "GameDVR_Enabled", 1, 0, DWORD),
                 (r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 1, 0, DWORD)]},
    {"id": "windowed", "title": "Optimizations for windowed games", "rec": True, "default_on": False, "special": "dx",
     "plain": "Lets Windows use a newer way to show DirectX 10/11 games that run in a window or borderless mode. "
              "Helps some games and is harmless for the rest."},
    {"id": "gb_tips", "title": "Game Bar tips pop-up", "rec": False, "default_on": True,
     "plain": "Hides the 'press Win+G to open Game Bar' tip that can pop up over your game.",
     "entries": [(GB, "ShowStartupPanel", 1, 0, DWORD)]},
    {"id": "controller", "title": "Controller button opens Game Bar", "rec": None, "default_on": True,
     "plain": "Pressing the Xbox button on a controller opens the Game Bar overlay. Turn it off if it pops up by "
              "accident. Your choice.",
     "entries": [(GB, "UseNexusForGameBarEnabled", 1, 0, DWORD)]},
]
GS_BY_ID = {s["id"]: s for s in GAME_SETTINGS}


def gs_get(sid):
    s = GS_BY_ID[sid]
    if s.get("special") == "dx":
        r = _read(DX_PATH, DX_NAME)
        return bool(r) and _dx_parse(r[0]).get("SwapEffectUpgradeEnable") == "1"
    p, n, on_v, off_v, _ = s["entries"][0]
    r = _read(p, n)
    return s["default_on"] if r is None else r[0] == on_v


def gs_set(sid, on):
    s = GS_BY_ID[sid]
    if s.get("special") == "dx":
        entries = [(DX_PATH, DX_NAME, _dx_value(on), SZ)]
    else:
        entries = [(p, n, a if on else b, t) for p, n, a, b, t in s["entries"]]
    reg_apply("gs_" + sid, entries, "")  # first change remembers the original for 'Reset'


def gs_toggle(sid):
    on = gs_get(sid)
    gs_set(sid, not on)
    return f"{GS_BY_ID[sid]['title']}: now {'OFF' if on else 'ON'}."


def gs_recommended():
    for s in GAME_SETTINGS:
        if s["rec"] is not None:
            gs_set(s["id"], s["rec"])
    return "Recommended gaming settings applied."


def gs_reset():
    restored = 0
    for s in GAME_SETTINGS:
        if load_state().get("gs_" + s["id"]):
            reg_undo("gs_" + s["id"], "")
            restored += 1
    return "Game settings restored to how they were." if restored else "Nothing to reset yet."


# ---------- gaming: Gaming Mode master switch + game profiles ----------
def gaming_mode_on(extras=()):
    items = ["Game Mode on"]
    game_mode_apply()
    pm = power_apply()
    items.append("High Performance plan" if pm.startswith("High Performance power plan") else "power plan unchanged (High Performance isn't available)")
    reg_apply("gamedvr", GAMEDVR, "")
    items.append("background recording off")
    if "mouse" in extras:
        mouse_accel_off()
        items.append("mouse acceleration off")
    if "dns" in extras:
        flush_dns()
        items.append("DNS flushed")
    state = load_state()
    state["gaming_mode"] = True
    state["gaming_extras"] = sorted(set(state.get("gaming_extras", [])) | ({"mouse"} if "mouse" in extras else set()))
    save_state(state)
    return "Gaming Mode is ON: " + ", ".join(items) + "."


def gaming_mode_off():
    extras = load_state().get("gaming_extras", [])
    game_mode_undo()
    power_undo()
    reg_undo("gamedvr", "")
    if "mouse" in extras:
        mouse_accel_undo()
    state = load_state()
    state["gaming_mode"] = False
    state.pop("gaming_extras", None)
    save_state(state)
    return "Gaming Mode is OFF. Your previous settings are restored."


def launch_fortnite():
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "com.epicgames.launcher"))
    except OSError:
        return "Epic Games Launcher wasn't found, so open Fortnite yourself."
    os.startfile("com.epicgames.launcher://apps/Fortnite?action=launch&silent=true")
    return "Asked the Epic Games Launcher to start Fortnite (it may just open the launcher)."


def launch_valorant():
    for base in (r"C:\Riot Games", os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Riot Games")):
        exe = os.path.join(base, "Riot Client", "RiotClientServices.exe")
        if os.path.isfile(exe):
            subprocess.Popen([exe, "--launch-product=valorant", "--launch-patchline=live"])
            return "Asked the Riot Client to start VALORANT."
    return "Riot Client wasn't found in the usual place, so open VALORANT yourself."


def launch_minecraft():
    for base in (os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramFiles", r"C:\Program Files")):
        exe = os.path.join(base, "Minecraft Launcher", "MinecraftLauncher.exe")
        if os.path.isfile(exe):
            os.startfile(exe)
            return "Opened the Minecraft Launcher."
    return "Minecraft Launcher wasn't found in the usual place, so open it yourself."


PROFILES = {
    "Fortnite": {
        "extras": ("mouse", "dns"), "launch": launch_fortnite,
        "does": "Turns on Gaming Mode, switches mouse acceleration off for steadier aim, and flushes your DNS cache "
                "so game servers are looked up fresh.",
        "tips": ["Settings > Video: try Performance rendering mode. It draws a simpler picture so weaker PCs run smoother.",
                 "Lower 3D Resolution and View Distance first. They usually make the biggest difference.",
                 "Cap your FPS a little below what your PC can hold. It feels steadier than a number that keeps jumping."],
    },
    "Valorant": {
        "extras": ("mouse", "dns"), "launch": launch_valorant,
        "does": "Turns on Gaming Mode, switches mouse acceleration off and flushes your DNS cache. KYVØ never "
                "touches VALORANT or Riot Vanguard files.",
        "tips": ["Turn Multithreaded Rendering ON. It lets the game use more of your CPU.",
                 "Set a Max FPS instead of leaving it unlimited, so it doesn't stutter.",
                 "Turn V-Sync OFF for the lowest input delay."],
    },
    "Minecraft": {
        "extras": (), "launch": launch_minecraft,
        "does": "Turns on Gaming Mode. No extra system changes: Minecraft's biggest wins are inside the game and "
                "its launcher (see the tips).",
        "tips": ["Render distance is the biggest FPS lever. Try 8 to 12 chunks.",
                 "In the launcher's Java settings, give the game about 4 to 6 GB of RAM. More isn't always better.",
                 "Optimization mods like Sodium (Fabric) can help a lot. Only download mods from trusted sites like Modrinth."],
    },
}

GLOSSARY = [
    ("KYVØ Gaming Mode", "One switch that turns on Windows Game Mode, picks the High Performance power plan and stops background game recording. "
                         "Turn it off and everything goes back to how it was. It removes waste; it doesn't promise extra FPS."),
    ("FPS", "Frames per second: how many pictures your PC draws every second. Higher feels smoother."),
    ("Input lag", "The tiny delay between moving your mouse and seeing it happen on screen. Lower is better, especially in shooters."),
    ("Windows Game Mode", "Tells Windows to focus on your game and hold back things like update installs while you play."),
    ("Game Bar", "Windows' gaming overlay (Win+G) for clips, screenshots and volume. Handy if you use it, safe to ignore if you don't."),
    ("Background recording", "Windows quietly keeps your last moments of gameplay so you can save a clip. Useful for clippers, wasted effort for everyone else."),
    ("Power plan", "A setting for how hard Windows keeps your CPU working. Balanced saves power; High Performance keeps the CPU ready for games."),
    ("Mouse acceleration", "Makes the cursor travel farther when you move the mouse faster. Fine for desktop work, but it makes aiming inconsistent. "
                           "Off means the same hand movement always gives the same cursor movement."),
    ("Startup apps", "Programs that launch every time you sign in. Fewer means a quicker start and more free memory."),
    ("Background apps", "Programs running while you play, like browsers, launchers and chat. Closing the ones you don't need frees memory and CPU time."),
    ("Windowed game optimizations", "A Windows setting that shows DirectX 10/11 games in a window or borderless mode in a newer, more efficient way."),
    ("V-Sync", "Locks the game's frame rate to your monitor's refresh rate to stop screen tearing, but adds input lag. Competitive players usually turn it off."),
    ("Reality check", "No tweak turns a slow PC into a fast one. These settings remove waste so more of your PC goes to the game."),
]


# ---------- UI ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.title("KYVØ TWEAKS")
        self.configure(bg=BG)
        self.geometry("1040x760")
        self.minsize(900, 600)
        self.busy = 0
        self.build_sidebar()
        self.build_main()
        self.write("Welcome to KYVØ TWEAKS. Nothing changes until you press Apply.")
        if os.name == "nt" and not is_admin():
            self.write("Tip: run as administrator to unlock the Windows cleanup tweaks.")

    # -- widgets
    def button(self, parent, text, cmd, color=RED, hover=RED_HOVER):
        b = tk.Button(parent, text=text, command=cmd, bg=color, fg="white", activebackground=hover,
                      activeforeground="white", relief="flat", font=(FONT, 10, "bold"), padx=16, pady=6,
                      cursor="hand2", bd=0)
        b.base, b.hover = color, hover
        b.bind("<Enter>", lambda e: b.config(bg=b.hover))
        b.bind("<Leave>", lambda e: b.config(bg=b.base))
        return b

    def bar(self, parent, frac):
        c = tk.Canvas(parent, height=5, bg=GREY, highlightthickness=0)
        c.pack(fill="x", pady=(3, 12))
        c.bind("<Configure>", lambda e: (c.delete("all"),
                                         c.create_rectangle(0, 0, e.width * min(frac, 1), 5, fill=RED, outline="")))

    def build_sidebar(self):
        side = tk.Frame(self, bg=BG, width=280)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        pad = tk.Frame(side, bg=BG)
        pad.pack(fill="both", expand=True, padx=26, pady=24)

        tk.Label(pad, text="KYVØ", bg=BG, fg=FG, font=(FONT, 34, "bold")).pack(anchor="w")
        tk.Label(pad, text="T W E A K S", bg=BG, fg=RED, font=(FONT, 12, "bold")).pack(anchor="w")
        tk.Frame(pad, bg=RED, height=3, width=90).pack(anchor="w", pady=(8, 22))

        tk.Label(pad, text="YOUR PC", bg=BG, fg=FG, font=(FONT, 9, "bold")).pack(anchor="w", pady=(0, 6))
        for k, v in (("System", windows_name()), ("CPU", cpu_name()), ("Threads", str(os.cpu_count()))):
            row = tk.Frame(pad, bg=BG)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=k, bg=BG, fg=MUTED, font=(FONT, 9), width=7, anchor="w").pack(side="left", anchor="n")
            tk.Label(row, text=v, bg=BG, fg=FG, font=(FONT, 9), anchor="w", justify="left",
                     wraplength=150).pack(side="left", anchor="n")

        mem_text, mem_frac = memory_info()
        drv_text, drv_frac = drive_info()
        tk.Frame(pad, bg=BG, height=10).pack()
        for label, text, frac in (("Memory", mem_text, mem_frac), ("System drive", drv_text, drv_frac)):
            row = tk.Frame(pad, bg=BG)
            row.pack(fill="x")
            tk.Label(row, text=label, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left")
            tk.Label(row, text=text, bg=BG, fg=FG, font=(FONT, 9)).pack(side="right")
            self.bar(pad, frac)

        bottom = tk.Frame(pad, bg=BG)
        bottom.pack(side="bottom", fill="x")
        if os.name == "nt" and not is_admin():
            self.button(bottom, "Run as administrator", self.relaunch_admin, color=GREY, hover=GREY_HOVER).pack(fill="x", pady=(0, 8))
        self.button(bottom, "♪  Follow on TikTok", lambda: webbrowser.open(TIKTOK_URL)).pack(fill="x")
        tk.Label(bottom, text=TIKTOK_HANDLE, bg=BG, fg=MUTED, font=(FONT, 9)).pack(pady=(6, 10))
        tk.Label(bottom, text=f"KYVØ TWEAKS v{VERSION} - Premium tweaks coming soon", bg=BG, fg=MUTED,
                 font=(FONT, 8)).pack()

    def build_main(self):
        main = tk.Frame(self, bg=BG)
        main.pack(side="right", fill="both", expand=True, padx=(0, 24), pady=24)

        head = tk.Frame(main, bg=BG)
        head.pack(fill="x")
        titles = tk.Frame(head, bg=BG)
        titles.pack(side="left")
        self.title_lbl = tk.Label(titles, text="Tweaks", bg=BG, fg=FG, font=(FONT, 24, "bold"))
        self.title_lbl.pack(anchor="w")
        self.sub_lbl = tk.Label(titles, text="", bg=BG, fg=MUTED, font=(FONT, 10))
        self.sub_lbl.pack(anchor="w")
        status = tk.Frame(head, bg=BG)
        status.pack(side="right", anchor="n")
        self.dot = tk.Label(status, text="●", bg=BG, fg=RED, font=(FONT, 10))
        self.dot.pack(side="left")
        self.status = tk.Label(status, text="Ready", bg=BG, fg=FG, font=(FONT, 10))
        self.status.pack(side="left", padx=(4, 0))

        tabs = tk.Frame(main, bg=BG)
        tabs.pack(fill="x", pady=(14, 0))
        self.tabs = {}
        for key, label in (("tweaks", "Tweaks"), ("gaming", "Gaming")):
            t = tk.Frame(tabs, bg=BG, cursor="hand2")
            t.pack(side="left", padx=(0, 24))
            lab = tk.Label(t, text=label, bg=BG, fg=MUTED, font=(FONT, 11, "bold"), cursor="hand2")
            lab.pack()
            line = tk.Frame(t, bg=BG, height=2)
            line.pack(fill="x", pady=(3, 0))
            for w in (t, lab):
                w.bind("<Button-1>", lambda e, k=key: self.show_page(k))
            self.tabs[key] = (lab, line)

        # activity log pinned to the bottom, the card list scrolls above it
        self.log = tk.Text(main, height=5, bg=CARD, fg=FG, relief="flat", font=("Consolas", 9),
                           state="disabled", padx=10, pady=8)
        self.log.pack(side="bottom", fill="x")
        tk.Label(main, text="ACTIVITY", bg=BG, fg=FG, font=(FONT, 9, "bold")).pack(side="bottom", anchor="w", pady=(0, 2))

        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("Kyvo.Vertical.TScrollbar", background=GREY, troughcolor=BG, bordercolor=BG,
                     arrowcolor=FG, lightcolor=GREY, darkcolor=GREY)
        st.map("Kyvo.Vertical.TScrollbar", background=[("active", RED)])

        wrap = tk.Frame(main, bg=BG)
        wrap.pack(fill="both", expand=True, pady=(10, 8))
        self.canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview, style="Kyvo.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=BG)
        win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(win, width=e.width))
        self.scroll_canvas = self.canvas
        self.bind_all("<MouseWheel>", self.on_wheel)

        self.show_page("tweaks")

    def on_wheel(self, e):
        try:
            c = getattr(e.widget.winfo_toplevel(), "scroll_canvas", None)
            if c:
                c.yview_scroll(int(-e.delta / 120), "units")
        except Exception:
            pass

    def show_page(self, name):
        for w in self.inner.winfo_children():
            w.destroy()
        if name == "gaming":
            self.title_lbl.config(text="Gaming")
            self.sub_lbl.config(text="Everything for gaming in one place. Every change can be undone.")
            self.build_gaming()
        else:
            self.title_lbl.config(text="Tweaks")
            self.sub_lbl.config(text="Safe and reversible. Each card shows exactly what it changes.")
            self.build_tweaks()
        tk.Frame(self.inner, bg=BG, height=8).pack()
        for key, (lab, line) in self.tabs.items():
            lab.config(fg=FG if key == name else MUTED)
            line.config(bg=RED if key == name else BG)
        self.canvas.yview_moveto(0)

    def section(self, text):
        tk.Label(self.inner, text="  ".join(text.upper()), bg=BG, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w", pady=(16, 2), padx=2)

    def card(self, title, desc, apply_cmd, undo_cmd=None, tag=None, apply_text="Apply"):
        card = tk.Frame(self.inner, bg=CARD)
        card.pack(fill="x", pady=5, padx=(0, 8))
        tk.Frame(card, bg=RED, width=3).pack(side="left", fill="y")
        right = tk.Frame(card, bg=CARD)
        right.pack(side="right", padx=16)
        left = tk.Frame(card, bg=CARD)
        left.pack(side="left", fill="both", expand=True, padx=16, pady=12)
        top = tk.Frame(left, bg=CARD)
        top.pack(anchor="w")
        tk.Label(top, text=title, bg=CARD, fg=FG, font=(FONT, 11, "bold")).pack(side="left")
        if tag:
            tk.Label(top, text=tag, bg=CARD, fg=RED, font=(FONT, 8, "bold")).pack(side="left", padx=(8, 0))
        lbl = tk.Label(left, text=desc, bg=CARD, fg=MUTED, font=(FONT, 9), wraplength=420, justify="left")
        lbl.pack(anchor="w", pady=(2, 0))
        left.bind("<Configure>", lambda e, l=lbl: l.config(wraplength=max(200, e.width - 10)))
        self.button(right, apply_text, apply_cmd).pack(pady=2, fill="x")
        if undo_cmd:
            self.button(right, "Undo", undo_cmd, color=GREY, hover=GREY_HOVER).pack(pady=2, fill="x")

    # -- pages
    def build_tweaks(self):
        do = self.do
        self.section("Essentials")
        self.card("Clear temp files",
                  "Deletes files in your user Temp folder and Windows\\Temp. Files in use are skipped. "
                  "Deleted files can't be restored.",
                  lambda: do(clear_temp, confirm="Delete temporary files now?"))
        self.card("Flush DNS cache",
                  "Runs 'ipconfig /flushdns'. Clears cached website addresses; Windows rebuilds them automatically.",
                  lambda: do(flush_dns))
        self.card("Game Mode",
                  "Sets the Windows Game Mode switch (HKCU\\Software\\Microsoft\\GameBar) to ON for your account.",
                  lambda: do(game_mode_apply, confirm="Turn Windows Game Mode on?"),
                  lambda: do(game_mode_undo))
        self.card("High Performance power plan",
                  "Switches the active power plan to High Performance. Uses more power and may not exist on some "
                  "laptops. Your previous plan is remembered for Undo.",
                  lambda: do(power_apply, confirm="Switch to the High Performance power plan?"),
                  lambda: do(power_undo))
        self.card("Startup apps",
                  "Shows apps in your own startup list. Disable or re-enable each one. "
                  "System startup entries are never touched.",
                  self.open_startup, apply_text="Manage")

        self.section("Windows feel")
        on, off = reg_pair("transparency", "Transparency effects are off.", "Transparency effects restored.")
        self.card("Turn off transparency effects",
                  "Sets EnableTransparency to 0, removing the see-through blur on the taskbar, Start and windows. "
                  "Gives older graphics a little less to draw.",
                  lambda: do(on), lambda: do(off))
        on, off = reg_pair("menudelay", "Menus will open faster after you sign out and back in.", "Menu delay restored.")
        self.card("Faster menus",
                  "Sets MenuShowDelay to 20 ms (Windows default is 400) so menus open almost instantly. "
                  "Takes effect after you sign out and back in.",
                  lambda: do(on), lambda: do(off))
        on, off = reg_pair("startdelay", "Startup delay removed. Applies from your next sign-in.", "Startup delay restored.")
        self.card("Skip the startup-app delay",
                  "Windows normally waits a few seconds before launching your startup apps. This sets "
                  "StartupDelayInMSec to 0 so they start right away. Applies from your next sign-in.",
                  lambda: do(on), lambda: do(off))
        on, off = reg_pair("tips", "Tips, suggestions and ads are off.", "Tips and suggestions restored.")
        self.card("Turn off tips, suggestions and ads",
                  "Switches off the 'suggested' content in Start, the lock screen, Settings and File Explorer "
                  "(ContentDeliveryManager values). Nothing is uninstalled.",
                  lambda: do(on), lambda: do(off))
        on, off = reg_pair("storagesense", "Storage Sense is on.", "Storage Sense settings restored.")
        self.card("Turn on Storage Sense",
                  "Lets Windows clear temp files and Recycle Bin items older than 30 days when disk space runs low. "
                  "Your Downloads folder is not touched.",
                  lambda: do(on), lambda: do(off))

        self.section("Cleanup & disk space")
        self.card("Turn off hibernation", "Runs 'powercfg /h off', deleting hiberfil.sys (roughly the size of your RAM) "
                  "to free disk space. Also disables Fast Startup. Undo turns hibernation back on.",
                  lambda: do(hibernate_off, confirm="Turn hibernation off? This also disables Fast Startup."),
                  lambda: do(hibernate_on), tag="NEEDS ADMIN")
        self.card("Clear Windows Update download cache",
                  "Briefly stops the update services, empties SoftwareDistribution\\Download, then restarts them. "
                  "Windows re-downloads anything it still needs. Deleted files can't be restored.",
                  lambda: do(clear_update_cache, confirm="Clear downloaded Windows Update files?"), tag="NEEDS ADMIN")
        self.card("Clear thumbnail cache",
                  "Deletes thumbcache and iconcache files in Explorer's cache folder. Windows rebuilds them as you "
                  "open folders. Files in use are skipped.",
                  lambda: do(clear_thumbs, confirm="Clear the thumbnail cache?"))
        self.card("Clear Edge & Chrome cache",
                  "Empties the Cache, Code Cache and GPUCache folders only. Logins, history, bookmarks and "
                  "passwords are never touched. Close your browser first for best results.",
                  lambda: do(clear_browser_cache, confirm="Clear Edge and Chrome cache files?"))
        self.card("Clear crash dumps & error reports",
                  "Deletes old crash dumps and Windows Error Reporting files. Some system-wide locations "
                  "need administrator rights. Deleted files can't be restored.",
                  lambda: do(clear_dumps, confirm="Delete crash dumps and error reports?"), tag="BEST AS ADMIN")
        self.card("Empty Recycle Bin",
                  "Permanently deletes everything in the Recycle Bin on all drives. This can't be undone.",
                  lambda: do(empty_recycle_bin, confirm="Permanently empty the Recycle Bin?"))

    def build_gaming(self):
        do = self.do
        self.section("Gaming Mode")
        self.gaming_mode_card()
        self.section("Control centre")
        self.card("Background apps",
                  "See which apps are running while you play, biggest memory users first, and close the ones you "
                  "don't need. Windows itself and security tools are never listed.",
                  self.open_bg_apps, apply_text="Open")
        self.card("Windows game settings",
                  "Game Mode, background recording, windowed-game optimizations and more, each as a simple switch "
                  "with a plain-English explanation. Your originals can be restored.",
                  self.open_game_settings, apply_text="Open")
        self.card("Startup apps",
                  "Choose which of your apps launch when you sign in. Fewer means a quicker start and more free memory.",
                  self.open_startup, apply_text="Manage")
        self.card("Power plans",
                  "See every power plan on your PC and switch between them. Can add High Performance or Ultimate "
                  "Performance if Windows is hiding them.",
                  self.open_power, apply_text="Choose")
        self.card("Game profiles",
                  "One-click setups for Fortnite, Valorant and Minecraft, with simple in-game tips for each. "
                  "Optional launch button included.",
                  self.open_profiles, apply_text="Open")
        self.card("Gaming settings explained",
                  "What FPS, input lag, Game Mode, V-Sync, mouse acceleration and the rest actually mean, in plain language.",
                  self.open_glossary, apply_text="Read")

        self.section("Extra gaming tweaks")
        self.card("Turn off mouse acceleration",
                  "Disables 'Enhance pointer precision' so the cursor moves 1:1 with your hand, which many "
                  "players prefer for aiming. Applies instantly; Undo restores your old values.",
                  lambda: do(mouse_accel_off), lambda: do(mouse_accel_undo))
        self.card("Reduce animations",
                  "Turns off window, menu, tooltip, combo-box and list animations plus fade effects for a snappier "
                  "desktop. Cosmetic only; Undo restores each setting exactly as it was.",
                  lambda: do(animations_off), lambda: do(animations_undo))

    def gaming_mode_card(self):
        card = tk.Frame(self.inner, bg=CARD)
        card.pack(fill="x", pady=5, padx=(0, 8))
        tk.Frame(card, bg=RED, width=3).pack(side="left", fill="y")
        right = tk.Frame(card, bg=CARD)
        right.pack(side="right", padx=16)
        left = tk.Frame(card, bg=CARD)
        left.pack(side="left", fill="both", expand=True, padx=16, pady=14)
        top = tk.Frame(left, bg=CARD)
        top.pack(anchor="w")
        tk.Label(top, text="Gaming Mode", bg=CARD, fg=FG, font=(FONT, 13, "bold")).pack(side="left")
        self.gm_status = tk.Label(top, text="", bg=CARD, fg=MUTED, font=(FONT, 9, "bold"))
        self.gm_status.pack(side="left", padx=(10, 0))
        lbl = tk.Label(left, text="One switch for your gaming session: turns on Windows Game Mode, selects the High "
                                  "Performance power plan and stops background game recording. Turn it off and "
                                  "everything returns to how it was. This removes waste; it doesn't promise extra FPS.",
                       bg=CARD, fg=MUTED, font=(FONT, 9), wraplength=420, justify="left")
        lbl.pack(anchor="w", pady=(3, 0))
        left.bind("<Configure>", lambda e, l=lbl: l.config(wraplength=max(200, e.width - 10)))
        self.gm_btn = self.button(right, "Turn on", self.toggle_gaming_mode)
        self.gm_btn.pack(fill="x")
        self.refresh_gm()

    def refresh_gm(self):
        try:
            on = bool(load_state().get("gaming_mode"))
            self.gm_status.config(text="● ON" if on else "● OFF", fg=RED_HOVER if on else MUTED)
            self.gm_btn.base, self.gm_btn.hover = (GREY, GREY_HOVER) if on else (RED, RED_HOVER)
            self.gm_btn.config(text="Turn off" if on else "Turn on", bg=self.gm_btn.base)
        except (tk.TclError, AttributeError):
            pass

    def toggle_gaming_mode(self):
        if load_state().get("gaming_mode"):
            self.do(gaming_mode_off, then=self.refresh_gm)
        else:
            self.do(gaming_mode_on, then=self.refresh_gm,
                    confirm="Turn on Gaming Mode?\n\nThis switches on Game Mode, selects the High Performance power "
                            "plan (if your PC has it) and stops background game recording. Turn it off any time to "
                            "restore your previous settings.")

    # -- popup helpers
    def guard(self):
        if os.name != "nt" or winreg is None:
            self.write("This only works on Windows.")
            return True
        return False

    def popup(self, title, subtitle, w=640, h=560):
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.geometry(f"{w}x{h}")
        tk.Label(win, text=title, bg=BG, fg=FG, font=(FONT, 14, "bold")).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(win, text=subtitle, bg=BG, fg=MUTED, font=(FONT, 9), wraplength=w - 60,
                 justify="left").pack(anchor="w", padx=20, pady=(0, 8))
        return win

    def make_scroll(self, win):
        wrap = tk.Frame(win, bg=BG)
        wrap.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        c = tk.Canvas(wrap, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=c.yview, style="Kyvo.Vertical.TScrollbar")
        c.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(c, bg=BG)
        w = c.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: c.configure(scrollregion=c.bbox("all")))
        c.bind("<Configure>", lambda e: c.itemconfig(w, width=e.width))
        win.scroll_canvas = c
        return inner

    def wrapped(self, parent, text, **kw):
        lbl = tk.Label(parent, text=text, justify="left", wraplength=kw.pop("wrap", 440), **kw)
        parent.bind("<Configure>", lambda e, l=lbl: l.config(wraplength=max(180, e.width - 10)), add="+")
        return lbl

    # -- Windows game settings
    def open_game_settings(self):
        if self.guard():
            return
        win = self.popup("Windows game settings",
                         "Simple switches for the Windows gaming features, explained in plain English. "
                         "The first time you change one, your original value is remembered so you can reset it.", 680, 640)
        top = tk.Frame(win, bg=BG)
        top.pack(fill="x", padx=20, pady=(0, 8))
        inner = self.make_scroll(win)
        rows = {}

        def refresh():
            for s in GAME_SETTINGS:
                on = gs_get(s["id"])
                lab, btn = rows[s["id"]]
                lab.config(text="ON" if on else "OFF", fg=RED_HOVER if on else MUTED)
                btn.config(text="Turn off" if on else "Turn on")

        self.button(top, "Apply recommended", lambda: self.do(gs_recommended, then=refresh)).pack(side="left")
        self.button(top, "Reset to my originals", lambda: self.do(gs_reset, then=refresh),
                    color=GREY, hover=GREY_HOVER).pack(side="left", padx=8)

        for s in GAME_SETTINGS:
            card = tk.Frame(inner, bg=CARD)
            card.pack(fill="x", pady=4, padx=(0, 8))
            tk.Frame(card, bg=RED, width=3).pack(side="left", fill="y")
            right = tk.Frame(card, bg=CARD)
            right.pack(side="right", padx=16)
            left = tk.Frame(card, bg=CARD)
            left.pack(side="left", fill="both", expand=True, padx=14, pady=10)
            head = tk.Frame(left, bg=CARD)
            head.pack(anchor="w")
            tk.Label(head, text=s["title"], bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(side="left")
            rec = {True: "RECOMMENDED: ON", False: "RECOMMENDED: OFF", None: "YOUR CHOICE"}[s["rec"]]
            tk.Label(head, text=rec, bg=CARD, fg=RED, font=(FONT, 7, "bold")).pack(side="left", padx=(8, 0))
            self.wrapped(left, s["plain"], bg=CARD, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(2, 0))
            lab = tk.Label(right, text="", bg=CARD, fg=MUTED, font=(FONT, 10, "bold"))
            lab.pack()
            btn = self.button(right, "", lambda sid=s["id"]: self.do(lambda: gs_toggle(sid), then=refresh),
                              color=GREY, hover=GREY_HOVER)
            btn.pack(pady=(2, 0), fill="x")
            rows[s["id"]] = (lab, btn)
        refresh()

    # -- background apps
    def open_bg_apps(self):
        if self.guard():
            return
        win = self.popup("Background apps",
                         "Apps with an open window, biggest memory users first. Tick the ones you don't need while "
                         "gaming, then close them. Windows itself and security tools are never listed.", 660, 620)
        bar = tk.Frame(win, bg=BG)
        bar.pack(fill="x", padx=20, pady=(0, 8))
        inner = self.make_scroll(win)
        checks = []

        def render():
            for w in inner.winfo_children():
                w.destroy()
            checks.clear()
            try:
                apps = list_user_apps()
            except Exception as e:
                tk.Label(inner, text=f"Couldn't read running apps: {e}", bg=BG, fg=MUTED).pack(anchor="w")
                return
            if not apps:
                tk.Label(inner, text="No other apps with open windows were found.", bg=BG, fg=MUTED).pack(anchor="w")
                return
            for name, title, mem, count in apps:
                var = tk.BooleanVar(value=False)
                row = tk.Frame(inner, bg=CARD)
                row.pack(fill="x", pady=3, padx=(0, 8))
                tk.Checkbutton(row, variable=var, bg=CARD, activebackground=CARD, selectcolor=BG, bd=0,
                               highlightthickness=0).pack(side="left", padx=(10, 0))
                text = tk.Frame(row, bg=CARD)
                text.pack(side="left", fill="x", expand=True, padx=8, pady=8)
                tk.Label(text, text=name.replace(".exe", "") + (f"   x{count}" if count > 1 else ""),
                         bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(anchor="w")
                tk.Label(text, text=title[:60], bg=CARD, fg=MUTED, font=(FONT, 8)).pack(anchor="w")
                tk.Label(row, text=f"{mem:.0f} MB", bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(side="right", padx=14)
                checks.append((name, var))

        def close(force):
            names = [n for n, v in checks if v.get()]
            if not names:
                self.write("Tick at least one app first.")
                return
            if force:
                msg = f"Force close {len(names)} app(s)? Any unsaved work in them will be lost."
            else:
                msg = f"Close {len(names)} app(s)? Save your work first; they may ask to save."
            self.do(lambda: close_apps(names, force), confirm=msg, then=render)

        self.button(bar, "Close selected", lambda: close(False)).pack(side="left")
        self.button(bar, "Force close", lambda: close(True), color=GREY, hover=GREY_HOVER).pack(side="left", padx=8)
        self.button(bar, "Refresh", render, color=GREY, hover=GREY_HOVER).pack(side="left")
        render()

    # -- power plans
    def open_power(self):
        if self.guard():
            return
        win = self.popup("Power plans",
                         "A power plan decides how hard Windows keeps your CPU working. Pick one and it switches "
                         "instantly. Your original plan is remembered, so the Undo on the Essentials card still works.",
                         640, 540)
        bar = tk.Frame(win, bg=BG)
        bar.pack(fill="x", padx=20, pady=(0, 8))
        inner = self.make_scroll(win)

        def render():
            for w in inner.winfo_children() + bar.winfo_children():
                w.destroy()
            plans = list_plans()
            if not plans:
                tk.Label(inner, text="Couldn't read your power plans.", bg=BG, fg=MUTED).pack(anchor="w")
                return
            for guid, name, active in plans:
                row = tk.Frame(inner, bg=CARD)
                row.pack(fill="x", pady=4, padx=(0, 8))
                tk.Frame(row, bg=RED if active else GREY, width=3).pack(side="left", fill="y")
                text = tk.Frame(row, bg=CARD)
                text.pack(side="left", fill="both", expand=True, padx=14, pady=10)
                head = tk.Frame(text, bg=CARD)
                head.pack(anchor="w")
                tk.Label(head, text=name, bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(side="left")
                if active:
                    tk.Label(head, text="ACTIVE", bg=CARD, fg=RED, font=(FONT, 8, "bold")).pack(side="left", padx=(8, 0))
                self.wrapped(text, PLAN_NOTES.get(name.lower(), "A custom plan."), bg=CARD, fg=MUTED,
                             font=(FONT, 9)).pack(anchor="w", pady=(2, 0))
                if not active:
                    self.button(row, "Use this plan",
                                lambda g=guid, n=name: self.do(lambda: set_plan(g, n), then=render)
                                ).pack(side="right", padx=14)
            have = {g for g, _, _ in plans}
            if HIGH_PERF not in have:
                self.button(bar, "Add High Performance", lambda: self.do(
                    lambda: add_plan(HIGH_PERF, "High Performance"), then=render),
                    color=GREY, hover=GREY_HOVER).pack(side="left", padx=(0, 8))
            if ULTIMATE not in have:
                self.button(bar, "Add Ultimate Performance", lambda: self.do(
                    lambda: add_plan(ULTIMATE, "Ultimate Performance"), then=render),
                    color=GREY, hover=GREY_HOVER).pack(side="left")

        render()

    # -- game profiles
    def open_profiles(self):
        if self.guard():
            return
        win = self.popup("Game profiles",
                         "One click turns on Gaming Mode plus extras for that game. KYVØ never touches game files or "
                         "anti-cheat. 'Undo profile' puts everything back. Tip: close your browser first in Background apps.",
                         700, 700)
        inner = self.make_scroll(win)
        for game, p in PROFILES.items():
            card = tk.Frame(inner, bg=CARD)
            card.pack(fill="x", pady=6, padx=(0, 8))
            tk.Frame(card, bg=RED, width=3).pack(side="left", fill="y")
            body = tk.Frame(card, bg=CARD)
            body.pack(side="left", fill="both", expand=True, padx=16, pady=12)
            tk.Label(body, text=game, bg=CARD, fg=FG, font=(FONT, 13, "bold")).pack(anchor="w")
            self.wrapped(body, p["does"], bg=CARD, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(2, 8))
            tk.Label(body, text="IN-GAME TIPS", bg=CARD, fg=FG, font=(FONT, 8, "bold")).pack(anchor="w")
            for tip in p["tips"]:
                self.wrapped(body, "•  " + tip, bg=CARD, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=1)
            btns = tk.Frame(body, bg=CARD)
            btns.pack(anchor="w", pady=(10, 0))
            self.button(btns, "Apply profile", lambda e=p["extras"]: self.do(
                lambda: gaming_mode_on(e), then=self.refresh_gm)).pack(side="left")
            self.button(btns, "Apply & launch", lambda e=p["extras"], l=p["launch"]: self.do(
                lambda: gaming_mode_on(e) + " " + l(), then=self.refresh_gm)).pack(side="left", padx=8)
            self.button(btns, "Undo profile", lambda: self.do(gaming_mode_off, then=self.refresh_gm),
                        color=GREY, hover=GREY_HOVER).pack(side="left")
        tk.Label(inner, text="Results vary by PC. These profiles remove waste; they don't guarantee more FPS.",
                 bg=BG, fg=MUTED, font=(FONT, 8)).pack(anchor="w", pady=(4, 0))

    # -- plain-language glossary
    def open_glossary(self):
        win = self.popup("Gaming settings explained", "What the gaming words and settings really mean, in plain language.", 640, 640)
        inner = self.make_scroll(win)
        for term, text in GLOSSARY:
            row = tk.Frame(inner, bg=CARD)
            row.pack(fill="x", pady=4, padx=(0, 8))
            tk.Frame(row, bg=RED, width=3).pack(side="left", fill="y")
            body = tk.Frame(row, bg=CARD)
            body.pack(side="left", fill="both", expand=True, padx=14, pady=10)
            tk.Label(body, text=term, bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(anchor="w")
            self.wrapped(body, text, bg=CARD, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(2, 0))

    # -- actions
    def write(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", f"[{time.strftime('%H:%M')}]  {msg}\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def set_busy(self, delta):
        self.busy = max(0, self.busy + delta)
        self.status.config(text="Working..." if self.busy else "Ready")

    def do(self, func, confirm=None, then=None):
        if os.name != "nt" or winreg is None:
            self.write("These tweaks only work on Windows.")
            return
        if confirm and not messagebox.askokcancel("KYVØ TWEAKS", confirm):
            return
        self.set_busy(1)

        def worker():
            try:
                msg = func()
            except Exception as e:
                msg = f"Failed: {e}"
            self.after(0, lambda: (self.write(msg), self.set_busy(-1), then() if then else None))

        threading.Thread(target=worker, daemon=True).start()

    def relaunch_admin(self):
        try:
            if getattr(sys, "frozen", False):
                exe, params = sys.executable, ""
            else:
                exe, params = sys.executable, f'"{os.path.abspath(__file__)}"'
            r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
            if r > 32:
                self.destroy()
            else:
                self.write("Administrator request was cancelled.")
        except Exception as e:
            self.write(f"Could not restart as administrator: {e}")

    def open_startup(self):
        if os.name != "nt" or winreg is None:
            self.write("Startup manager only works on Windows.")
            return
        win = tk.Toplevel(self)
        win.title("Startup apps")
        win.configure(bg=BG)
        win.geometry("560x420")
        tk.Label(win, text="Your startup apps", bg=BG, fg=FG, font=(FONT, 14, "bold")).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(win, text="Disabling stops an app launching at sign-in. You can re-enable it anytime.",
                 bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w", padx=20, pady=(0, 8))
        box = tk.Frame(win, bg=BG)
        box.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        items = list_startup()
        if not items:
            tk.Label(box, text="No user startup entries found.", bg=BG, fg=MUTED).pack(anchor="w")
        for name, path in items:
            row = tk.Frame(box, bg=CARD)
            row.pack(fill="x", pady=4)
            text = tk.Frame(row, bg=CARD)
            text.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            tk.Label(text, text=name, bg=CARD, fg=FG, font=(FONT, 10, "bold")).pack(anchor="w")
            tk.Label(text, text=path[:70], bg=CARD, fg=MUTED, font=(FONT, 8)).pack(anchor="w")
            btn = self.button(row, "", None)
            btn.pack(side="right", padx=12)

            def refresh(b=btn, n=name):
                on = startup_enabled(n)
                b.base = RED if on else GREY
                b.hover = RED_HOVER if on else GREY_HOVER
                b.config(text="Disable" if on else "Enable", bg=b.base)

            def toggle(n=name, r=refresh):
                try:
                    set_startup(n, not startup_enabled(n))
                    self.write(f"{n}: startup {'enabled' if startup_enabled(n) else 'disabled'}.")
                except Exception as e:
                    self.write(f"Could not change {n}: {e}")
                r()

            btn.config(command=toggle)
            refresh()


if __name__ == "__main__":
    App().mainloop()
