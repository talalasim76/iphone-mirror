"""Starts the helper app on the iPhone with go-ios, and explains failures in plain words."""
import json, logging, os, subprocess, time
from pathlib import Path
from . import usbmux, wda as wda_mod
ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("IPHONE_MIRROR_DATA") or ROOT)      # settings and logs; the .exe keeps them outside its own files
IOS = ROOT / "vendor/go-ios/bin/ios.exe"
DDI = ROOT / "vendor/ddi-16.7/DeveloperDiskImage.dmg"
IMAGES = DATA / "developer-images"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
log = logging.getLogger("mirror")

class HelperError(Exception):
    pass

class ServiceStuck(HelperError):
    """Apple's service lists the phone but hangs up on every connection. Only plugging in again (or a restart) clears it."""

def explain(text):
    t = text.lower()
    if "could not be, unlocked" in t or "passwordprotected" in t or "devicelocked" in t:
        return "Unlock your iPhone so the helper can start"
    if any(s in t for s in ("explicitly trusted", "invalid code signature", "inadequate entitlements", "profile has expired", "not valid for use", "0xe8008")):
        return "The helper's signature expired or isn't trusted. Sign it again with Sideloadly"
    return "The helper app would not start (details in logs/helper.log)"

class Helper:
    def __init__(self): self.proc, self.logfile = None, DATA / "logs/helper.log"

    def _ios(self, *args, timeout=40):
        r = subprocess.run([str(IOS), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)
        return r.stdout + "\n" + r.stderr

    def airplay_id(self):
        """The address the iPhone gives itself when it uses AirPlay."""
        try:
            for line in self._ios("info").splitlines():        # go-ios mixes its own log lines, also JSON, with the answer
                if '"EthernetAddress"' in line: return json.loads(line[line.index("{"):]).get("EthernetAddress") if line.lstrip().startswith("{") else line.split('"')[3]
        except (ValueError, OSError, subprocess.SubprocessError) as e: log.warning("airplay id: %s", type(e).__name__)

    def answering(self, dev):
        w = wda_mod.Wda(dev)
        try: return bool(w.call("GET", "/status", timeout=3).get("ready"))
        except Exception: return False
        finally: w.close()

    def _mount(self, v, say):
        """Apple's developer tools have to be loaded once after each restart of the phone."""
        if "image signature" in self._ios("image", "list"): return
        if DDI.exists() and v and v[:2] == (16, 7): out = self._ios("image", "mount", f"--path={DDI}")
        else:
            say("Getting Apple's developer tools for this iOS version. This happens once and needs the internet")
            IMAGES.mkdir(parents=True, exist_ok=True); out = self._ios("image", "auto", f"--basedir={IMAGES}", timeout=180)
        if "image signature" in self._ios("image", "list"): return
        log.warning("mount: %s", out[-800:])
        if "lockdown connection failed" in out.lower(): raise HelperError("The iPhone is plugged in but not answering. Unlock it, tap Trust if asked, or reconnect the cable")
        if any(t in out.lower() for t in ("no such host", "dial tcp", "download")): raise HelperError("Couldn't download Apple's developer tools. Check this PC's internet connection")
        raise HelperError("Unlock your iPhone so Apple's developer tools can load")

    def ensure(self, dev, stopping, say):
        if self.answering(dev): return
        if usbmux.service_stuck(dev):        # asking on would only pile connections onto it
            log.warning("usb: Apple's service hangs up on entry %s", dev)
            raise ServiceStuck("Apple's USB service on this PC is stuck. Restart it here, or restart the PC")
        self.stop()
        say("Checking the iPhone…")
        v = usbmux.ios_version(dev)
        if v and v[0] >= 17: raise HelperError(f"iOS {v[0]} isn't supported yet. This version works with iOS 16 and older")
        try:
            out = self._ios("apps", "--list"); ids = [w for line in out.splitlines() for w in line.split()[:1] if "WebDriverAgentRunner" in w and "xctrunner" in w]
            if not ids:
                if "lockdown connection failed" in out.lower() or "pair" in out.lower() and "err" in out.lower(): raise HelperError("The iPhone is plugged in but not answering. Unlock it, tap Trust if asked, or reconnect the cable")
                raise HelperError("The helper app isn't on this iPhone. Install WebDriverAgent.ipa with Sideloadly, as the guide shows")
            if v and v[0] == 16 and '"DeveloperModeEnabled":false' in self._ios("devmode", "get").replace(" ", ""):
                raise HelperError("Developer Mode is off. On the iPhone, turn it on in Settings > Privacy & Security > Developer Mode")
            self._mount(v, say)
        except subprocess.TimeoutExpired:
            raise HelperError("The iPhone did not answer. Unlock it and check the cable")
        say("Starting the helper on the iPhone…")
        self.logfile.parent.mkdir(exist_ok=True)
        with open(self.logfile, "wb") as f:
            self.proc = subprocess.Popen([str(IOS), "runwda", f"--bundleid={ids[0]}", f"--testrunnerbundleid={ids[0]}", "--xctestconfig=WebDriverAgentRunner.xctest",
                "--env=USE_IP=127.0.0.1", f"--env=USE_PORT={wda_mod.PORT}", f"--env=MJPEG_SERVER_PORT={wda_mod.VIDEO_PORT}"], stdout=f, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        end = time.monotonic() + 35
        while time.monotonic() < end and not stopping.wait(0.5):
            if self.answering(dev): return
            if self.proc.poll() is not None: break
        self.stop()
        if not stopping.is_set(): raise HelperError(explain(self.logfile.read_text("utf-8", "replace")))

    def stop(self):
        if self.proc and self.proc.poll() is None:
            # Ask the helper to quit first, so reopening the app at once can't attach to one that is about to die.
            try:
                w = wda_mod.Wda(usbmux.usb_device_id()); w.call("GET", "/wda/shutdown", timeout=3); w.close()
                self.proc.wait(4)
            except Exception: pass
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(5)
            except subprocess.TimeoutExpired: self.proc.kill()
        self.proc = None
