"""DSO Account Manager - multi-account auto-login wrapper for Drakensang Online.

Install:  pip install ttkbootstrap keyring pygetwindow pystray pillow
Run:      python main.py

Profile labels, usernames, launcher path, language and theme live in dso_config.json.
Passwords are stored only in the Windows Credential Manager (via keyring).
"""

import ctypes
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tkinter import filedialog

import pygetwindow as gw
import ttkbootstrap as ttk
from PIL import Image, ImageDraw, ImageFont, ImageTk

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
# Must not contain "Drakensang", or the app could detect its own window.
APP_TITLE = "DSO Account Manager"
INSTANCE_NAME = "DSOAccountManager.Show"  # lets a second start reopen the first one
WINDOW_KEYWORD = "Drakensang"
WINDOW_TIMEOUT = 30.0   # seconds to wait for the launcher window
PAGE_LOAD_DELAY = 3.5   # seconds for the login form to load; raise on slow PCs
FORM_TIMEOUT = 20.0     # extra seconds to wait for the login form to appear
KEY_DELAY = 0.015       # pause between typed characters
STEP_DELAY = 0.15       # pause between steps (clear, TAB, ENTER...)

# The launcher keeps its login session here and, while it exists, skips the form.
SESSION_FILE = Path(tempfile.gettempdir()) / "DSOClient" / "cookies.ini"

# Login form layout, as fractions of the launcher's client area.
FIELD_CENTER_X = 0.848
FIELD_EDGE_X = 0.949    # inside the fields, but to the right of any text
USERNAME_Y = 0.234
PASSWORD_Y = 0.292

# Next to the script, or next to the .exe when bundled with PyInstaller.
BASE_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
CONFIG_PATH = BASE_DIR / "dso_config.json"

# --------------------------------------------------------------------------
# Translations
# --------------------------------------------------------------------------
LANGUAGES = {"EN": "English", "IT": "Italiano", "FR": "Français"}

TEXTS = {
    "EN": {
        "profile_note": "Choose the account to log in with",
        "language_note": "The language of the app",
        "theme": "Theme",
        "theme_note": "Light or dark appearance",
        "light": "Light",
        "settings": "Settings",
        "language": "Language",
        "tray_show": "Open",
        "tray_exit": "Exit",
        "submitted": 'Credentials sent for "{name}".',
        "tray_note": 'Credentials sent for "{name}". The app is still running here.',
        "dark": "Dark",
        "launcher": "Launcher executable",
        "launcher_hint": "Path to thinclient.exe",
        "browse": "Browse",
        "select_exe": "Select the launcher executable",
        "executables": "Executables",
        "all_files": "All files",
        "profile": "Account profile",
        "no_profiles": "No profiles saved",
        "add": "Add profile",
        "delete": "Delete",
        "launch": "LAUNCH & LOGIN",
        "add_title": "New profile",
        "label": "Profile name",
        "username": "Username / Email",
        "password": "Password",
        "save": "Save",
        "cancel": "Cancel",
        "delete_title": "Delete profile",
        "delete_confirm": 'Delete the profile "{name}" and its saved password?',
        "err_fields": "All fields are required.",
        "err_duplicate": "A profile with this name already exists.",
        "err_keyring": "Windows Credential Manager error: {detail}",
        "err_config": "Cannot save the configuration: {detail}",
        "ready": "Ready",
        "path_saved": "Launcher path saved.",
        "profile_saved": 'Profile "{name}" saved.',
        "profile_deleted": 'Profile "{name}" deleted.',
        "err_path": "Select a valid launcher executable first.",
        "err_no_profile": "Add or select a profile first.",
        "err_no_password": "No saved password for this profile. Delete it and add it again.",
        "starting": "Starting the launcher...",
        "waiting": "Waiting for the launcher window... {seconds}s",
        "loading": "Window found, loading the login page...",
        "typing": "Entering credentials...",
        "err_timeout": "Launcher window not found. If it was already open, close it and retry.",
        "err_focus": "The launcher lost focus: login stopped for safety.",
        "err_form": "Login form not found: nothing was typed. Close the launcher and retry.",
        "err_admin": "The launcher needs administrator rights. Run this app as administrator.",
        "err_generic": "Error: {detail}",
    },
    "IT": {
        "profile_note": "Scegli l'account con cui accedere",
        "language_note": "La lingua dell'app",
        "theme": "Tema",
        "theme_note": "Aspetto chiaro o scuro",
        "light": "Chiaro",
        "settings": "Impostazioni",
        "language": "Lingua",
        "tray_show": "Apri",
        "tray_exit": "Esci",
        "submitted": 'Credenziali inviate per "{name}".',
        "tray_note": 'Credenziali inviate per "{name}". L\'app è ancora attiva qui.',
        "dark": "Scuro",
        "launcher": "Eseguibile del launcher",
        "launcher_hint": "Percorso di thinclient.exe",
        "browse": "Sfoglia",
        "select_exe": "Seleziona l'eseguibile del launcher",
        "executables": "Eseguibili",
        "all_files": "Tutti i file",
        "profile": "Profilo account",
        "no_profiles": "Nessun profilo salvato",
        "add": "Aggiungi profilo",
        "delete": "Elimina",
        "launch": "AVVIA E LOGGA",
        "add_title": "Nuovo profilo",
        "label": "Nome profilo",
        "username": "Nome utente / Email",
        "password": "Password",
        "save": "Salva",
        "cancel": "Annulla",
        "delete_title": "Elimina profilo",
        "delete_confirm": 'Eliminare il profilo "{name}" e la password salvata?',
        "err_fields": "Tutti i campi sono obbligatori.",
        "err_duplicate": "Esiste già un profilo con questo nome.",
        "err_keyring": "Errore di Gestione credenziali di Windows: {detail}",
        "err_config": "Impossibile salvare la configurazione: {detail}",
        "ready": "Pronto",
        "path_saved": "Percorso del launcher salvato.",
        "profile_saved": 'Profilo "{name}" salvato.',
        "profile_deleted": 'Profilo "{name}" eliminato.',
        "err_path": "Seleziona prima un eseguibile valido del launcher.",
        "err_no_profile": "Aggiungi o seleziona prima un profilo.",
        "err_no_password": "Nessuna password salvata per questo profilo. Eliminalo e aggiungilo di nuovo.",
        "starting": "Avvio del launcher...",
        "waiting": "In attesa della finestra del launcher... {seconds}s",
        "loading": "Finestra trovata, caricamento della pagina di login...",
        "typing": "Inserimento delle credenziali...",
        "err_timeout": "Finestra del launcher non trovata. Se era già aperto, chiudilo e riprova.",
        "err_focus": "Il launcher ha perso il focus: login interrotto per sicurezza.",
        "err_form": "Modulo di login non trovato: non è stato digitato nulla. Chiudi il launcher e riprova.",
        "err_admin": "Il launcher richiede i diritti di amministratore. Esegui questa app come amministratore.",
        "err_generic": "Errore: {detail}",
    },
    "FR": {
        "profile_note": "Choisissez le compte à connecter",
        "language_note": "La langue de l'application",
        "theme": "Thème",
        "theme_note": "Apparence claire ou sombre",
        "light": "Clair",
        "settings": "Paramètres",
        "language": "Langue",
        "tray_show": "Ouvrir",
        "tray_exit": "Quitter",
        "submitted": 'Identifiants envoyés pour "{name}".',
        "tray_note": 'Identifiants envoyés pour "{name}". L\'application reste active ici.',
        "dark": "Sombre",
        "launcher": "Exécutable du launcher",
        "launcher_hint": "Chemin de thinclient.exe",
        "browse": "Parcourir",
        "select_exe": "Sélectionnez l'exécutable du launcher",
        "executables": "Exécutables",
        "all_files": "Tous les fichiers",
        "profile": "Profil du compte",
        "no_profiles": "Aucun profil enregistré",
        "add": "Ajouter un profil",
        "delete": "Supprimer",
        "launch": "LANCER ET CONNECTER",
        "add_title": "Nouveau profil",
        "label": "Nom du profil",
        "username": "Nom d'utilisateur / E-mail",
        "password": "Mot de passe",
        "save": "Enregistrer",
        "cancel": "Annuler",
        "delete_title": "Supprimer le profil",
        "delete_confirm": 'Supprimer le profil "{name}" et son mot de passe enregistré ?',
        "err_fields": "Tous les champs sont obligatoires.",
        "err_duplicate": "Un profil portant ce nom existe déjà.",
        "err_keyring": "Erreur du Gestionnaire d'identification Windows : {detail}",
        "err_config": "Impossible d'enregistrer la configuration : {detail}",
        "ready": "Prêt",
        "path_saved": "Chemin du launcher enregistré.",
        "profile_saved": 'Profil "{name}" enregistré.',
        "profile_deleted": 'Profil "{name}" supprimé.',
        "err_path": "Sélectionnez d'abord un exécutable valide du launcher.",
        "err_no_profile": "Ajoutez ou sélectionnez d'abord un profil.",
        "err_no_password": "Aucun mot de passe enregistré pour ce profil. Supprimez-le puis ajoutez-le à nouveau.",
        "starting": "Démarrage du launcher...",
        "waiting": "En attente de la fenêtre du launcher... {seconds}s",
        "loading": "Fenêtre trouvée, chargement de la page de connexion...",
        "typing": "Saisie des identifiants...",
        "err_timeout": "Fenêtre du launcher introuvable. S'il était déjà ouvert, fermez-le et réessayez.",
        "err_focus": "Le launcher a perdu le focus : connexion interrompue par sécurité.",
        "err_form": "Formulaire de connexion introuvable : rien n'a été saisi. Fermez le launcher et réessayez.",
        "err_admin": "Le launcher requiert les droits d'administrateur. Lancez cette application en tant qu'administrateur.",
        "err_generic": "Erreur : {detail}",
    },
}


# --------------------------------------------------------------------------
# Entries of the settings menu
#
# To add a setting, add one Setting below and its texts to TEXTS. The menu
# shows it, and the config file loads, validates and saves it, automatically.
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Setting:
    key: str        # name in dso_config.json
    title: str      # key in TEXTS
    note: str       # description, key in TEXTS
    icon: str       # name in GLYPHS
    options: dict   # saved value -> label (a key in TEXTS, or plain text)
    option_icons: dict  # saved value -> name in GLYPHS, or language code for a flag
    default: str
    on_change: str  # App method that applies the new value


SETTINGS = (
    Setting("language", "language", "language_note", "language", LANGUAGES,
            {code: code for code in LANGUAGES}, "EN", "_refresh_texts"),
    Setting("theme", "theme", "theme_note", "theme", {"light": "light", "dark": "dark"},
            {"light": "light", "dark": "dark"}, "dark", "_change_theme"),
)


# --------------------------------------------------------------------------
# Config and password storage
# --------------------------------------------------------------------------
def load_config() -> dict:
    """Read dso_config.json, ignoring anything missing or malformed."""
    config = {setting.key: setting.default for setting in SETTINGS}
    config |= {"launcher_path": "", "profiles": []}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("unexpected format")
    except FileNotFoundError:
        return config
    except (OSError, ValueError):
        # Keep a copy of an unreadable file instead of silently overwriting it.
        try:
            os.replace(CONFIG_PATH, CONFIG_PATH.with_suffix(".json.bak"))
        except OSError:
            pass
        return config

    for setting in SETTINGS:
        value = data.get(setting.key)
        if isinstance(value, str) and value in setting.options:
            config[setting.key] = value
    if isinstance(data.get("launcher_path"), str):
        config["launcher_path"] = data["launcher_path"]
    profiles = data.get("profiles")
    for item in profiles if isinstance(profiles, list) else []:
        if (isinstance(item, dict) and isinstance(item.get("label"), str)
                and isinstance(item.get("username"), str)):
            config["profiles"].append({"label": item["label"], "username": item["username"]})
    return config


def save_config(config: dict) -> None:
    """Write to a temp file, then swap, so a crash cannot corrupt the config."""
    temp = CONFIG_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, CONFIG_PATH)


@lru_cache
def vault():
    """Windows Credential Manager. Loaded on first use, to start faster.

    Using this backend directly means keyring can never pick a less secure one.
    """
    from keyring.backends.Windows import WinVaultKeyring
    return WinVaultKeyring()


def credential_name(label: str) -> str:
    """One separate Credential Manager entry per profile."""
    return f"DSOAccountManager:{label}"


# --------------------------------------------------------------------------
# Keyboard and mouse input (Win32 SendInput)
#
# Characters are sent as Unicode, so "@", accents and symbols work on every
# keyboard layout (pyautogui mistypes "@" on Italian/French ones), and the
# password never passes through the clipboard.
# --------------------------------------------------------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)

VK_BACK, VK_TAB, VK_RETURN, VK_CONTROL, VK_MENU, VK_A = 0x08, 0x09, 0x0D, 0x11, 0x12, 0x41
INPUT_KEYBOARD, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 1, 0x0002, 0x0004
INPUT_MOUSE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0, 0x0002, 0x0004


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetParent.argtypes = (wintypes.HWND,)
user32.GetParent.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.IsWindow.argtypes = (wintypes.HWND,)
user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.GetDC.argtypes = (wintypes.HWND,)
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
gdi32 = ctypes.WinDLL("gdi32")
gdi32.GetPixel.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int)
gdi32.GetPixel.restype = wintypes.DWORD


def send_keys(events: list) -> None:
    """Send (virtual_key, scan_code, flags) events in one atomic call."""
    array = (INPUT * len(events))()
    for item, (vk, scan, flags) in zip(array, events):
        item.type = INPUT_KEYBOARD
        item.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    if user32.SendInput(len(events), array, ctypes.sizeof(INPUT)) != len(events):
        raise ctypes.WinError(ctypes.get_last_error())


def press(*keys: int) -> None:
    """Press a key or combination, e.g. press(VK_CONTROL, VK_A)."""
    scans = [(vk, user32.MapVirtualKeyW(vk, 0)) for vk in keys]
    send_keys([(vk, scan, 0) for vk, scan in scans]
              + [(vk, scan, KEYEVENTF_KEYUP) for vk, scan in reversed(scans)])


def client_point(hwnd: int, x: float, y: float) -> tuple:
    """Convert fractions of a window's client area to screen coordinates."""
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    point = wintypes.POINT(int(rect.right * x), int(rect.bottom * y))
    user32.ClientToScreen(hwnd, ctypes.byref(point))
    return point.x, point.y


def is_light(x: int, y: int) -> bool:
    """True if the screen pixel is nearly white, like the login fields."""
    dc = user32.GetDC(None)
    color = gdi32.GetPixel(dc, x, y)
    user32.ReleaseDC(None, dc)
    return color != 0xFFFFFFFF and min(color & 0xFF, color >> 8 & 0xFF, color >> 16 & 0xFF) > 215


def click(x: int, y: int) -> None:
    user32.SetCursorPos(x, y)
    time.sleep(0.05)
    events = (INPUT * 2)()
    for item, flag in zip(events, (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP)):
        item.type = INPUT_MOUSE
        item.u.mi = MOUSEINPUT(0, 0, 0, flag, 0, 0)
    if user32.SendInput(2, events, ctypes.sizeof(INPUT)) != 2:
        raise ctypes.WinError(ctypes.get_last_error())


# --------------------------------------------------------------------------
# Auto-login sequence (runs in a worker thread, never touches the GUI)
# --------------------------------------------------------------------------
class LoginError(Exception):
    """An expected failure, carrying the translation key of its message."""


def require_focus(hwnd: int) -> None:
    """Abort rather than type credentials into some other window."""
    if user32.GetForegroundWindow() != hwnd:
        raise LoginError("err_focus")


def press_in(hwnd: int, *keys: int) -> None:
    require_focus(hwnd)
    press(*keys)
    time.sleep(STEP_DELAY)


def type_in(hwnd: int, text: str) -> None:
    raw = text.encode("utf-16-le")
    for i in range(0, len(raw), 2):
        unit = int.from_bytes(raw[i:i + 2], "little")
        require_focus(hwnd)
        send_keys([(0, unit, KEYEVENTF_UNICODE), (0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)])
        time.sleep(KEY_DELAY)
    time.sleep(STEP_DELAY)


def wait_for_launcher(known_windows: set, set_status):
    """Return the launcher window once it is open and its page had time to load.

    Windows that existed before the launch are ignored: they may be a browser
    tab about Drakensang, or another account that is already playing.
    """
    deadline = time.monotonic() + WINDOW_TIMEOUT
    while (remaining := deadline - time.monotonic()) > 0:
        for window in gw.getWindowsWithTitle(WINDOW_KEYWORD):
            if window._hWnd in known_windows:
                continue
            set_status("loading")
            time.sleep(PAGE_LOAD_DELAY)
            if user32.IsWindow(window._hWnd):
                return window
            break  # it was only a splash screen: keep looking
        else:
            set_status("waiting", seconds=int(remaining) + 1)
            time.sleep(0.25)
    raise LoginError("err_timeout")


def bring_to_front(window) -> None:
    for _ in range(5):
        try:
            if window.isMinimized:
                window.restore()
            window.activate()
        except gw.PyGetWindowException:
            # Windows may refuse a focus change; a tap on ALT lifts the block.
            press(VK_MENU)
            user32.SetForegroundWindow(window._hWnd)
        time.sleep(0.2)
        if user32.GetForegroundWindow() == window._hWnd:
            return
    raise LoginError("err_focus")


def clear_session() -> None:
    """Forget the last account, so the launcher opens on the login form."""
    try:
        os.replace(SESSION_FILE, SESSION_FILE.with_suffix(".ini.bak"))
    except FileNotFoundError:
        pass


def wait_for_form(hwnd: int) -> None:
    """Wait until both login fields are visible, so nothing is typed elsewhere."""
    deadline = time.monotonic() + FORM_TIMEOUT
    while time.monotonic() < deadline:
        require_focus(hwnd)
        if all(is_light(*client_point(hwnd, FIELD_EDGE_X, y)) for y in (USERNAME_Y, PASSWORD_Y)):
            return
        time.sleep(0.25)
    raise LoginError("err_form")


def run_login(exe: str, username: str, password: str, set_status) -> None:
    # Use real pixels in this thread, whatever the scaling of each monitor.
    user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    set_status("starting")
    known_windows = {window._hWnd for window in gw.getAllWindows()}
    clear_session()
    try:
        subprocess.Popen([exe], cwd=os.path.dirname(exe))
    except OSError as error:
        if getattr(error, "winerror", None) == 740:  # ERROR_ELEVATION_REQUIRED
            raise LoginError("err_admin") from error
        raise

    window = wait_for_launcher(known_windows, set_status)
    hwnd = window._hWnd
    bring_to_front(window)
    wait_for_form(hwnd)
    set_status("typing")

    # The launcher does not focus the username field by itself.
    require_focus(hwnd)
    click(*client_point(hwnd, FIELD_CENTER_X, USERNAME_Y))
    time.sleep(STEP_DELAY)
    press_in(hwnd, VK_CONTROL, VK_A)
    press_in(hwnd, VK_BACK)
    type_in(hwnd, username)
    press_in(hwnd, VK_TAB)
    # The password field may be pre-filled too.
    press_in(hwnd, VK_CONTROL, VK_A)
    press_in(hwnd, VK_BACK)
    type_in(hwnd, password)
    require_focus(hwnd)
    press(VK_RETURN)


# --------------------------------------------------------------------------
# Look: Windows 11 Fluent colors, icons and styles on top of ttkbootstrap
# --------------------------------------------------------------------------
ACCENT, ACCENT_HOVER = "#1f6aa5", "#2a7ab9"
RED, RED_HOVER = "#8b2e2e", "#a83a3a"
PALETTES = {
    "light": {
        "window": "#f3f3f3", "page": "#f9f9f9", "card": "#ffffff", "card_border": "#e5e5e5",
        "control": "#fbfbfb", "hover": "#f0f0f0", "stroke": "#d0d0d0", "nav": "#e6e6e6",
        "chosen": "#e3eff8", "text": "#1b1b1b", "muted": "#5f6368", "disabled": "#9d9d9d",
        "error": "#c42b1c", "accent_off": "#7fa6c4", "red_off": "#b98a8a", "text_off": "#f0f0f0"},
    "dark": {
        "window": "#202020", "page": "#272727", "card": "#2f2f2f", "card_border": "#3b3b3b",
        "control": "#3a3d42", "hover": "#4a4e54", "stroke": "#4f5359", "nav": "#333333",
        "chosen": "#24394a", "text": "#ffffff", "muted": "#a5abb1", "disabled": "#7d8186",
        "error": "#ff6b6b", "accent_off": "#27455c", "red_off": "#4d3030", "text_off": "#9aa0a6"},
}
for _mode, _colors in PALETTES.items():
    ttk.Theme(name="dso", primary=ACCENT, success="#198754", info=ACCENT, warning="#ffc107",
              danger=RED, **{_mode: {"background": _colors["window"],
                                     "foreground": _colors["text"]}}).register()

# Characters of the icon font that ships with Windows 11 (and 10, as MDL2).
GLYPHS = {
    "settings": "\ue713", "launcher": "\ue7fc", "profile": "\ue77b",
    "folder": "\ue838", "add": "\ue710", "delete": "\ue74d", "play": "\ue768",
    "language": "\uf2b7", "theme": "\ue790", "light": "\ue706", "dark": "\ue708",
    "info": "\ue946", "error": "\uea39",
}


def load_icon_font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype("SegoeIcons.ttf", size)
    except OSError:
        return ImageFont.truetype("segmdl2.ttf", size)


def draw_flag(code: str, width: int, height: int) -> Image.Image:
    """Draw a small flag with rounded corners (4x larger, then smoothed)."""
    w, h = width * 4, height * 4
    flag = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(flag)
    if code == "EN":
        blue, red = "#012169", "#c8102e"
        draw.rectangle((0, 0, w, h), fill=blue)
        for color, size in (("white", h // 5), (red, h // 14)):
            draw.line((0, 0, w, h), fill=color, width=size)
            draw.line((0, h, w, 0), fill=color, width=size)
        for color, half in (("white", h // 6), (red, h // 10)):
            draw.rectangle((w // 2 - half, 0, w // 2 + half, h), fill=color)
            draw.rectangle((0, h // 2 - half, w, h // 2 + half), fill=color)
    else:
        left, right = {"IT": ("#008c45", "#cd212a"), "FR": ("#0055a4", "#ef4135")}[code]
        draw.rectangle((0, 0, w // 3, h), fill=left)
        draw.rectangle((w - w // 3, 0, w, h), fill=right)
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 6, fill=255)
    flag.putalpha(mask)
    return flag.resize((width, height), Image.Resampling.LANCZOS)


def app_icon() -> Image.Image:
    """The blue "D" used for the window, the header and the tray."""
    image = Image.new("RGBA", (64, 64))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((2, 2, 61, 61), radius=14, fill=ACCENT)
    draw.text((32, 32), "D", fill="white", anchor="mm",
              font=ImageFont.truetype("segoeuib.ttf", 46))
    return image


class Look:
    """Builds every style and icon for the current theme.

    Shapes are rounded images that ttk repeats to fill a widget. They must stay
    opaque and fairly large: Windows draws small transparent ones very slowly.
    """

    def __init__(self, root: ttk.App):
        self.root = root
        self.style = ttk.Style.get_instance()
        self.assets = ttk.Assets(self.style)
        self.scale = root.winfo_fpixels("1i") / 96
        self.flags = {code: ImageTk.PhotoImage(draw_flag(code, self.px(21), self.px(14)))
                      for code in LANGUAGES}
        self.logo = ImageTk.PhotoImage(
            app_icon().resize((self.px(24),) * 2, Image.Resampling.LANCZOS))
        self.shapes = {}      # cache of the images made by _box
        self.icon_users = []  # (widget, icon name, color, size), to follow the theme
        self.colors = {}

    def px(self, size: float) -> int:
        """Convert a size at 100% to the display scaling in use."""
        return round(size * self.scale)

    def font(self, size: int = 14, strong: bool = False) -> tuple:
        return "Segoe UI Semibold" if strong else "Segoe UI", -self.px(size)

    # ---- icons -----------------------------------------------------------
    def glyph(self, name: str, color: str, size: int) -> str:
        return self.assets.image(
            size, lambda draw, w, h: draw.text((w / 2, h / 2), GLYPHS[name], fill=color,
                                               font=load_icon_font(h), anchor="mm"),
            "glyph", name, color)

    def set_icon(self, widget, name: str, color: str = "text", size: int = 16) -> None:
        """Give a widget an icon; `color` is a palette name or a #hex value."""
        self.icon_users = [user for user in self.icon_users if user[0] is not widget]
        self.icon_users.append((widget, name, color, size))
        self._paint_icon(widget, name, color, size)

    def _paint_icon(self, widget, name: str, color: str, size: int) -> None:
        if name in self.flags:
            widget.configure(image=self.flags[name])
            return
        normal = self.glyph(name, self.colors.get(color, color), size)
        faded = self.glyph(name, self.colors["disabled"] if color in self.colors
                           else self.colors["text_off"], size)
        widget.configure(image=(normal, "disabled", faded))

    # ---- styles ----------------------------------------------------------
    def apply(self, mode: str) -> None:
        self.style.theme_use(f"dso-{mode}")
        self.colors = PALETTES[mode]
        self._build_styles()
        self.icon_users = [user for user in self.icon_users if user[0].winfo_exists()]
        for user in self.icon_users:
            self._paint_icon(*user)
        self.paint_title_bar(self.root)

    def _box(self, surface: str, fill: str, border: str = None, radius: int = 4) -> ImageTk.PhotoImage:
        """Rounded box on a solid surface color."""
        key = (surface, fill, border, radius)
        if key not in self.shapes:
            # Draw a small box 4x larger and smooth it...
            size, edge = self.px(36), self.px(radius + 2)
            big = size * 4
            small = Image.new("RGB", (big, big), surface)
            draw = ImageDraw.Draw(small)
            draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=self.px(radius) * 4,
                                   fill=fill, outline=border or fill, width=self.px(1) * 4)
            small = small.resize((size, size), Image.Resampling.LANCZOS)
            # ...then widen its middle, so that few copies fill a whole widget.
            width, height = self.px(400), size if radius == 4 else self.px(140)
            image = small.crop((edge, 0, edge + 1, size)).resize((width, size))
            image.paste(small.crop((0, 0, edge, size)), (0, 0))
            image.paste(small.crop((size - edge, 0, size, size)), (width - edge, 0))
            if height != size:
                tall = image.crop((0, edge, width, edge + 1)).resize((width, height))
                tall.paste(image.crop((0, 0, width, edge)), (0, 0))
                tall.paste(image.crop((0, size - edge, width, size)), (0, height - edge))
                image = tall
            self.shapes[key] = ImageTk.PhotoImage(image)
        return self.shapes[key]

    def _shape(self, element: str, surface: str, fill: str, border: str = None,
               radius: int = 4, **states) -> None:
        """Create a stretchable rounded box; states map to (fill, border)."""
        edge = self.px(radius + 2)
        ttk.image_element(
            self.style, element, default=self._box(surface, fill, border, radius),
            states={state: self._box(surface, *colors, radius) for state, colors in states.items()},
            border=edge, padding=0, width=2 * edge, height=2 * edge, sticky="nsew")

    def _button(self, name: str, surface: str, fill: str, hover: str, off: str, border: str,
                text: str, text_off: str) -> None:
        c = self.colors
        self._shape(f"{name}.box", surface, fill, border,
                    disabled=(off, border and c["card_border"]), pressed=(fill, border),
                    active=(hover, border), focus=(fill, c["text"]))
        style = f"{name}.TButton"
        ttk.layout(self.style, style, ttk.El(f"{name}.box", sticky="nsew", children=[
            ttk.El("Button.padding", sticky="nsew", children=[
                ttk.El("Button.label", sticky="nsew")])]))
        self.style.configure(style, background=surface, foreground=text, font=self.font(),
                             anchor="center", padding=(self.px(16), self.px(6)), relief="flat")
        self.style.map(style, foreground=[("disabled", text_off)],
                       background=[("active", surface)])

    def _build_styles(self) -> None:
        c, style = self.colors, self.style

        # Plain surfaces and the labels on them
        for name in ("window", "page", "card"):
            for widget in ("TFrame", "TLabel"):
                style.configure(f"{name}.{widget}", background=c[name])
                ttk.register_style(style, f"{name}.{widget}")
            style.configure(f"{name}.TLabel", foreground=c["text"], font=self.font())
        for name, base, color, size, strong in (
                ("Title", "page", "text", 22, True), ("Menu", "card", "text", 16, True),
                ("Muted", "card", "muted", 12, False), ("Error", "card", "error", 12, False)):
            style.configure(f"{name}.TLabel", background=c[base], foreground=c[color],
                            font=self.font(size, strong))
            ttk.register_style(style, f"{name}.TLabel")

        # Cards
        self._shape("Box.box", c["page"], c["card"], c["card_border"], radius=8)
        self._shape("Menu.box", c["page"], c["card"], c["stroke"], radius=8)
        for name in ("Box", "Menu"):
            ttk.layout(style, f"{name}.TFrame", ttk.El(f"{name}.box", sticky="nsew"))
            style.configure(f"{name}.TFrame", background=c["page"])

        # Buttons, for each surface they appear on
        accent = (ACCENT, ACCENT_HOVER, c["accent_off"], None, "#ffffff", c["text_off"])
        danger = (RED, RED_HOVER, c["red_off"], None, "#ffffff", c["text_off"])
        plain = (c["control"], c["hover"], c["card"], c["stroke"], c["text"], c["disabled"])
        gear = (c["page"], c["nav"], c["page"], None, c["text"], c["disabled"])
        for name, surface, colors in (
                ("Gear", "page", gear), ("Plain", "card", plain), ("Danger", "card", danger), ("Launch", "page", accent),
                ("Footer.Plain", "window", plain), ("Footer.Accent", "window", accent),
                ("Footer.Danger", "window", danger)):
            self._button(name, c[surface], *colors)
        style.configure("Launch.TButton", font=self.font(15, strong=True), padding=self.px(10))
        style.configure("Gear.TButton", padding=self.px(8))

        # Setting choices
        self._shape("Choice.box", c["card"], c["control"], c["stroke"], selected=(c["chosen"], ACCENT),
                    active=(c["hover"], c["stroke"]), focus=(c["control"], c["text"]))
        ttk.layout(style, "Choice.TRadiobutton", ttk.El("Choice.box", sticky="nsew", children=[
            ttk.El("Radiobutton.padding", sticky="nsew", children=[
                ttk.El("Radiobutton.label", sticky="nsew")])]))
        style.configure("Choice.TRadiobutton", background=c["card"], foreground=c["text"],
                        font=self.font(), padding=(self.px(12), self.px(6)), anchor="center")
        style.map("Choice.TRadiobutton", background=[("active", c["card"])])

        # Text field and dropdown
        self._shape("Field.box", c["card"], c["control"], c["stroke"],
                    disabled=(c["card"], c["card_border"]), focus=(c["control"], ACCENT))
        ttk.layout(style, "Field.TEntry", ttk.El("Field.box", sticky="nsew", children=[
            ttk.El("Entry.padding", sticky="nsew", children=[
                ttk.El("Entry.textarea", sticky="nsew")])]))
        arrow = self.assets.image(10, lambda draw, w, h: draw.line(
            ((w * .1, h * .3), (w * .5, h * .7), (w * .9, h * .3)), fill=c["muted"],
            width=max(1, w // 9), joint="curve"), "arrow", c["muted"])
        ttk.image_element(style, "Field.arrow", default=arrow)
        ttk.layout(style, "Field.TCombobox", ttk.El("Field.box", sticky="nsew", children=[
            ttk.El("Combobox.padding", sticky="nsew", children=[
                ttk.El("Field.arrow", side="right", sticky=""),
                ttk.El("Combobox.textarea", sticky="nsew")])]))
        for name in ("Field.TEntry", "Field.TCombobox"):
            style.configure(name, background=c["card"], fieldbackground=c["control"],
                            foreground=c["text"], insertcolor=c["text"],
                            padding=(self.px(12), self.px(6)))
            style.map(name, foreground=[("disabled", c["disabled"])],
                      fieldbackground=[("disabled", c["card"])],
                      background=[("active", c["card"])],
                      selectbackground=[("readonly", c["control"]), ("!readonly", ACCENT)],
                      selectforeground=[("readonly", c["text"]), ("!readonly", "#ffffff")])

    def paint_title_bar(self, window) -> None:
        """Match the title bar to the theme (its exact color needs Windows 11)."""
        color = self.colors["page" if window is self.root else "window"]
        dark = wintypes.DWORD(self.colors is PALETTES["dark"])
        caption = wintypes.DWORD(int(color[5:7] + color[3:5] + color[1:3], 16))  # BGR
        window.update_idletasks()
        hwnd = wintypes.HWND(user32.GetParent(window.winfo_id()))
        for attribute, value in ((20, dark), (35, caption)):  # DARK_MODE, CAPTION_COLOR
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), 4)


# --------------------------------------------------------------------------
# GUI building blocks
# --------------------------------------------------------------------------
class Card(ttk.Frame):
    """Section with an icon, a title and a description."""

    def __init__(self, parent, look: Look, icon: str, boxed: bool = True):
        super().__init__(parent, style="Box.TFrame" if boxed else "card.TFrame",
                         padding=look.px(14) if boxed else 0)
        header = ttk.Frame(self, style="card.TFrame")
        header.pack(fill="x", pady=(0, look.px(10)))
        icon_label = ttk.Label(header, style="card.TLabel")
        look.set_icon(icon_label, icon, size=20)
        icon_label.pack(side="left", padx=(look.px(2), look.px(12)))
        self.title = ttk.Label(header, style="card.TLabel")
        self.title.pack(anchor="w")
        self.note = ttk.Label(header, style="Muted.TLabel")
        self.note.pack(anchor="w")
        self.body = ttk.Frame(self, style="card.TFrame")
        self.body.pack(fill="x")


class Dialog(ttk.Toplevel):
    """Base class: fixed-size modal window centered on the main one."""

    WIDTH = 360

    def __init__(self, app: "App", title: str):
        super().__init__(title=title, resizable=(False, False), transient=app)
        self.withdraw()  # stay hidden until it is complete
        self.app = app
        self.look = app.look
        self.body = ttk.Frame(self, style="card.TFrame", padding=self.look.px(20))
        self.body.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _event: self.destroy())

    def finish(self, confirm_text: str, command, kind: str) -> None:
        """Add the buttons, then show the dialog."""
        px = self.look.px
        footer = ttk.Frame(self, style="window.TFrame", padding=(px(20), px(16)))
        footer.pack(fill="x")
        footer.columnconfigure((0, 1), weight=1, uniform="buttons")
        ttk.Button(footer, text=self.app.tr("cancel"), command=self.destroy,
                   style="Footer.Plain.TButton").grid(row=0, column=0, sticky="ew",
                                                      padx=(0, px(4)))
        ttk.Button(footer, text=confirm_text, command=command,
                   style=f"Footer.{kind}.TButton").grid(row=0, column=1, sticky="ew",
                                                        padx=(px(4), 0))
        self.update_idletasks()
        width, height = px(self.WIDTH), self.winfo_reqheight()
        x = self.app.winfo_rootx() + (self.app.winfo_width() - width) // 2
        y = self.app.winfo_rooty() + (self.app.winfo_height() - height) // 2
        self.geometry(f"{width}x{height}+{max(x, 0)}+{max(y, 0)}")
        self.look.paint_title_bar(self)
        self.deiconify()
        self.wait_visibility()  # a window must be visible to be grabbed
        self.grab_set()
        self.lift()
        self.initial_focus().focus_set()

    def initial_focus(self):
        return self


class AddProfileDialog(Dialog):
    def __init__(self, app: "App"):
        super().__init__(app, app.tr("add_title"))
        px = self.look.px
        self.entries = {}
        for key in ("label", "username", "password"):
            ttk.Label(self.body, text=app.tr(key), style="card.TLabel").pack(anchor="w")
            entry = ttk.Entry(self.body, style="Field.TEntry", font=self.look.font(),
                              show="•" if key == "password" else "")
            entry.pack(fill="x", pady=(px(4), px(12)))
            self.entries[key] = entry
        # Two lines are reserved, so a long message does not resize the dialog.
        self.error = ttk.Label(self.body, style="Error.TLabel", wraplength=px(self.WIDTH - 40),
                               text="\n")
        self.error.pack(fill="x")
        self.bind("<Return>", lambda _event: self.submit())
        self.finish(app.tr("save"), self.submit, "Accent")

    def initial_focus(self):
        return self.entries["label"]

    def submit(self) -> None:
        error = self.app.add_profile(self.entries["label"].get().strip(),
                                     self.entries["username"].get().strip(),
                                     self.entries["password"].get())
        if error:
            self.error.configure(text=error)
        else:
            self.destroy()


class ConfirmDeleteDialog(Dialog):
    def __init__(self, app: "App", name: str):
        super().__init__(app, app.tr("delete_title"))
        self.name = name
        ttk.Label(self.body, text=app.tr("delete_confirm", name=name), style="card.TLabel",
                  wraplength=self.look.px(self.WIDTH - 40)).pack(fill="x")
        self.finish(app.tr("delete"), self.confirm, "Danger")

    def confirm(self) -> None:
        self.destroy()
        self.app.delete_profile(self.name)


# --------------------------------------------------------------------------
# Main page and settings menu
# --------------------------------------------------------------------------
class MainPage(ttk.Frame):
    def __init__(self, parent, app: "App"):
        look, px = app.look, app.look.px
        super().__init__(parent, style="page.TFrame", padding=(px(24), px(12), px(24), px(20)))

        header = ttk.Frame(self, style="page.TFrame")
        header.pack(fill="x", pady=(0, px(12)))
        ttk.Label(header, text="  Drakensang Online", image=look.logo, compound="left",
                  style="Title.TLabel").pack(side="left")
        self.gear_button = ttk.Button(header, style="Gear.TButton",
                                      command=lambda: app.menu.toggle())
        look.set_icon(self.gear_button, "settings", size=18)
        self.gear_button.pack(side="right")

        # Launcher path
        self.launcher_card = Card(self, look, "launcher")
        self.launcher_card.pack(fill="x", pady=(0, px(8)))
        self.browse_button = ttk.Button(self.launcher_card.body, style="Plain.TButton",
                                        compound="left", command=app.browse)
        look.set_icon(self.browse_button, "folder")
        self.browse_button.pack(side="right", padx=(px(8), 0))
        self.path_entry = ttk.Entry(self.launcher_card.body, style="Field.TEntry",
                                    font=look.font())
        self.path_entry.pack(side="left", fill="x", expand=True)
        for event in ("<FocusOut>", "<Return>"):
            self.path_entry.bind(event, lambda _event: app.save_path(), add="+")

        # Profiles
        self.profile_card = Card(self, look, "profile")
        self.profile_card.pack(fill="x", pady=(0, px(12)))
        self.delete_button = ttk.Button(self.profile_card.body, style="Danger.TButton",
                                        compound="left", command=app.ask_delete)
        look.set_icon(self.delete_button, "delete", "#ffffff")
        self.delete_button.pack(side="right", padx=(px(8), 0))
        self.add_button = ttk.Button(self.profile_card.body, style="Plain.TButton",
                                     compound="left", command=lambda: AddProfileDialog(app))
        look.set_icon(self.add_button, "add")
        self.add_button.pack(side="right", padx=(px(8), 0))
        self.profile_box = ttk.Combobox(self.profile_card.body, style="Field.TCombobox",
                                        state="readonly", font=look.font(), width=8)
        self.profile_box.pack(side="left", fill="x", expand=True)

        self.launch_button = ttk.Button(self, style="Launch.TButton", compound="left",
                                        command=app.launch)
        look.set_icon(self.launch_button, "play", "#ffffff")
        self.launch_button.pack(fill="x", pady=(0, px(12)))

        # Status bar
        status = ttk.Frame(self, style="Box.TFrame", padding=(px(14), px(8)))
        status.pack(fill="both", expand=True)
        self.status_icon = ttk.Label(status, style="card.TLabel")
        self.status_icon.pack(side="left", padx=(px(2), px(12)))
        self.status_label = ttk.Label(status, style="Muted.TLabel", wraplength=px(460))
        self.status_label.pack(side="left", fill="x", expand=True)

    def refresh_texts(self, tr) -> None:
        self.launcher_card.title.configure(text=tr("launcher"))
        self.launcher_card.note.configure(text=tr("launcher_hint"))
        self.profile_card.title.configure(text=tr("profile"))
        self.profile_card.note.configure(text=tr("profile_note"))
        # ttk has no gap between icon and text, hence the leading spaces.
        for button, key in ((self.browse_button, "browse"), (self.add_button, "add"),
                            (self.delete_button, "delete"), (self.launch_button, "launch")):
            button.configure(text="  " + tr(key))


class SettingsMenu(ttk.Frame):
    """Drop-down under the gear button, with one section per entry of SETTINGS."""

    def __init__(self, app: "App", button: ttk.Button):
        px = app.look.px
        super().__init__(app, style="Menu.TFrame", padding=(px(18), px(14), px(18), px(4)))
        self.button = button
        self.title = ttk.Label(self, style="Menu.TLabel")
        self.title.pack(anchor="w", pady=(0, px(12)))
        self.rows = []
        for setting in SETTINGS:
            card = Card(self, app.look, setting.icon, boxed=False)
            card.pack(fill="x", pady=(0, px(16)))
            variable = ttk.StringVar(self, app.config_data[setting.key])
            buttons = {}
            for value in setting.options:
                button = ttk.Radiobutton(
                    card.body, style="Choice.TRadiobutton", compound="left",
                    variable=variable, value=value,
                    command=lambda s=setting, v=variable: app.change_setting(s, v.get()))
                if value in setting.option_icons:
                    app.look.set_icon(button, setting.option_icons[value])
                button.pack(side="left", padx=(0, px(8)))
                buttons[value] = button
            self.rows.append((setting, card, variable, buttons))
        app.bind("<Escape>", lambda _event: self.place_forget(), add="+")
        app.bind("<Button-1>", self._close_if_outside, add="+")

    def toggle(self) -> None:
        self.winfo_toplevel().focus_set()  # no focus outline left on the gear after a click
        if self.winfo_ismapped():
            self.place_forget()
        else:
            # Right below the gear, aligned with its right edge
            self.place(in_=self.button, relx=1, rely=1, y=4, anchor="ne")
            self.lift()

    def _close_if_outside(self, event) -> None:
        if event.widget is not self.button and not str(event.widget).startswith(str(self)):
            self.place_forget()

    def refresh_texts(self, tr) -> None:
        self.title.configure(text=tr("settings"))
        for setting, card, _variable, buttons in self.rows:
            card.title.configure(text=tr(setting.title))
            card.note.configure(text=tr(setting.note))
            for value, label in setting.options.items():
                buttons[value].configure(text="  " + (tr(label) if label in TEXTS["EN"] else label))


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------
class App(ttk.App):
    def __init__(self, show_event=None):
        self.config_data = load_config()
        super().__init__(title=APP_TITLE, theme=f"dso-{self.config_data['theme']}",
                         resizable=(False, False), iconphoto=None)
        self.withdraw()  # stay hidden until everything is styled
        self.show_event = show_event    # set when the user starts the app again
        self.tray = None                # tray icon, only while the window is hidden
        self.events = queue.Queue()     # functions other threads want the GUI to run
        self.status = ("ready", {}, False)  # kept as a key so it can be re-translated
        self.busy = False

        self.look = Look(self)
        self.window_icons = [ImageTk.PhotoImage(
            app_icon().resize((size, size), Image.Resampling.LANCZOS)) for size in (32, 16)]
        self.iconphoto(True, *self.window_icons)
        self.option_add("*TCombobox*Listbox.font", self.look.font())
        self.look.apply(self.config_data["theme"])
        self._build_ui()
        self._refresh_texts()
        self._refresh_profiles()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.geometry(f"{self.look.px(590)}x{self.look.px(450)}")
        self.deiconify()
        self.after(100, self._poll_events)

    # ---- layout and translations -----------------------------------------
    def tr(self, key: str, **params) -> str:
        return TEXTS[self.config_data["language"]][key].format(**params)

    def _build_ui(self) -> None:
        self.page = MainPage(self, self)
        self.page.pack(fill="both", expand=True)
        self.menu = SettingsMenu(self, self.page.gear_button)

    def _refresh_texts(self) -> None:
        self.page.refresh_texts(self.tr)
        self.menu.refresh_texts(self.tr)
        if not self.config_data["profiles"]:
            self.page.profile_box.set(self.tr("no_profiles"))
        self._render_status()

    def change_setting(self, setting: Setting, value: str) -> None:
        self.config_data[setting.key] = value
        getattr(self, setting.on_change)()
        self._save()

    def _change_theme(self) -> None:
        self.look.apply(self.config_data["theme"])

    def set_status(self, key: str, error: bool = False, **params) -> None:
        self.status = (key, params, error)
        self._render_status()

    def _render_status(self) -> None:
        key, params, error = self.status
        self.page.status_label.configure(text=self.tr(key, **params),
                                         style="Error.TLabel" if error else "Muted.TLabel")
        self.look.set_icon(self.page.status_icon, "error" if error else "info",
                           "error" if error else "muted")

    def _save(self) -> bool:
        try:
            save_config(self.config_data)
            return True
        except OSError as error:
            self.set_status("err_config", error=True, detail=error)
            return False

    # ---- launcher path ---------------------------------------------------
    def save_path(self) -> None:
        path = self.page.path_entry.get().strip().strip('"')  # "Copy as path" adds quotes
        if path != self.config_data["launcher_path"]:
            self.config_data["launcher_path"] = path
            if self._save():
                self.set_status("path_saved")

    def browse(self) -> None:
        current = os.path.dirname(self.config_data["launcher_path"])
        path = filedialog.askopenfilename(
            parent=self, title=self.tr("select_exe"),
            initialdir=current if os.path.isdir(current) else None,
            filetypes=[(self.tr("executables"), "*.exe"), (self.tr("all_files"), "*.*")])
        if path:
            self.page.path_entry.delete(0, "end")
            self.page.path_entry.insert(0, os.path.normpath(path))
            self.save_path()

    # ---- profiles --------------------------------------------------------
    def _selected_profile(self):
        name = self.page.profile_box.get()
        return next((p for p in self.config_data["profiles"] if p["label"] == name), None)

    def _refresh_profiles(self, select: str = "") -> None:
        labels = [p["label"] for p in self.config_data["profiles"]]
        self.page.profile_box.configure(values=labels)
        self.page.profile_box.set(select or (labels[0] if labels else self.tr("no_profiles")))

    def add_profile(self, label: str, username: str, password: str) -> str:
        """Save a profile. Returns an error message, or "" on success."""
        if not (label and username and password):
            return self.tr("err_fields")
        profiles = self.config_data["profiles"]
        # Credential Manager names are case-insensitive, so compare that way.
        if any(p["label"].casefold() == label.casefold() for p in profiles):
            return self.tr("err_duplicate")
        try:
            vault().set_password(credential_name(label), username, password)
        except Exception as error:  # the backend raises pywin32-specific errors
            return self.tr("err_keyring", detail=error)
        profiles.append({"label": label, "username": username})
        self._refresh_profiles(select=label)
        if self._save():
            self.set_status("profile_saved", name=label)
        return ""

    def ask_delete(self) -> None:
        profile = self._selected_profile()
        if profile:
            ConfirmDeleteDialog(self, profile["label"])
        else:
            self.set_status("err_no_profile", error=True)

    def delete_profile(self, label: str) -> None:
        profile = next(p for p in self.config_data["profiles"] if p["label"] == label)
        try:
            # The password may have been removed by hand from Credential Manager.
            if vault().get_password(credential_name(label), profile["username"]) is not None:
                vault().delete_password(credential_name(label), profile["username"])
        except Exception as error:
            self.set_status("err_keyring", error=True, detail=error)
            return
        self.config_data["profiles"].remove(profile)
        self._refresh_profiles()
        if self._save():
            self.set_status("profile_deleted", name=label)

    # ---- launch ----------------------------------------------------------
    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        page = self.page
        for widget in (page.browse_button, page.path_entry, page.add_button,
                       page.delete_button, page.launch_button):
            widget.configure(state=state)
        page.profile_box.configure(state="disabled" if busy else "readonly")

    def launch(self) -> None:
        if self.busy:
            return
        self.save_path()
        exe = self.config_data["launcher_path"]
        if not (os.path.isfile(exe) and exe.lower().endswith(".exe")):
            self.set_status("err_path", error=True)
            return
        profile = self._selected_profile()
        if not profile:
            self.set_status("err_no_profile", error=True)
            return
        try:
            password = vault().get_password(credential_name(profile["label"]), profile["username"])
        except Exception as error:
            self.set_status("err_keyring", error=True, detail=error)
            return
        if not password:
            self.set_status("err_no_password", error=True)
            return
        self._set_busy(True)
        threading.Thread(target=self._worker, daemon=True,
                         args=(os.path.abspath(exe), profile, password)).start()

    def _worker(self, exe: str, profile: dict, password: str) -> None:
        """Worker thread: talks to the GUI only through the queue."""
        def report(key, **params):
            self.events.put(lambda: self.set_status(key, **params))

        def fail(key, **params):
            self.events.put(lambda: self._login_failed(key, **params))

        try:
            run_login(exe, profile["username"], password, report)
        except LoginError as error:
            fail(str(error))
        except Exception as error:
            fail("err_generic", detail=error)
        else:
            self.events.put(lambda: self._login_submitted(profile["label"]))

    def _login_failed(self, key: str, **params) -> None:
        self._set_busy(False)
        self.set_status(key, error=True, **params)

    def _login_submitted(self, name: str) -> None:
        self._set_busy(False)
        self.set_status("submitted", name=name)
        self._hide_to_tray(self.tr("tray_note", name=name))

    # ---- system tray -----------------------------------------------------
    def _hide_to_tray(self, note: str) -> None:
        import pystray  # only needed here, so the app starts faster

        # pystray runs its callbacks in its own thread, so they go through the queue.
        self.tray = pystray.Icon("DSOAccountManager", app_icon(), APP_TITLE, pystray.Menu(
            pystray.MenuItem(self.tr("tray_show"), lambda: self.events.put(self._show_window),
                             default=True),  # also runs when the icon is clicked
            pystray.MenuItem(self.tr("tray_exit"), lambda: self.events.put(self._on_close))))

        def show_icon(icon):
            icon.visible = True
            icon.notify(note, APP_TITLE)

        self.tray.run_detached(show_icon)
        self.menu.place_forget()
        self.withdraw()

    def _remove_tray(self) -> None:
        if self.tray:
            self.tray.stop()
            self.tray = None

    def _show_window(self) -> None:
        self._remove_tray()
        self.deiconify()
        self.lift()
        self.focus_force()

    def _poll_events(self) -> None:
        # Checking less often while idle keeps the CPU usage near zero.
        self.after(100 if self.busy else 250, self._poll_events)  # first, so an error below cannot stop it
        if self.show_event and kernel32.WaitForSingleObject(self.show_event, 0) == 0:
            self._show_window()
        if not self.events.empty():
            self.events.get_nowait()()

    def _on_close(self) -> None:
        self.save_path()
        self._remove_tray()
        self.destroy()


# --------------------------------------------------------------------------
# Single instance: starting the app while it is in the tray reopens it.
# Two copies would overwrite each other's dso_config.json.
# --------------------------------------------------------------------------
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateEventW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)


def main() -> None:
    show_event = kernel32.CreateEventW(None, False, False, INSTANCE_NAME)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        user32.AllowSetForegroundWindow(wintypes.DWORD(-1))
        kernel32.SetEvent(show_event)
        return
    App(show_event).mainloop()


if __name__ == "__main__":
    main()
