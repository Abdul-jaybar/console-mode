# Licenses

PCStation's own code, icon, themes and sounds are by Abdullah Noaman, under the [MIT license](../LICENSE).

The Windows download also carries these parts, unchanged, so there is nothing else to install. Each one keeps its own license, and the full texts are in this folder.

| Part | What it does | License | Source code |
|---|---|---|---|
| Python 3.12 | Runs the app | [PSF](Python.txt) | https://github.com/python/cpython |
| Qt 6.12 and PySide6 6.12 | Draws everything | [LGPL 3.0](LGPL-3.0.txt), which builds on the [GPL 3.0](GPL-3.0.txt) | https://download.qt.io/official_releases/ |
| pygame-ce 2.5 | Reads the controller | [LGPL 2.1](LGPL-2.1.txt) | https://github.com/pygame-community/pygame-ce |
| SDL 2 (inside pygame-ce) | Reads the controller | [zlib](SDL2.txt) | https://github.com/libsdl-org/SDL |
| uiautomation 2.0 | Notices when you select a text box | [Apache 2.0](uiautomation.txt) | https://github.com/yinkaisheng/Python-UIAutomation-for-Windows |
| pycaw | Volume | [MIT](pycaw.txt) | https://github.com/AndreMiras/pycaw |
| comtypes 1.5 | Talks to Windows for the two above | [MIT](comtypes.txt) | https://github.com/enthought/comtypes |
| psutil 7 | Used by pycaw | [BSD 3-Clause](psutil.txt) | https://github.com/giampaolo/psutil |
| Microsoft Visual C++ runtime | Needed by Python and Qt | Microsoft's redistributable terms | Comes with Python and Qt |

**Qt and pygame-ce (LGPL).** They are separate files in `files/runtime/Lib/site-packages`, so you can swap in your own builds of them. You may also take the app apart to debug such a change. Qt contains smaller open source parts of its own, listed at https://doc.qt.io/qt-6/licenses-used-in-qt.html.

**Not included.** No game covers, app logos or fonts are in this repository or the download. PCStation gets covers and logos from Steam, Epic or each app's own website on your PC, when it needs them, and they belong to their owners.
