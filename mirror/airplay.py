"""Runs the AirPlay receiver (UxPlay) hidden, only for this iPhone, and reports when its picture appears and disappears."""
import _winapi, json, logging, msvcrt, os, re, secrets, shutil, subprocess, sys, threading, time, winreg
from pathlib import Path
from . import service, win
from .helper import DATA, NO_WINDOW, ROOT
APP, NAME, SETTINGS = ROOT / "vendor/uxplay/app", "iPhone-Mirror", DATA / "wifi.json"
SIZE = re.compile(rb"video/x-raw.*?width=\(int\)(\d+), height=\(int\)(\d+)")
log = logging.getLogger("mirror")

def arguments(pin, phone):
    """-restrict/-allow: only this phone. -pin with -reg: and only after typing the code once (without -reg, UxPlay
    lets anyone in who claims to be paired). avdec_h264: the default decoder holds six frames back (100 ms)."""
    return (f"-n {NAME} -nh -pin {pin} -reg paired.txt -key receiver.pem -restrict -allow {phone} -p -s 1920x1080@60 -fps 60 "
            "-vsync no -as wasapi2sink -vs d3d11videosink -vd avdec_h264 -nofreeze -reset 5")

def set_aside_windows_11_file(app=None, build=None):
    """The receiver brings a shader compiler taken from Windows 11. Windows 10 can't load it and shows "Entry Point Not Found" at
    every start. With it out of the way, Windows 10's own copy is used."""
    f = (app or APP) / "d3dcompiler_47.dll"
    if (build or sys.getwindowsversion().build) < 22000 and f.exists():
        try: f.replace(f.with_name(f.name + ".windows11")); log.info("airplay: using Windows 10's own shader compiler")
        except OSError as e: log.warning("airplay: could not set the Windows 11 file aside: %s", e)

def borrow_vulkan(app=None, system=None, places=None):
    """The receiver can't start without vulkan-1.dll, although it draws with Direct3D. Graphics drivers bring that file, but older
    ones don't. Microsoft Edge, which is part of Windows, has a copy."""
    app, system = app or APP, system or Path(os.environ["SystemRoot"]) / "System32"
    if (app / "vulkan-1.dll").exists() or (system / "vulkan-1.dll").exists(): return True
    if places is None: places = [Path(os.environ[v]) / p for v in ("ProgramFiles(x86)", "ProgramFiles") if v in os.environ for p in ("Microsoft/Edge/Application", "Microsoft/EdgeWebView/Application", "Google/Chrome/Application")]
    for place in places:
        for f in sorted(place.glob("*/vulkan-1.dll"), reverse=True):
            try: shutil.copyfile(f, app / "vulkan-1.dll"); log.info("airplay: borrowed vulkan-1.dll from %s", place.parent.name); return True
            except OSError as e: log.warning("airplay: could not copy vulkan-1.dll: %s", e)
    log.warning("airplay: no vulkan-1.dll on this PC"); return False

class Receiver(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="airplay")
        self.stopping, self.again = threading.Event(), threading.Event()
        self.frames, self.last_frame, self.size, self.proc, self.confirmed = 0, 0.0, None, None, False
        self.failed = 0                              # times in a row it ended by itself soon after starting
        self.changed = lambda picture: None          # called with (window, width, height), or None when it ends
        self.sounding = lambda on: None              # called when the phone starts or stops sending its sound here
        try: s = json.loads(SETTINGS.read_text())
        except (OSError, ValueError): s = {}
        self.pin, self.phone = s.get("pin") or f"{secrets.randbelow(9000) + 1000}", s.get("phone")

    def usable(self): return (APP / "uxplay-windows.exe").exists()
    def findable(self): return service.installed("Bonjour Service")          # without it the iPhone never sees our name
    def allow(self, phone):
        """Tell the receiver which phone to accept, as read over USB."""
        if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", (phone or "").upper()): return
        self.confirmed = True
        if phone.upper() != self.phone:
            self.phone = phone.upper(); SETTINGS.write_text(json.dumps({"pin": self.pin, "phone": self.phone})); self.again.set()
    def disconnect(self): self.again.set()           # restarting the receiver is what ends mirroring on the phone
    def stop(self):
        self.stopping.set()
        if self.is_alive(): self.join(5)

    def run(self):
        while not self.stopping.is_set():
            if not self.phone or not self.usable() or not self.findable(): self.stopping.wait(0.5); continue
            self.again.clear()
            try: self._session()
            except Exception: log.exception("airplay"); self.stopping.wait(5)

    def _launch(self, pipe):
        set_aside_windows_11_file(); borrow_vulkan()
        for n in ("paired.txt", "receiver.pem"):                      # they used to live beside the receiver
            if (APP / n).exists() and not (DATA / n).exists(): (APP / n).replace(DATA / n)
        cfg = os.path.join(os.environ["APPDATA"], "leapbtw", "uxplay-windows"); os.makedirs(cfg, exist_ok=True)
        with open(os.path.join(cfg, "arguments.txt"), "w") as f: f.write(arguments(self.pin, self.phone))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\leapbtw\uxplay-windows") as k: winreg.SetValueEx(k, "ble_enabled", 0, winreg.REG_SZ, "false")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("GST_", "QT_"))}; env.update(GST_DEBUG="basesink:5", GST_DEBUG_NO_COLOR="1", GST_DEBUG_FILE=pipe)
        return subprocess.Popen([str(APP / "uxplay-windows.exe")], cwd=DATA, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)

    def _read(self, handle):
        """The video sink's log tells us the picture's size and every frame drawn. It comes through a named pipe because the
        receiver sends its normal output to the console, not to us, whenever our app was started from one."""
        try: _winapi.ConnectNamedPipe(handle)
        except OSError as e:
            if e.winerror != 535: _winapi.CloseHandle(handle); return       # 535: the receiver was quicker than us
        with os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY), "rb", 1 << 16) as f:
            try: self._parse(f)
            except OSError: pass                                             # the receiver went away
    def _parse(self, lines):
        for line in lines:                           # the speaker reports its blocks of sound the same way; those are not frames
            if b"rendering object" in line and b":<wasapi" not in line: self.frames += 1; self.last_frame = time.monotonic()
            elif b":<wasapi" in line:
                if b"READY to PAUSED" in line: self.sounding(True)
                elif b"PAUSED to READY" in line: self.sounding(False)
            elif b"width=(int)" in line:
                m = SIZE.search(line)
                if m: self.size = (int(m[1]), int(m[2]))

    def _fit(self, h, new):
        """Keep the hidden window at the picture's own size. Windows fixes the scale of a live copy from the size the window has
        when the copy is placed, so nobody hears about the picture before the new size is real."""
        win.tuck_away(h, *self.size) if new else win.resize(h, *self.size); end = time.monotonic() + 1
        while win.size(h) != self.size and time.monotonic() < end: time.sleep(0.01)

    def _session(self):
        pipe = rf"\\.\pipe\iphone-mirror-{os.getpid()}-{secrets.token_hex(4)}"
        reader = threading.Thread(target=self._read, args=(_winapi.CreateNamedPipe(pipe, 1, 0, 1, 1 << 16, 1 << 16, 0, 0),), daemon=True); reader.start()
        self.size, shown, p = None, None, self._launch(pipe); self.proc, began = p, time.monotonic(); job = win.end_with_us(int(p._handle))
        log.info("airplay: receiver started")
        try:
            while p.poll() is None and not self.stopping.is_set() and not self.again.is_set():
                h = shown[0] if shown and win.exists(shown[0]) else win.video_window(p.pid)
                now = (h, *self.size) if h and self.size else None
                if now and shown and win.minimized(h): win.tuck_away(h, *self.size)      # Windows stops drawing minimized windows
                if now != shown:
                    if now: self._fit(h, new=not (shown and shown[0] == h))
                    log.info("airplay: %s", f"picture {now[1]}x{now[2]}" if now else "picture ended"); shown = now; self.changed(now)
                time.sleep(0.04 if shown is None else 0.1)
            died = p.poll() is not None
        finally:
            if shown: self.changed(None)         # first of all, so USB video takes over at once
            self.sounding(False)
            if p.poll() is None: p.kill()
            p.wait(5)
            if reader.is_alive():                    # it may still be waiting for a receiver that never spoke
                try: open(pipe, "wb").close()
                except OSError: pass
            if job: win.k.CloseHandle(win.W.HANDLE(job))
        self.failed = self.failed + 1 if died and time.monotonic() - began < 10 else 0
        if died: log.warning("airplay: receiver ended by itself (%s)", p.returncode); self.stopping.wait(3)
