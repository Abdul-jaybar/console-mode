# Open Source Console Mode for PC

**Literally turns your PC into a console.** Pick up your PS5 DualSense controller and run your whole Windows PC from the couch: a console-style home screen for your games and apps, a slide-in menu, live animated themes, an on-screen keyboard and a touchpad mouse.

![Home screen with the Christmas theme](docs/screenshots/home.jpg)

Created and designed by **Noaman Khan**, built with Claude. Free and open source under the MIT license.

## Features

### A home screen for everything
Hold **Options** to open the home screen. Your games sit in a row with their real cover art (Steam, Epic and games from other launchers like Valorant or Minecraft), your apps have their own tab with their official logos, and the sidebar switches between Games, Apps and Controls. Every move has a soft sound and a little click in the controller.

![Apps tab with the Aurora theme](docs/screenshots/apps.jpg)

### 12 live themes
The background is drawn live by the app, so it moves: falling snow and twinkling string lights for Christmas, northern lights, cherry blossom petals, autumn leaves, fireflies, deep sea light rays, a nebula, neon rain, a sunset grid, glowing embers and moonlit fog. **Seasonal** (the default) picks one for the time of year. Left and right try each theme live, and the controller's light bar changes colour to match.

![Theme picker](docs/screenshots/themes.jpg)

![All 12 themes](docs/screenshots/all-themes.jpg)

### Quick menu, anywhere
Tap **Options** (or PS) over any app or game for the quick menu: home, keyboard, volume, mute, game mode, theme, switch apps, settings, lock, and hold-to-confirm sleep, restart and turn off.

![Quick menu](docs/screenshots/quick-menu.jpg)

### Real settings
Change everything with the controller: theme, full-screen apps, brand logos, sounds, vibration, light bar, touchpad, stick and scroll speeds, natural scrolling, the pop-up keyboard, game mode and starting with Windows. Changes save as you go.

![Settings](docs/screenshots/settings.jpg)

### Opens like a console
Apps you start from the home screen open full screen with no window frame, and websites like Netflix and YouTube open as their own full-screen window with no browser bar. A Starting screen shows until the app is ready. Apps still run as normal Windows programs underneath, just shown full screen.

![Starting an app](docs/screenshots/starting.jpg)

### Type with the controller
Press **Triangle**, or just select a text box and the keyboard pops up by itself in most apps.

![On-screen keyboard](docs/screenshots/keyboard.jpg)

### And the rest
- **Touchpad = trackpad.** Slide to move the cursor, press to left-click, press with two fingers to right-click, slide two fingers to scroll.
- **Game mode.** Games get the controller to themselves; it turns on by itself when you start a game.
- **Logos everywhere.** Official logos for about 100 apps and games, Epic's own covers, and the big logos Microsoft Store apps ship with. Drop your own picture in a folder to use it for any tile.
- **Original look and sound.** No Sony logos, sounds or artwork. The screenshots use made-up game names.

## Install it (Windows 10 or 11)

Nothing else to download: the package comes with everything it needs inside.

1. Unzip **ConsoleMode-1.5-windows.zip** anywhere, for example your Downloads.
2. Double-click **Install Console Mode** in the unzipped folder. It copies Console Mode to your user folder, adds it to your Start menu and desktop with its own icon, closes any older copy, and opens it.
3. Connect the controller (USB cable, or Bluetooth: hold **Create + PS** until the light flashes, then add it in Windows Bluetooth settings).
4. From then on, open **Console Mode** from the Start menu or desktop, like any app.

The home screen shows the version at the bottom left, so you can check you're on the new one.

**How it behaves:** it opens with a short chime and goes straight to the home screen. Circle takes you to your desktop, and the controller keeps working there while Console Mode is open (it shows by the clock). To close it completely, pick **Quit Console Mode** in the menu or under Controls, or right-click its icon by the clock and pick Quit. It doesn't start with Windows unless you turn that on in Settings.

**Settings:** tap Options and pick **Settings**, or open **Controls > Settings** on the home screen. You can change the theme, full-screen apps, brand logos, sounds, vibration, the light bar, touchpad, stick and scroll speeds, natural scrolling, the pop-up keyboard, game mode and starting with Windows. Changes save as you go.

To update it later, unzip the new version and run **Install Console Mode** again. **Uninstall Console Mode** removes the app and its shortcuts (your settings stay in `%APPDATA%\ConsoleMode`).

If anything looks wrong, open the log from the icon by the clock.

## Controller buttons (desktop)

| Button | Does |
|---|---|
| Touchpad slide | Move the cursor |
| Touchpad press | Left-click (hold to drag) |
| Touchpad press with 2 fingers | Right-click |
| 2 fingers slide | Scroll (up, down and sideways) |
| Left stick | Move the cursor too |
| Right stick | Scroll |
| D-pad | Arrow keys (they repeat while held) |
| Cross | Left-click |
| Circle | Esc (back / close) |
| Square | Enter |
| Triangle | Show or hide the keyboard |
| L1 / R1 | Previous / next tab |
| L2 / R2 | Browser back / forward |
| Options | Quick menu (tap) or home screen (hold half a second) |
| Create | Task view (all open windows) |
| L3 | Windows Start menu |
| R3 | Middle-click |
| Mic | Mute the PC |
| PS | Same as Options, if Windows or Steam lets it through |
| Press the touchpad with two fingers | Right-click |

**Game mode** stops the controller from moving the mouse, so games get it to themselves. It turns on by itself when you start a game from the home screen, and you can switch it in the quick menu. It turns off when you pick **Desktop** or open an app. The light bar dims while it's on. In a game, a tap of Options goes to the game (its pause menu); hold Options to open the quick menu.

**On the home screen:** D-pad or left stick moves, Cross opens, Circle goes back. Move left past the first tile (or press Triangle) to open the sidebar. L1/R1, L2/R2 or up/down switch between Games, Apps and Controls. A sideways swipe on the touchpad scrolls the row too.

**In the quick menu:** up/down moves, left/right changes the volume, Cross selects (hold it for sleep, restart and turn off), Circle or PS closes it.

**On the keyboard:** D-pad moves, Cross types, Square deletes, Triangle adds a space, L2 is Shift (twice for caps lock), R2 is Enter, L1/R1 move the text cursor, Circle closes it. The touchpad still moves the mouse, so you can click into another box.

## Themes

Open the quick menu (tap PS) and pick **Theme**, or go to **Controls > Themes** on the home screen. Left and right try each theme live; Cross keeps it, Circle goes back to the one you had.

## Your own logos

Put a picture in `%APPDATA%\ConsoleMode\logos` named like the app or game (for example `Discord.png` or `VALORANT.jpg`) and it's used for that tile. Set `"brand_logos": false` under `"look"` in the settings file to use the plain Windows icons instead of the brand logos from the web.

## Change the buttons

Everything lives in `%APPDATA%\ConsoleMode\config.json` (hold PS, then Controls > Settings opens it). Changes apply as soon as you save. Only include what you want to change; the rest uses the defaults. A settings file from the first version is tidied by itself the first time this version opens, keeping only what you changed (that old file is what made PS close the home screen). `defaults-reference.json` beside it shows every default. Example:

```json
{
  "controller": {
    "buttons": {
      "square": "keys:ctrl+w",
      "r2": "volume:up",
      "l2": "volume:down",
      "create": {"tap": "taskview", "hold": "power:lock", "hold_time": 1.0}
    },
    "touchpad_speed": 1.3,
    "natural_scroll": false
  },
  "launcher": {
    "games": [{"name": "Minecraft", "target": "C:\\Path\\To\\Minecraft.exe", "game": true}],
    "hidden": ["Some App I Never Use"]
  }
}
```

**Actions you can use:** `mouse:left|right|middle`, `key:<name>` (enter, esc, space, tab, up, down, left, right, f, f11, win, backspace, delete, home, end, pageup, pagedown, browser_back, browser_forward…), `keys:ctrl+shift+t`, `text:hello`, `url:https://…`, `run:C:\path\app.exe`, `launcher` (open or close home), `home` (open home, never close it), `quickmenu`, `keyboard`, `taskview`, `pause_controls`, `media:playpause|next|prev|stop`, `volume:up|down|mute`, `power:sleep|lock|screenoff`, `none`.
A button can also be `{"tap": …, "hold": …, "hold_time": 1.5, "confirm": "Keep holding to …"}` for a short press and a long press.

Controller button names: `cross circle square triangle dpad_up dpad_down dpad_left dpad_right l1 r1 l2 r2 l3 r3 create options mic ps touchpad_click touchpad_click_two_fingers`.
Other settings: `rumble` (haptics on/off), `adaptive_triggers`, `launcher.online_art` (cover art and logos from the internet for tiles that have none), `left_stick`/`right_stick` (`mouse`, `scroll` or `none`), `mouse_speed`, `scroll_speed`, `touchpad_acceleration`, `tap_to_click`, `lightbar` (a colour like `"#2f6bff"`), `pause_when_game_starts`, `keyboard.auto_popup`, `sounds`, `gpu`.

## If something fights with it

- **Not sure the new version installed?** The home screen shows the version at the bottom left (this is 1.5). Opening the new version closes any older copy that is still running, and the installer does too.

- **Steam.** When Steam is open, its Steam Input can also turn the controller into a mouse, so the cursor moves twice. Console Mode spots Steam and shows these steps once. In Steam, open Settings > Controller, turn off Steam Input for PlayStation controllers, and turn off Guide Button Focuses Steam so the PS button stays with Console Mode.
- **DS4Windows, DSX or HidHide** can hide the controller from other apps. Close them while you use Console Mode.
- **Black launcher screen.** Set `"gpu": false` in the settings.
- **Keyboard doesn't pop up by itself** in some apps: press Triangle. Automatic pop-up works best in browsers and modern apps.
- **Over Bluetooth**, the app switches the controller to its full report mode (needed for the touchpad). If an old game misbehaves after you quit Console Mode, turn the controller off and on.

## A ready-made alternative

Steam's **Big Picture mode** already lets a controller drive a launcher and desktop. Console Mode is lighter and does exactly the touchpad, keyboard and launcher setup described here.

## Files

- `consolemode/` the app (Python). `ui/launcher.py` is the home screen, `ui/keyboard.py` the keyboard, `mapper.py` the controller-to-mouse logic, 
- `tests/` checks for the logic (`python -m pytest tests`).
- `%APPDATA%\ConsoleMode\` your settings, sounds and log.

## License

MIT. See LICENSE. Copyright (c) 2026 Noaman Khan.
