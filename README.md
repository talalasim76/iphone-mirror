# iPhone Mirror

See and control your iPhone from a Windows PC: live screen, mouse as your finger, PC keyboard for typing. No jailbreak and no Mac.

![The window](docs/window.png)

- **Click** to tap, **drag** to swipe, **hold** for a long press, **scroll** to scroll, **type** to type
- **Two kinds of video:** over the USB cable (about 20 frames a second) or over Wi-Fi (usually 40 to 60, with sound)
- **Working buttons on the frame:** volume, and the ringer switch chooses whether sound plays on the PC or the iPhone
- **Turn the screen** sideways from the PC, in apps that allow it
- **Reconnects by itself** after a dropped cable or Wi-Fi

## What you need

| | |
|---|---|
| PC | Windows 10 or 11, 64-bit |
| iPhone | **iOS 16 or older.** iOS 17 and newer aren't supported yet. Tested only on an iPhone X with iOS 16.7 |
| Cable | A USB data cable. Control always goes through it, also during Wi-Fi video |
| iTunes | For Apple's USB driver: [apple.com/itunes](https://www.apple.com/itunes/) |
| Bonjour | Only for Wi-Fi video and sound on the PC: [Apple's Bonjour download](https://support.apple.com/en-us/106380) |
| Apple ID | To sign the helper app. A free one works, but the signature lasts 7 days |

## Get started

1. Download **`iPhone.Mirror.exe`** and **`WebDriverAgent.ipa`** from the [latest release](../../releases/latest).
2. **Put the helper on your iPhone.** Apple gives normal apps no way to tap for you, so a small helper has to run on the phone. It is
   [WebDriverAgent](https://github.com/appium/WebDriverAgent), an open-source testing tool. Install the `.ipa` with a signing tool such as
   [Sideloadly](https://sideloadly.io/), using your own Apple ID. iPhone Mirror never asks for your Apple ID.
3. **On the iPhone:** trust it in **Settings > General > VPN & Device Management**, then turn on **Settings > Privacy & Security > Developer Mode**
   and restart the phone when it asks. (iOS 15 and older have no Developer Mode.)
4. Plug the iPhone in, unlock it and tap **Trust** if it asks.
5. Open **`iPhone.Mirror.exe`**. There is nothing to install: it unpacks itself the first time (about 15 seconds and 350 MB), and fetches
   Apple's developer tools for your iOS version once.

Windows may say **"Windows protected your PC"**, because the file isn't signed with a paid certificate. If you downloaded it from this
page, choose **More info > Run anyway**. You can also build it yourself, see [below](#build-it-yourself).

### Wi-Fi video

1. Put the iPhone on the same network as the PC and click the **Wi-Fi button** in the bar.
2. If Windows Firewall asks about `uxplay-windows.exe`, allow it on private networks only.
3. The first time, the iPhone asks for a password: type the code the app shows.

## Controls

| Do this | To |
|---|---|
| Click / hold / drag | Tap / long press / swipe |
| Mouse wheel | Scroll (Shift + wheel: sideways) |
| Type | Type into the selected text box |
| Home button or Ctrl+H | Go to the Home Screen |
| Open apps button or Ctrl+Up | Open the app switcher |
| Turn button or Ctrl+R | Turn the screen sideways, and back |
| Wi-Fi button | Switch between Wi-Fi and USB video |
| Ringer switch on the frame | Move the sound between PC and iPhone |
| Volume buttons on the frame | Volume up and down |
| Drag the frame / its corners | Move / resize the window (Ctrl+0: full size and back) |

## If something goes wrong

| Message | What to do |
|---|---|
| This PC needs Apple's USB driver | Install iTunes |
| Connect your iPhone / iPhone unplugged | Check the cable. It reconnects by itself |
| Plugged in but not answering | Unlock the iPhone, tap **Trust**, replug. If it keeps dropping, try another cable or port |
| Apple's USB service on this PC is stuck | Click **Restart service** and **Yes**, then replug the iPhone. If that fails, restart the PC. A worn cable is a common cause |
| The helper app isn't on this iPhone | Do step 2 above |
| The helper's signature expired or isn't trusted | Sign it again (every 7 days with a free Apple ID), or trust it (step 3) |
| Developer Mode is off | Do step 3 above |
| The iPhone can't see iPhone-Mirror | Same network? Bonjour installed? Firewall allowed? |

Logs are in `%LOCALAPPDATA%\iPhone Mirror\logs`. What you type is never written to them.

## Limits

- Drags play after you let go of the mouse, not while you move it.
- A fast double-click arrives as two taps about 0.4 seconds apart, so double-tap gestures may not register.
- While the phone is locked, control pauses. Unlock it on the phone itself.
- Choosing the iPhone's speaker during Wi-Fi video ends that video, because iOS ties the two together. The picture then returns to USB.
- Protected video (from some streaming apps) may stay black.

## Privacy

- Control only travels over the cable. The helper on the phone accepts connections from the cable only.
- The Wi-Fi receiver runs only while the app is open. It accepts only the iPhone that is plugged in, and only after its code has been typed.
- The app has no accounts, tracking or telemetry. It goes online once per iOS version, to fetch Apple's developer tools.
- Settings, logs and the pairing stay in `%LOCALAPPDATA%\iPhone Mirror`. **To remove everything,** close the app and delete that folder and
  `%APPDATA%\leapbtw`, and delete WebDriverAgent from the iPhone.

Use it only with an iPhone that is yours, or with its owner's permission.

## Build it yourself

You need 64-bit Python 3.13. In the project folder:

    py -3.13 -m venv .venv
    .venv\Scripts\python -m pip install PySide6-Essentials==6.12.1

Download these and put them in place:

| File | From | Put it at |
|---|---|---|
| `go-ios-win.zip` 1.3.2 | [danielpaulus/go-ios](https://github.com/danielpaulus/go-ios/releases) | unzip to `vendor\go-ios\bin\` |
| `uxplay-windows.zip` 2.0.0.1736 | [leapbtw/uxplay-windows](https://github.com/leapbtw/uxplay-windows/releases/tag/2.0.0.1736) | `vendor\uxplay\` as it is, and unzipped to `vendor\uxplay\app\` |
| `WebDriverAgentRunner-Runner.zip` 16.15.3 | [appium/WebDriverAgent](https://github.com/appium/WebDriverAgent/releases) | `python tools\make_ipa.py <zip> WebDriverAgent.ipa` |

Then:

    .venv\Scripts\python -m mirror                     (run it)
    .venv\Scripts\python packaging\build.py            (make dist\iPhone Mirror.exe)
    .venv\Scripts\python -m unittest discover tests    (test it, no phone needed)

`tools\usb_ports.py` lists what is really plugged into each USB port, for when Windows' own list is stuck.

## Built with

[UxPlay](https://github.com/FDH2/UxPlay) through [uxplay-windows](https://github.com/leapbtw/uxplay-windows), [go-ios](https://github.com/danielpaulus/go-ios),
[WebDriverAgent](https://github.com/appium/WebDriverAgent), [Qt for Python](https://doc.qt.io/qtforpython-6/) and [Python](https://www.python.org/).
Their licences and sources are listed in [THIRD-PARTY.md](THIRD-PARTY.md).

Not made or endorsed by Apple. iPhone, iTunes, AirPlay and Bonjour are trademarks of Apple Inc.
