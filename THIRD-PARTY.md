# Other people's work in the release

The `.exe` carries these programs next to iPhone Mirror's own code. They are unchanged, run as separate programs or libraries, and keep their own licences.
The full texts are in `packaging/licenses` and, inside the unpacked app, in `licenses`.

| Part | Version | Licence | Source code |
|---|---|---|---|
| uxplay-windows, with UxPlay, GStreamer, FFmpeg, x264, x265 and others | 2.0.0.1736 | GPL-3.0 (parts: GPL-2.0, LGPL, BSD, Apache-2.0) | https://github.com/leapbtw/uxplay-windows/tree/2.0.0.1736, https://github.com/FDH2/UxPlay, and the packages listed in `uxplay-windows.rtf` |
| Qt and PySide6 (Essentials) | 6.12.1 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git, https://download.qt.io/official_releases/ |
| go-ios | 1.3.2 | MIT | https://github.com/danielpaulus/go-ios |
| Python | 3.13 | PSF | https://www.python.org/downloads/source/ |

Left out of uxplay-windows: `dnssd.dll` and `d3dcompiler_47.dll`, which Bonjour and Windows provide themselves.
You can replace the Qt files in `%LOCALAPPDATA%\iPhone Mirror\app\...\lib\PySide6` with your own build.

The release also has `WebDriverAgent.ipa` (appium/WebDriverAgent 16.15.3, BSD licence, https://github.com/appium/WebDriverAgent). It is Appium's own build,
unsigned and repackaged by `tools/make_ipa.py`: debug symbols removed and one bundle ID changed, so signing tools accept it.

Apple's developer tools, USB driver and Bonjour are not included.
