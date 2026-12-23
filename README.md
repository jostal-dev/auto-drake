# auto-drake

DrakenSangOnline multi account wrapper.

A small Windows app that saves your Drakensang Online accounts, opens the official launcher and logs in with the one you choose. The interface is available in English, Italian and French.

This is an unofficial tool, not affiliated with the makers of the game.

## Requirements

- Windows
- Python 3 (tested with 3.12)
- The official Drakensang Online launcher, already installed

## Installation

Download or clone this repository, open a terminal in its folder and run:

```
python -m pip install customtkinter keyring pygetwindow
```

## First-time setup

1. Start the app:

   ```
   python main.py
   ```

2. Choose your language (EN, IT or FR) in the top-right corner.
3. Click **Browse** and select the launcher executable, `thinclient.exe`.
4. Click **Add profile** and enter a profile name, your username or email, and your password. Repeat for each account.

The app remembers all of this the next time you open it.

## Logging in

1. Select a profile from the dropdown.
2. Click **LAUNCH & LOGIN**.
3. Don't touch the keyboard or mouse until the login is submitted.

The app opens the launcher, waits for the login page, enters your credentials and then closes itself. To log in with another account, start the app again.

To change a saved username or password, delete the profile and add it again.

## Where your data is stored

| Data | Location |
| --- | --- |
| Passwords | Windows Credential Manager, never in a file |
| Profile names, usernames, launcher path, language | `dso_config.json`, next to `main.py` |

`dso_config.json` contains your usernames or emails, so don't share it. Git already ignores it.

Deleting a profile in the app also deletes its saved password.

## Troubleshooting

| Problem | Solution |
| --- | --- |
| "Launcher window not found" | The app only detects launcher windows opened after you click the button. Close any launcher that is already open and try again. |
| "The launcher lost focus" | Another window came to the front, so the app stopped to avoid typing your password there. Close the launcher and try again without clicking elsewhere. |
| "The launcher needs administrator rights", or nothing is typed | Open the terminal as administrator and start the app from there. |
| The credentials are typed before the login page is ready | Increase `PAGE_LOAD_DELAY` (in seconds) near the top of `main.py`. |
| The credentials go into the wrong field | The app expects the cursor to be in the username field when the launcher opens. If it isn't, log in manually. |
| "No saved password for this profile" | The password was removed from Windows. Delete the profile and add it again. |
| `ModuleNotFoundError` at startup | Install the packages with the same Python you use to start the app: `python` and `py` can be different versions. |
