"""Background work: keeps the phone connected, receives video, sends touches. The window only listens to signals."""
import http.client, logging, queue, threading, time
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QSize, Qt, Signal
from PySide6.QtGui import QImageReader, QTransform
from . import gestures, service, usbmux
from .airplay import NAME
from .helper import Helper, HelperError, ServiceStuck
from .mjpeg import MjpegParser
from .wda import VIDEO_PORT, Wda, WdaError
log = logging.getLogger("mirror")
LINK_ERRORS = (OSError, http.client.HTTPException, ValueError)
PLAYER_CORNER = 58      # from the middle of Control Center's player to its speaker button, in points
NUDGE = 9.0      # connecting normally takes about 6 s
STALE = 3.0      # seconds after which a queued touch is dropped: the screen it was aimed at has moved on

class Engine(QObject):
    state = Signal(str, str)      # code, text for people
    frame = Signal(object)        # QImage, already upright
    notice = Signal(str, float)   # passing message, and for how many seconds
    air = Signal(object)          # (window, width, height) of the Wi-Fi picture, or None

    sound = Signal(bool)          # True: the phone's sound plays on this PC

    def __init__(self, helper=None, receiver=None):
        super().__init__()
        self.helper = helper or Helper()
        self.q, self.stopping = queue.Queue(), threading.Event()
        self.dev, self.size, self.turn, self.wda = None, (375, 812), 0, None
        self.target = None                 # wanted picture size in real pixels (w, h), set by the window
        self.frames, self.last_frame, self.code = 0, 0.0, ""
        self.receiver, self.wifi = receiver, False       # wifi: the AirPlay picture is showing, so USB video rests
        self.leave_menu, self.nudges = 0.0, []           # until when to close the menu by itself; when to tap a stuck menu again
        self.sound_here = False
        self.repair, self.repaired = threading.Event(), False      # restart Apple's service, please; and: that was done, the phone isn't back yet
        if receiver: receiver.changed, receiver.sounding = self._wifi_changed, self._sound_changed
        self.busy = threading.Event()      # a touch is being carried out right now
        self.threads = [threading.Thread(target=f, daemon=True, name=f.__name__) for f in (self._control, self._video)]

    def start(self):
        for t in self.threads: t.start()
        if self.receiver: self.receiver.start()
    def stop(self):
        self.stopping.set(); self.q.put(None)
        if self.receiver: self.receiver.stop()
        for t in self.threads: t.join(6)
        self.helper.stop()
    def landscape(self): return self.turn in (90, 270)

    def _wifi_changed(self, picture):
        self.wifi = picture is not None
        if not self.wifi: self.last_frame = time.monotonic()      # give USB video a moment before calling it late
        self.air.emit(picture)
        if self.wifi and time.monotonic() < self.leave_menu: self.leave_menu = 0.0; self.send("close_menu")
    def _sound_changed(self, here):
        if here != self.sound_here: self.sound_here = here; self.sound.emit(here)
    def say(self, text, seconds=3.5): self.notice.emit(text, seconds)
    def shown(self): return self.receiver.frames if self.wifi else self.frames

    # ---- requests from the window ----
    def send(self, kind, *args): self.q.put((time.monotonic(), kind, args))
    def touch(self, steps): self.send("touch", steps)

    # ---- connection and control ----
    def restart_service(self): self.repair.set()
    def _restart_service(self):
        self._set("starting", "Restarting Apple's USB service. Click Yes when Windows asks. This can take 2 minutes")
        self.helper.stop(); result = service.restart(self.stopping); self.repair.clear(); self.repaired = result == service.DONE
        if result == service.DECLINED: self.say("Not restarted: Windows didn't get permission", 6)
        elif result != service.DONE and not self.stopping.is_set(): self.say("The service didn't restart. Restart the PC instead", 10)

    def _set(self, code, text):
        if (code, text) != self.code:
            self.code = (code, text); log.info("state: %s", code); self.state.emit(code, text)

    def _control(self):
        connected_before = False
        while not self.stopping.is_set():
            w = None
            if self.repair.is_set(): self._restart_service(); continue
            try:
                dev = usbmux.usb_device_id()
                self.helper.ensure(dev, self.stopping, lambda s: self._set("starting", s))
                if self.stopping.is_set(): break
                w = self.wda = Wda(dev); w.open_session(); self.size, self.dev = w.size, dev
                self._clear(); self._poll(w); connected_before, self.repaired = True, False
                if self.receiver and not self.receiver.confirmed: threading.Thread(target=self._confirm_phone, daemon=True).start()
                self._serve(w)
            except ServiceStuck as e: self._set("stuck", str(e)); self._leave_alone(dev)
            except HelperError as e: self._set("error", str(e)); self.stopping.wait(3)
            except LINK_ERRORS + (WdaError,) as e:
                log.warning("link: %s: %s", type(e).__name__, e)
                try: usbmux.usb_device_id(); self._set("starting", "Reconnecting to the iPhone…")
                except ConnectionRefusedError if not service.installed() else (): self._set("setup", "This PC needs Apple's USB driver. It comes with iTunes, which is free")
                except ConnectionRefusedError: self._set("stuck", "Apple's USB service isn't running on this PC. Restart it here, or restart the PC")
                except OSError: self._set("unplugged", "Apple's USB service is running again. Unplug the iPhone, wait 10 seconds and plug it back in" if self.repaired else "iPhone unplugged. Reconnect the cable" if connected_before else "Connect your iPhone with the USB cable and unlock it")
                self.stopping.wait(1)
            except Exception: log.exception("unexpected"); self._set("error", "Something went wrong; retrying (details in logs/mirror.log)"); self.stopping.wait(3)
            finally:
                self.dev = None
                if w: w.close()

    def _leave_alone(self, dev, seconds=30):
        """Don't touch a stuck connection. Plugging in again gives the phone a new entry, so carry on as soon as that changes."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not self.stopping.wait(1):
            if self.repair.is_set(): return
            try:
                if usbmux.usb_device_id() != dev: return
            except OSError: return

    def _confirm_phone(self):
        for _ in range(3):
            self.receiver.allow(self.helper.airplay_id())
            if self.receiver.confirmed or self.stopping.wait(3): return
        log.warning("airplay: could not read which iPhone to allow, so Wi-Fi video stays off")

    def _clear(self):
        while not self.q.empty(): self.q.get_nowait()

    def _poll(self, w):
        if w.locked(): self._set("locked", "iPhone is locked. Unlock it to carry on")
        else:
            self.turn = w.turn()
            self._set("connected", "Connected by USB")

    def _next(self, first):
        """Merge what piled up behind a slow touch: typed text and wheel turns become one request."""
        t, kind, args = first
        while kind in ("keys", "scroll"):
            try: nxt = self.q.get_nowait()
            except queue.Empty: break
            if nxt is None or nxt[1] != kind:
                self.q.queue.appendleft(nxt); break
            args = (args[0] + nxt[2][0],) if kind == "keys" else (nxt[2][0], nxt[2][1], args[2] + nxt[2][2], args[3] + nxt[2][3])
            t = nxt[0]
        return t, kind, args

    def _serve(self, w):
        last_poll = time.monotonic()
        while not self.stopping.is_set():
            try: item = self.q.get(timeout=0.5)
            except queue.Empty: item = None
            if item is None or time.monotonic() - last_poll > 2:
                self._poll(w); last_poll = time.monotonic()
            if item is None: self._nudge(w); continue
            self.nudges = []                         # someone is using the phone: hands off the menu
            t, kind, args = self._next(item)
            if time.monotonic() - t > STALE and kind != "keys":
                self.say("Skipped an old click: the phone was still busy"); continue
            self.busy.set()
            try:
                W, H = self.size[::-1] if self.landscape() else self.size
                if kind == "touch": w.touch(*args)
                elif kind == "scroll": w.touch(gestures.scroll(*args, W, H))
                elif kind == "keys": w.keys(*args)
                elif kind == "home": w.home()
                elif kind == "close_menu": self._close_menu(w)
                elif kind == "volume": w.volume(*args)
                elif kind == "rotate": self._rotate(w)
                elif kind == "wifi": self._start_wifi(w)
                elif kind == "sound": self._move_sound(w, *args)
                elif kind == "switcher": w.touch(gestures.app_switcher(W, H))
            except WdaError as e:
                log.warning("%s refused: %s", kind, "(typing)" if kind == "keys" else e)
                self.say("Click a text box on the phone first, then type" if kind == "keys" else "The iPhone refused that action")
            finally: self.busy.clear()

    def _rotate(self, w):
        """Turn the phone's screen: sideways if it is upright, otherwise upright. The app in front decides whether it goes along."""
        before = w.turn(); want = 270 if before in (0, 180) else 0; w.rotate(want); end = time.monotonic() + 3
        while time.monotonic() < end and not self.stopping.wait(0.25):
            if w.turn() == want: self._poll(w); return
        w.rotate(before)                                # or the next app would open turned
        self.say("This app only works upright" if want else "This app only works sideways", 5)

    def _start_wifi(self, w):
        """Turn on Screen Mirroring the way a finger would: Control Center, Screen Mirroring, our name."""
        if self.landscape(): self.say("Turn the iPhone upright first, then try again"); return
        if not self.receiver.findable(): self.say("Wi-Fi video needs Apple's Bonjour on this PC. The guide shows where to get it", 10); return
        if self.receiver.failed > 1: self.say("The Wi-Fi receiver can't start on this PC. USB video still works", 10); return
        for fresh in (True, False):
            w.touch(gestures.control_center(*self.size)); spots = self._look(w, "Screen Mirroring", 4)
            if spots: w.touch(gestures.tap(*spots[0])); entry = self._look(w, NAME, 3, "BEGINSWITH")
            if spots and entry: break
            if fresh and self._close_alert(w): continue
            if spots: entry = self._look(w, NAME, 5, "BEGINSWITH")
            if spots and entry: break
            self.say(f"The iPhone can't see {NAME}. Put it on the same Wi-Fi as this PC" if spots else f"On the iPhone: Control Center > Screen Mirroring > {NAME}", 10); self._close_menu(w); return
        w.touch(gestures.tap(*entry[0])); self.say(f"If the iPhone asks for a password, type {self.receiver.pin}", 60)
        self.leave_menu = time.monotonic() + 60          # close Control Center once the picture arrives; control stays usable meanwhile
        self.nudges = [time.monotonic() + NUDGE, time.monotonic() + 2.2 * NUDGE]
    def _move_sound(self, w, here):
        """Choose the speaker the way a finger would: Control Center, the button in the corner of its player, then the name.
        During USB video the phone can send us just its sound; whatever is playing carries on."""
        if self.landscape(): self.say("Turn the iPhone upright first, then try again"); return
        w.touch(gestures.control_center(*self.size)); player = self._look(w, "Media Controls", 4, "==")
        if player: x, y = player[0]; w.touch(gestures.tap(x + PLAYER_CORNER, y - PLAYER_CORNER)); entry = self._look(w, NAME if here else "iPhone", 5, "==")
        if player and entry:
            w.touch(gestures.tap(*max(entry, key=lambda p: p[1]))); self.stopping.wait(0.6); self._sound_changed(here)
            self.say("Sound now plays on this PC" if here else "Sound now plays on your iPhone")
        else: self.say(f"The iPhone can't see {NAME}. Put it on the same Wi-Fi as this PC" if player and here else "Couldn't open the iPhone's speaker list. Try again", 8)
        self._close_menu(w)
    def _close_menu(self, w):
        """The first press closes the Screen Mirroring list, the second Control Center. A press too many would leave
        the app the user is in, so stop as soon as an app is in front again."""
        for _ in range(2):
            if not w.menu_or_home(): return
            w.close_menu(); self.stopping.wait(0.7)
    def _nudge(self, w):
        """Now and then the iPhone fails to connect, silently or with an alert. Try again for the user, twice at most."""
        if self.wifi: self.nudges = []
        if not self.nudges or time.monotonic() < self.nudges[0]: return
        left = len(self.nudges) - 1; self.nudges.pop(0)
        if self._look(w, "assword", 0.5): self.nudges = []; return          # it is waiting for the code, not stuck
        if self._close_alert(w): log.info("wifi button: starting over"); self._start_wifi(w); self.nudges = self.nudges[:left]; return
        entry = self._look(w, NAME, 0.5, "BEGINSWITH")
        if entry and not self.wifi: log.info("wifi button: trying again"); w.touch(gestures.tap(*entry[0]))
    def _close_alert(self, w):
        """"Unable to connect" stays up, on top of everything, until someone taps OK."""
        ok = self._look(w, "Unable to connect", 0.5) and self._look(w, "OK", 0.5, "==")
        if ok: w.touch(gestures.tap(*ok[0])); self.stopping.wait(0.8)
        return bool(ok)
    def _look(self, w, text, seconds, how="CONTAINS"):
        w.settings(snapshotMaxDepth=60)              # deep enough to see buttons, but it makes every touch slow, so only for looking
        try:
            end = time.monotonic() + seconds
            while time.monotonic() < end and not self.stopping.wait(0.3):
                spots = w.find(text, how)
                if spots: return spots
            return []
        finally: w.settings(snapshotMaxDepth=1)

    # ---- video ----
    def _video(self):
        while not self.stopping.is_set():
            dev = self.dev
            if dev is None or self.wifi: self.stopping.wait(0.1); continue
            try:
                with usbmux.connect(VIDEO_PORT, dev) as s:
                    s.settimeout(4); s.sendall(b"GET / HTTP/1.1\r\nHost: iphone\r\n\r\n"); p = MjpegParser()
                    while not self.stopping.is_set() and self.dev == dev and not self.wifi:
                        data = s.recv(1 << 20)
                        if not data: raise ConnectionError("video ended")
                        jpeg = p.feed(data)
                        if jpeg: self._show(jpeg)
            except LINK_ERRORS as e: log.warning("video: %s: %s", type(e).__name__, e); self.stopping.wait(0.5)

    def _show(self, jpeg):
        buf = QBuffer(); buf.setData(QByteArray(jpeg)); buf.open(QIODevice.OpenModeFlag.ReadOnly)
        r = QImageReader(buf, b"jpeg"); size = r.size(); turn = self.turn
        if self.target and size.isValid():
            want = QSize(*(self.target[::-1] if turn in (90, 270) else self.target))
            fitted = size.scaled(want, Qt.AspectRatioMode.KeepAspectRatio)
            if fitted.width() < size.width(): r.setScaledSize(fitted)
        img = r.read()
        if img.isNull(): return
        if turn: img = img.transformed(QTransform().rotate(turn))
        self.frames += 1; self.last_frame = time.monotonic(); self.frame.emit(img)
