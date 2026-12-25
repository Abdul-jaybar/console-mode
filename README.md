# PCStation

**Turn your PC into a PS5-style console.** Pick up a PS5 controller, sit on the couch and run your whole Windows PC with it: a home screen for your games and apps, a slide-in menu, live moving themes, an on-screen keyboard, and the controller's touchpad as your mouse.

![PCStation in use: moving through games and apps, changing the theme and opening the menu](docs/screenshots/demo.webp)

**[Download for Windows](../../releases/latest)** · free and open source · Windows 10 and 11 · made by **Abdullah Noaman**

![Home screen with the Christmas theme](docs/screenshots/home.jpg)

## Install it

You need a Windows 10 or 11 PC and a PS5 DualSense controller. Everything else is inside the download.

1. Open the **[latest release](../../releases/latest)** and download **PCStation-1.6-windows.zip**.
2. Right-click the zip and pick **Extract All**, then open the new folder.
3. Double-click **Install PCStation**. It adds PCStation to your Start menu and desktop, then opens it.
4. Connect the controller with a USB cable. For Bluetooth, hold **Create + PS** until the light flashes, then add it in Windows' Bluetooth settings.
5. Tap **Options** for the menu, or hold it for the home screen.

**If Windows warns you:** a blue "Windows protected your PC" box means the app has no paid signing certificate, which is normal for small free apps. Click **More info**, then **Run anyway**. If it says the publisher could not be verified, click **Run**. Only do this for a copy you got from this page, and you can read all of the code here first.

**To update,** download the new version and run **Install PCStation** again. Your settings stay. If you had **Console Mode**, the app's old name, this replaces it and brings your settings along.

**To remove it,** run **Uninstall PCStation** from the same folder. Your settings stay in `%APPDATA%\PCStation`, so delete that folder too if you want everything gone.

## What it does

### A home screen for your games and apps
Hold **Options** to open it. Your games sit in a row with their cover art, from Steam, Epic and other launchers. Your apps have their own tab with their own logos. Every move has a soft sound and a little click in the controller.

![Apps tab with the Aurora theme](docs/screenshots/apps.jpg)

### 12 live themes
The backgrounds move: falling snow, northern lights, cherry blossom petals, fireflies, neon rain and more. **Seasonal**, the default, picks one for the time of year, and the controller's light bar changes colour to match.

![Theme picker](docs/screenshots/themes.jpg)

![All 12 themes](docs/screenshots/all-themes.jpg)

### A quick menu over anything
Tap **Options** over any app for volume, keyboard, themes, settings, switching apps, sleep and more.

![Quick menu](docs/screenshots/quick-menu.jpg)

### Settings you can change from the couch
Theme, sounds, vibration, light bar, touchpad and scroll speeds, game mode, starting with Windows and more. Changes save as you go.

![Settings](docs/screenshots/settings.jpg)

### Apps that open like on a console
Apps open full screen with no window frame, and sites like Netflix and YouTube open with no browser bar. They're still your normal Windows programs underneath.

![Starting a game](docs/screenshots/starting.jpg)

### Typing with the controller
Press **Triangle**, or select a text box and the keyboard pops up by itself in most apps.

![On-screen keyboard](docs/screenshots/keyboard.jpg)

The screenshots are drawn by the app itself, with made-up games.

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

**Game mode** stops the controller from moving the mouse, so games get it to themselves. It turns on by itself when you start a game from the home screen, and you can switch it in the quick menu. It turns off when you pick **Desktop** or open an app. The light bar dims while it's on. In a game, a tap of Options goes to the game (its pause menu); hold Options to open the quick menu.

**On the home screen:** D-pad or left stick moves, Cross opens, Circle goes back. Move left past the first tile (or press Triangle) to open the sidebar. L1/R1, L2/R2 or up/down switch between Games, Apps and Controls. A sideways swipe on the touchpad scrolls the row too.

**In the quick menu:** up/down moves, left/right changes the volume, Cross selects (hold it for sleep, restart and turn off), Circle or PS closes it.

**On the keyboard:** D-pad moves, Cross types, Square deletes, Triangle adds a space, L2 is Shift (twice for caps lock), R2 is Enter, L1/R1 move the text cursor, Circle closes it. The touchpad still moves the mouse, so you can click into another box.

## Themes

Open the quick menu (tap Options) and pick **Theme**, or go to **Controls > Themes** on the home screen. Left and right try each theme live; Cross keeps it, Circle goes back to the one you had.

## Your own logos

Put a picture in `%APPDATA%\PCStation\logos` named like the app or game (for example `Discord.png` or `VALORANT.jpg`) and it's used for that tile. Set `"brand_logos": false` under `"look"` in the settings file to use the plain Windows icons instead of the brand logos from the web.

## Change the buttons

Everything lives in `%APPDATA%\PCStation\config.json` (**Settings > Advanced settings file** opens it). Changes apply as soon as you save. Only include what you want to change; the rest uses the defaults. `defaults-reference.json` beside it shows every default. Example:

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

- **Not sure the new version installed?** The home screen shows the version at the bottom left (this is 1.6). Opening the new version closes any older copy that is still running, and the installer does too.

- **Steam.** When Steam is open, its Steam Input can also turn the controller into a mouse, so the cursor moves twice. PCStation spots Steam and shows these steps once. In Steam, open Settings > Controller, turn off Steam Input for PlayStation controllers, and turn off Guide Button Focuses Steam so the PS button stays with PCStation.
- **DS4Windows, DSX or HidHide** can hide the controller from other apps. Close them while you use PCStation.
- **Black launcher screen.** Set `"gpu": false` in the settings.
- **Keyboard doesn't pop up by itself** in some apps: press Triangle. Automatic pop-up works best in browsers and modern apps.
- **Over Bluetooth**, the app switches the controller to its full report mode (needed for the touchpad). If an old game misbehaves after you quit PCStation, turn the controller off and on.

## What it connects to

PCStation has no account, no ads and no tracking. To fill in missing pictures, it looks up game covers on Steam and Epic and logos on each app's own website, and Google's icon service when a site has none. Those services see the name of the game or app it's looking for. To turn this off, set `"online_art": false` under `"launcher"` in the settings file.

## For developers

- `pcstation/` is the app, in Python. `ui/launcher.py` is the home screen, `ui/quickmenu.py` the menu, `ui/keyboard.py` the keyboard and `mapper.py` the controller-to-mouse logic.
- `python -m pytest tests` runs the tests.
- **Start PCStation from source** runs it with your own Python 3.10 or newer, and **Install PCStation from source** builds an exe.
- `tools/build_package.sh` builds the ready-made Windows download.
- `%APPDATA%\PCStation\` holds your settings, sounds and log.

## Credits and license

Created and designed by **Abdullah Noaman**, built with Claude. Free under the [MIT license](LICENSE). The download also includes other open source software, listed in [licenses](licenses/README.md).

PCStation is not made by, approved by or connected with Sony. PlayStation, PS5 and DualSense are trademarks of Sony Interactive Entertainment. PCStation uses no Sony logos, sounds or artwork. Other app and game names, logos and covers belong to their owners.
