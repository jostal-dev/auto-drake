# dsoaccountmanager

If you play Drakensang Online with more than one account, you know the routine: log out, type the other email, type the other password, repeat. This little Windows app does it for you. Pick an account, press a button, and it opens the official launcher and logs in.

It speaks English, Italian and French, and has a light and a dark theme.

> This is an unofficial tool and has nothing to do with the makers of the game.

## What you need

- Windows
- Python 3 (tested with 3.12)
- The official Drakensang Online launcher, already installed

If someone gave you the ready-made `.exe`, you don't need Python. Skip to [First run](#first-run).

## Install

Download or clone this repository, open a terminal in its folder and run:

```
python -m venv .venv
.venv\Scripts\python -m pip install ttkbootstrap keyring pygetwindow pystray pillow
```

Then start the app with:

```
.venv\Scripts\python main.py
```

## First run

1. Click the gear in the top-right corner to choose your language and theme.
2. Click **Browse** and find `thinclient.exe`. It's usually in `C:\Program Files (x86)\Drakensang Online`.
3. Click **Add profile** and fill in a name for the account, your username or email, and your password. Do this for each account.

You only have to do this once.

## Logging in

Choose a profile, click **LAUNCH & LOGIN**, then keep your hands off the mouse and keyboard for a few seconds while the app types for you.

When it's done, the app hides next to the clock as a blue **D** icon. Can't see it? Click the **^** arrow on the taskbar.

- To log in with another account, click the icon and the window comes back.
- To close the app, right-click the icon and choose **Exit**.

The app can't tell whether the game accepted your password, so if you're not logged in, check the launcher window for an error.

To change a username or password, delete the profile and add it again.

## Turning it into an .exe

With an `.exe` you can start the app with a double click, even on a PC without Python.

Install PyInstaller (only the first time):

```
.venv\Scripts\python -m pip install pyinstaller
```

Then build the app:

```
.venv\Scripts\python -m PyInstaller --onedir --windowed --name DSOAccountManager --icon icon.ico main.py
```

It takes about a minute. You'll find the result in `dist\DSOAccountManager`.

**Move that folder somewhere else before using it**, for example to `C:\Users\<you>\Apps`. Your settings are saved inside it, and the next build wipes whatever is in `dist`. Keep the whole folder together, because the `.exe` doesn't work without the `_internal` folder. For quick access, right-click the `.exe` and create a shortcut on the desktop.

A few things to know:

- **Your profiles don't move by themselves.** If you've already set them up with `main.py`, copy `dso_config.json` next to the `.exe`. On the same PC and Windows user, your passwords will still be there.
- **Want a single file instead of a folder?** Replace `--onedir` with `--onefile`. You get just `dist\DSOAccountManager.exe`, but it takes 3 or 4 seconds to open instead of about one.
- **Windows or your antivirus may complain**, because the file isn't digitally signed. If you built it yourself, choose **More info** and then **Run anyway**.
- **Sharing it?** Don't include your `dso_config.json`: it contains your usernames.
- **Changed the code?** Close the app, run the build command again and replace the old files, keeping your `dso_config.json`.

## Where your data goes

Passwords are kept in the Windows Credential Manager, never in a file. Deleting a profile deletes its password too.

Everything else (profile names, usernames, launcher path, language and theme) is in `dso_config.json`, next to `main.py` or the `.exe`. Git ignores that file, so you won't upload it by accident.

## If something goes wrong

**"Launcher window not found"**
The launcher was probably already open. Close it and try again.

**"The launcher lost focus"**
Another window came to the front, so the app stopped rather than type your password in the wrong place. Close the launcher and try again without clicking anywhere.

**"Login form not found"**
The app didn't see the username and password fields, so it typed nothing. Close the launcher and try again. On a slow connection, raise `FORM_TIMEOUT` near the top of `main.py`. If it happens every time, the launcher's layout has probably changed.

**"The launcher needs administrator rights", or nothing gets typed**
Run the app as administrator. For the `.exe`, right-click it and choose **Run as administrator**. For `main.py`, start it from a terminal opened as administrator.

**"No saved password for this profile"**
The password is no longer in Windows. Delete the profile and add it again.

**`ModuleNotFoundError` at startup**
Start the app with `.venv\Scripts\python main.py`, not just `python main.py`.
