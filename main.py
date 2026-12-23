"""DSO Account Manager - multi-account auto-login wrapper for Drakensang Online.

Install:  pip install customtkinter keyring pygetwindow
Run:      python main.py

Profile labels, usernames, launcher path and language live in dso_config.json.
Passwords are stored only in the Windows Credential Manager (via keyring).
"""

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
import keyring
import pygetwindow as gw
from keyring.backends.Windows import WinVaultKeyring
from keyring.errors import PasswordDeleteError

# Pin the Windows backend so keyring can never fall back to a less secure one.
keyring.set_keyring(WinVaultKeyring())

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
# Must not contain "Drakensang", or the app could detect its own window.
APP_TITLE = "DSO Account Manager"
WINDOW_KEYWORD = "Drakensang"
WINDOW_TIMEOUT = 30.0   # seconds to wait for the launcher window
PAGE_LOAD_DELAY = 3.5   # seconds for the login form to load; raise on slow PCs
KEY_DELAY = 0.015       # pause between typed characters
STEP_DELAY = 0.15       # pause between steps (clear, TAB, ENTER...)

# Next to the script, or next to the .exe when bundled with PyInstaller.
BASE_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
CONFIG_PATH = BASE_DIR / "dso_config.json"

# --------------------------------------------------------------------------
# Translations
# --------------------------------------------------------------------------
LANGUAGES = ("EN", "IT", "FR")

TEXTS = {
    "EN": {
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
        "err_admin": "The launcher needs administrator rights. Run this app as administrator.",
        "err_generic": "Error: {detail}",
    },
    "IT": {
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
        "err_admin": "Il launcher richiede i diritti di amministratore. Esegui questa app come amministratore.",
        "err_generic": "Errore: {detail}",
    },
    "FR": {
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
        "err_admin": "Le launcher requiert les droits d'administrateur. Lancez cette application en tant qu'administrateur.",
        "err_generic": "Erreur : {detail}",
    },
}


# --------------------------------------------------------------------------
# Config and password storage
# --------------------------------------------------------------------------
def load_config() -> dict:
    """Read dso_config.json, ignoring anything missing or malformed."""
    config = {"language": "EN", "launcher_path": "", "profiles": []}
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

    if data.get("language") in LANGUAGES:
        config["language"] = data["language"]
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


def credential_name(label: str) -> str:
    """One separate Credential Manager entry per profile."""
    return f"DSOAccountManager:{label}"


# --------------------------------------------------------------------------
# Keyboard input (Win32 SendInput)
#
# Characters are sent as Unicode, so "@", accents and symbols work on every
# keyboard layout (pyautogui mistypes "@" on Italian/French ones), and the
# password never passes through the clipboard.
# --------------------------------------------------------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)

VK_BACK, VK_TAB, VK_RETURN, VK_CONTROL, VK_MENU, VK_A = 0x08, 0x09, 0x0D, 0x11, 0x12, 0x41
INPUT_KEYBOARD, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 1, 0x0002, 0x0004


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):  # unused, but gives the union its correct size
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
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.IsWindow.argtypes = (wintypes.HWND,)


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


def run_login(exe: str, username: str, password: str, set_status) -> None:
    set_status("starting")
    known_windows = {window._hWnd for window in gw.getAllWindows()}
    try:
        subprocess.Popen([exe], cwd=os.path.dirname(exe))
    except OSError as error:
        if getattr(error, "winerror", None) == 740:  # ERROR_ELEVATION_REQUIRED
            raise LoginError("err_admin") from error
        raise

    window = wait_for_launcher(known_windows, set_status)
    hwnd = window._hWnd
    set_status("typing")
    bring_to_front(window)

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
# GUI
# --------------------------------------------------------------------------
GRAY = {"fg_color": "#3a3d42", "hover_color": "#4a4e54"}
RED = {"fg_color": "#8b2e2e", "hover_color": "#a83a3a"}
MUTED, ERROR_COLOR = "#9aa0a6", "#ff6b6b"


class Dialog(ctk.CTkToplevel):
    """Base class: fixed-size modal window centered on the main one."""

    def __init__(self, app: "App", title: str, width: int, height: int):
        super().__init__(app)
        self.app = app
        self.title(title)
        # CustomTkinter scales the size but not the offset, hence the factor.
        scale = self._get_window_scaling()
        x = app.winfo_rootx() + int((app.winfo_width() - width * scale) / 2)
        y = app.winfo_rooty() + int((app.winfo_height() - height * scale) / 2)
        self.geometry(f"{width}x{height}+{max(x, 0)}+{max(y, 0)}")
        self.resizable(False, False)
        self.transient(app)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.after(100, self._make_modal)  # a window must be visible to be grabbed

    def _make_modal(self) -> None:
        self.grab_set()
        self.lift()
        self.initial_focus().focus_set()

    def initial_focus(self):
        return self

    def add_buttons(self, confirm_text: str, command, **style) -> None:
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=20, pady=(6, 16))
        row.grid_columnconfigure((0, 1), weight=1, uniform="buttons")
        ctk.CTkButton(row, text=self.app.tr("cancel"), command=self.destroy, **GRAY).grid(
            row=0, column=0, sticky="ew", padx=(0, 5))
        ctk.CTkButton(row, text=confirm_text, command=command, **style).grid(
            row=0, column=1, sticky="ew", padx=(5, 0))


class AddProfileDialog(Dialog):
    def __init__(self, app: "App"):
        super().__init__(app, app.tr("add_title"), 340, 310)
        self.entries = {}
        for key in ("label", "username", "password"):
            ctk.CTkLabel(self, text=app.tr(key), anchor="w").pack(fill="x", padx=20, pady=(8, 0))
            entry = ctk.CTkEntry(self, show="•" if key == "password" else "")
            entry.pack(fill="x", padx=20)
            self.entries[key] = entry
        self.error = ctk.CTkLabel(self, text="", text_color=ERROR_COLOR, wraplength=300)
        self.error.pack(fill="x", padx=20, pady=(4, 0))
        self.add_buttons(app.tr("save"), self.submit)
        self.bind("<Return>", lambda _event: self.submit())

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
        super().__init__(app, app.tr("delete_title"), 340, 150)
        self.name = name
        ctk.CTkLabel(self, text=app.tr("delete_confirm", name=name), wraplength=300).pack(
            expand=True, fill="both", padx=20, pady=(12, 0))
        self.add_buttons(app.tr("delete"), self.confirm, **RED)

    def confirm(self) -> None:
        self.destroy()
        self.app.delete_profile(self.name)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.config_data = load_config()
        self.events = queue.Queue()     # messages from the worker thread
        self.status = ("ready", {}, False)  # kept as a key so it can be re-translated
        self.busy = False

        self.title(APP_TITLE)
        self.geometry("440x380")
        self.resizable(False, False)
        self._build_ui()
        self._refresh_texts()
        self._refresh_profiles()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._poll_events)

    # ---- layout and translations -----------------------------------------
    def tr(self, key: str, **params) -> str:
        return TEXTS[self.config_data["language"]][key].format(**params)

    def _build_ui(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 10))
        ctk.CTkLabel(header, text="Drakensang Online",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        self.language_switch = ctk.CTkSegmentedButton(
            header, values=list(LANGUAGES), command=self._change_language)
        self.language_switch.set(self.config_data["language"])
        self.language_switch.pack(side="right")

        # Launcher path
        self.launcher_label = ctk.CTkLabel(self, anchor="w", text_color=MUTED)
        self.launcher_label.pack(fill="x", padx=20)
        path_row = ctk.CTkFrame(self, fg_color="transparent")
        path_row.pack(fill="x", padx=20, pady=(0, 8))
        self.browse_button = ctk.CTkButton(path_row, width=90, command=self._browse, **GRAY)
        self.browse_button.pack(side="right", padx=(8, 0))
        self.path_entry = ctk.CTkEntry(path_row)
        # Inserting an empty string would hide the placeholder text.
        if self.config_data["launcher_path"]:
            self.path_entry.insert(0, self.config_data["launcher_path"])
        self.path_entry.pack(side="left", fill="x", expand=True)
        for event in ("<FocusOut>", "<Return>"):
            self.path_entry.bind(event, lambda _event: self._save_path())

        # Profiles
        self.profile_label = ctk.CTkLabel(self, anchor="w", text_color=MUTED)
        self.profile_label.pack(fill="x", padx=20)
        self.profile_box = ctk.CTkComboBox(self, state="readonly")
        self.profile_box.pack(fill="x", padx=20)
        profile_row = ctk.CTkFrame(self, fg_color="transparent")
        profile_row.pack(fill="x", padx=20, pady=(8, 16))
        profile_row.grid_columnconfigure((0, 1), weight=1, uniform="buttons")
        self.add_button = ctk.CTkButton(
            profile_row, command=lambda: AddProfileDialog(self), **GRAY)
        self.add_button.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.delete_button = ctk.CTkButton(profile_row, command=self._ask_delete, **RED)
        self.delete_button.grid(row=0, column=1, sticky="ew", padx=(5, 0))

        self.launch_button = ctk.CTkButton(
            self, height=44, font=ctk.CTkFont(size=15, weight="bold"), command=self._launch)
        self.launch_button.pack(fill="x", padx=20)

        self.status_label = ctk.CTkLabel(self, wraplength=400, font=ctk.CTkFont(size=12))
        self.status_label.pack(side="bottom", fill="x", padx=20, pady=(4, 10))

    def _refresh_texts(self) -> None:
        self.launcher_label.configure(text=self.tr("launcher"))
        self.path_entry.configure(placeholder_text=self.tr("launcher_hint"))
        self.browse_button.configure(text=self.tr("browse"))
        self.profile_label.configure(text=self.tr("profile"))
        self.add_button.configure(text=self.tr("add"))
        self.delete_button.configure(text=self.tr("delete"))
        self.launch_button.configure(text=self.tr("launch"))
        if not self.config_data["profiles"]:
            self.profile_box.set(self.tr("no_profiles"))
        self._render_status()

    def _change_language(self, language: str) -> None:
        self.config_data["language"] = language
        self._refresh_texts()
        self._save()

    def set_status(self, key: str, error: bool = False, **params) -> None:
        self.status = (key, params, error)
        self._render_status()

    def _render_status(self) -> None:
        key, params, error = self.status
        self.status_label.configure(text=self.tr(key, **params),
                                    text_color=ERROR_COLOR if error else MUTED)

    def _save(self) -> bool:
        try:
            save_config(self.config_data)
            return True
        except OSError as error:
            self.set_status("err_config", error=True, detail=error)
            return False

    # ---- launcher path ---------------------------------------------------
    def _save_path(self) -> None:
        path = self.path_entry.get().strip().strip('"')  # "Copy as path" adds quotes
        if path != self.config_data["launcher_path"]:
            self.config_data["launcher_path"] = path
            if self._save():
                self.set_status("path_saved")

    def _browse(self) -> None:
        current = os.path.dirname(self.config_data["launcher_path"])
        path = filedialog.askopenfilename(
            parent=self, title=self.tr("select_exe"),
            initialdir=current if os.path.isdir(current) else None,
            filetypes=[(self.tr("executables"), "*.exe"), (self.tr("all_files"), "*.*")])
        if path:
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, os.path.normpath(path))
            self._save_path()

    # ---- profiles --------------------------------------------------------
    def _selected_profile(self):
        name = self.profile_box.get()
        return next((p for p in self.config_data["profiles"] if p["label"] == name), None)

    def _refresh_profiles(self, select: str = "") -> None:
        labels = [p["label"] for p in self.config_data["profiles"]]
        self.profile_box.configure(values=labels)
        self.profile_box.set(select or (labels[0] if labels else self.tr("no_profiles")))

    def add_profile(self, label: str, username: str, password: str) -> str:
        """Save a profile. Returns an error message, or "" on success."""
        if not (label and username and password):
            return self.tr("err_fields")
        profiles = self.config_data["profiles"]
        # Credential Manager names are case-insensitive, so compare that way.
        if any(p["label"].casefold() == label.casefold() for p in profiles):
            return self.tr("err_duplicate")
        try:
            keyring.set_password(credential_name(label), username, password)
        except Exception as error:  # the backend raises pywin32-specific errors
            return self.tr("err_keyring", detail=error)
        profiles.append({"label": label, "username": username})
        self._refresh_profiles(select=label)
        if self._save():
            self.set_status("profile_saved", name=label)
        return ""

    def _ask_delete(self) -> None:
        profile = self._selected_profile()
        if profile:
            ConfirmDeleteDialog(self, profile["label"])
        else:
            self.set_status("err_no_profile", error=True)

    def delete_profile(self, label: str) -> None:
        profile = next(p for p in self.config_data["profiles"] if p["label"] == label)
        try:
            keyring.delete_password(credential_name(label), profile["username"])
        except PasswordDeleteError:
            pass  # already removed by hand from Credential Manager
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
        for widget in (self.browse_button, self.path_entry, self.add_button,
                       self.delete_button, self.launch_button):
            widget.configure(state=state)
        self.profile_box.configure(state="disabled" if busy else "readonly")

    def _launch(self) -> None:
        if self.busy:
            return
        self._save_path()
        exe = self.config_data["launcher_path"]
        if not (os.path.isfile(exe) and exe.lower().endswith(".exe")):
            self.set_status("err_path", error=True)
            return
        profile = self._selected_profile()
        if not profile:
            self.set_status("err_no_profile", error=True)
            return
        try:
            password = keyring.get_password(credential_name(profile["label"]), profile["username"])
        except Exception as error:
            self.set_status("err_keyring", error=True, detail=error)
            return
        if not password:
            self.set_status("err_no_password", error=True)
            return
        self._set_busy(True)
        threading.Thread(target=self._worker, daemon=True,
                         args=(os.path.abspath(exe), profile["username"], password)).start()

    def _worker(self, exe: str, username: str, password: str) -> None:
        """Worker thread: talks to the GUI only through the queue."""
        def report(key, **params):
            self.events.put((key, False, params))

        try:
            run_login(exe, username, password, report)
        except LoginError as error:
            self.events.put((str(error), True, {}))
        except Exception as error:
            self.events.put(("err_generic", True, {"detail": error}))
        else:
            os._exit(0)  # credentials submitted: close the wrapper at once

    def _poll_events(self) -> None:
        while not self.events.empty():
            key, failed, params = self.events.get_nowait()
            self.set_status(key, error=failed, **params)
            if failed:
                self._set_busy(False)
        self.after(100, self._poll_events)

    def _on_close(self) -> None:
        self._save_path()
        self.destroy()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    App().mainloop()
