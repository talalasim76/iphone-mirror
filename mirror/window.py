"""The window: draws the phone, turns mouse and keyboard input into requests."""
import time
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import QPushButton, QSizePolicy, QVBoxLayout, QWidget
from . import geometry, gestures, service, win
from .skin import BEZEL, DOCK, GAP, GLYPHS, ICONS, Skin, font
HOLD_MS, SLOP = 500, 6        # press this long = long press; move further than this (window px) = drag
KEYS = {Qt.Key.Key_Backspace: "\b", Qt.Key.Key_Return: "\n", Qt.Key.Key_Enter: "\n", Qt.Key.Key_Tab: "\t"}

class Screen(QWidget):
    def __init__(self, engine):
        super().__init__()
        self.engine, self.image, self.message, self.live = engine, None, "", False
        self.air, self.picture, self.placed = None, None, None      # the Wi-Fi picture: (window, w, h), its live copy, where it was put
        self.path, self.dragging, self.held = [], False, False
        self.code, self.spots, self.blurred = "", [], None; self.finger, self.lift = lambda points: None, lambda: None      # shows the touch on screen
        self.spin = QTimer(self, interval=90); self.spin.timeout.connect(self.update)
        self.hold = QTimer(self, singleShot=True, interval=HOLD_MS); self.hold.timeout.connect(self._long_press)
        self.fix = QPushButton("Restart service", self); self.fix.hide(); self.fix.setCursor(Qt.CursorShape.PointingHandCursor); self.fix.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fix.clicked.connect(self._fix)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus); self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.setMinimumSize(100, 100)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def phone(self):
        """Phone size in points, the way round the picture is being shown."""
        a, b = self.engine.size
        wide = self.air[1] > self.air[2] if self.air else self.image.width() > self.image.height() if self.image else False
        return (b, a) if wide else (a, b)
    def rect_(self): return geometry.fit(self.width(), self.height(), *self.phone())
    def point(self, pos, clamp=False): return geometry.to_phone(pos.x(), pos.y(), self.rect_(), *self.phone(), clamp)

    def show_image(self, img): self.image = img; self.update()
    def blur(self):
        """The last picture as soft colours only: calmer behind a message, and nobody can read it while the phone is locked."""
        if not self.image: return None
        i, K, S = self.image, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation; w, h = i.width(), i.height()
        for n in (40, 9, 40, 160): i = i.scaled(max(2, round(n * w / max(w, h))), max(2, round(n * h / max(w, h))), K, S)
        return i
    def set_message(self, text, live, code=""):
        if text and not (self.message and self.blurred): self.blurred = self.blur()
        self.message, self.live, self.code = text, live, code; self.fix.setEnabled(True); self.fix.setText("Get iTunes" if code == "setup" else "Restart service"); self.fix.setVisible(bool(text) and code in ("stuck", "setup")); self.lay_fix(); self.spin.start() if text and code == "starting" else self.spin.stop(); self.place(); self.update()
    def _fix(self):
        if self.code == "setup": QDesktopServices.openUrl(QUrl(service.ITUNES))
        else: self.fix.setEnabled(False); self.engine.restart_service()
    def lay_fix(self):
        """The button under the message, sized like the message."""
        k = min(self.width(), self.height()) / 375; w, h = round(180 * k), round(44 * k); self.fix.setFont(font(15.5 * k, QFont.Weight.DemiBold))
        self.fix.setStyleSheet(f"QPushButton{{background:#0a84ff;color:white;border:none;border-radius:{h // 2}px}}QPushButton:hover{{background:#409cff}}QPushButton:pressed{{background:#0060df}}QPushButton:disabled{{background:#3a3a3c;color:#8e8e93}}")
        self.fix.setGeometry((self.width() - w) // 2, min(round(self.height() / 2 + 92 * k), self.height() - h - round(14 * k)), w, h)
    def set_air(self, air):
        """Show the receiver's window live inside this one, or stop."""
        if self.picture and (air is None or self.air is None or air[0] != self.air[0]): self.picture.close(); self.picture = None
        self.air, self.placed = air, None
        if air: self.image = None                    # a leftover USB picture must not show through
        if air and not self.picture: self.picture = win.LivePicture(int(self.window().winId()), air[0])
        self.place(); self.update()
    def place(self):
        if not self.picture: return
        d, at = self.devicePixelRatioF(), self.mapTo(self.window(), QPoint(0, 0)); x, y, w, h = self.rect_()
        spot = (round((at.x() + x) * d), round((at.y() + y) * d), max(1, round(w * d)), max(1, round(h * d)), not self.message)
        if spot == self.placed: return
        self.placed = spot; self.picture.place(*spot)
    def resizeEvent(self, e): self.update_target(); self.place(); self.lay_fix()
    def update_target(self):
        d = self.devicePixelRatioF(); self.engine.target = (max(1, round(self.width() * d)), max(1, round(self.height() * d)))

    def paintEvent(self, e):
        p = QPainter(self); p.fillRect(self.rect(), QColor("black"))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.message: self.paint_message(p)
        elif self.image: p.drawImage(QRectF(*self.rect_()), self.image)
    def paint_message(self, p):
        """A calm full-screen note: what is wrong as a title, what to do about it underneath."""
        if self.blurred: p.drawImage(QRectF(*self.rect_()), self.blurred); p.fillRect(self.rect(), QColor(0, 0, 0, 195))
        p.setRenderHint(QPainter.RenderHint.Antialiasing); c, k = QRectF(self.rect()).center(), min(self.width(), self.height()) / 375; W = min(self.width() - 56 * k, 420.0)
        title, _, hint = self.message.partition(". "); top = c.y() - 78 * k
        if self.code in ("unplugged", "locked", "error", "stuck", "setup"):
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#1c1c1e")); p.drawEllipse(QPointF(c.x(), top), 38 * k, 38 * k); p.setPen(QColor("#ff9f0a" if self.code in ("error", "stuck", "setup") else "#f2f2f7")); p.setFont(font(30 * k, family=GLYPHS))
            p.drawText(QRectF(c.x() - 40 * k, top - 40 * k, 80 * k, 80 * k), Qt.AlignmentFlag.AlignCenter, ICONS[{"unplugged": "usb", "locked": "lock"}.get(self.code, "warn")])
        else:                                                  # the iOS spinner
            step = int(time.monotonic() * 11) % 8; p.save(); p.translate(c.x(), top)
            for i in range(8): p.setPen(QPen(QColor(235, 235, 245, 60 + 170 * ((i - step) % 8) // 7), 4 * k, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(0, -9 * k), QPointF(0, -18 * k)); p.rotate(45)
            p.restore()
        flags = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap; box = QRectF(c.x() - W / 2, top + 58 * k, W, 200 * k)
        p.setFont(font(19 * k, QFont.Weight.DemiBold)); p.setPen(QColor("#f2f2f7")); used = p.boundingRect(box, flags, title); p.drawText(box, flags, title)
        if hint: p.setFont(font(14.5 * k)); p.setPen(QColor("#b8b8bf")); p.drawText(QRectF(box.x(), used.bottom() + 8 * k, W, 200 * k), flags, hint)

    # ---- mouse ----
    def mousePressEvent(self, e):
        pt = self.point(e.position())
        if e.button() != Qt.MouseButton.LeftButton or not self.live or pt is None: return
        self.start, self.path, self.dragging, self.held = e.position(), [(time.monotonic(), *pt)], False, False
        self.hold.start(); self.spots = [e.position()]; self.finger(self.spots)
    mouseDoubleClickEvent = mousePressEvent      # Qt reports a fast second click here; it is a click like any other

    def mouseMoveEvent(self, e):
        if not self.path or self.held: return
        if not self.dragging and (e.position() - self.start).manhattanLength() > SLOP: self.dragging = True; self.hold.stop()
        if self.dragging: self.path.append((time.monotonic(), *self.point(e.position(), True))); self.spots.append(e.position()); self.finger(self.spots)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.path: return
        self.hold.stop(); self.lift(); path, self.path = self.path, []
        if self.held or not self.live: return
        if self.dragging: self.engine.touch(gestures.drag(path + [(time.monotonic(), *self.point(e.position(), True))]))
        else: self.engine.touch(gestures.tap(*path[0][1:]))

    def _long_press(self):
        if self.path and not self.dragging and self.live: self.held = True; self.engine.touch(gestures.long_press(*self.path[0][1:]))

    def wheelEvent(self, e):
        pt = self.point(e.position())
        if pt is None or not self.live: return
        k = 90 / 120                              # one wheel notch moves the page 90 points
        dx, dy = e.angleDelta().x() * k, e.angleDelta().y() * k
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier and not dx: dx, dy = dy, 0
        self.engine.send("scroll", *pt, dx, dy)

    # ---- keyboard ----
    def event(self, e):
        if e.type() == e.Type.KeyPress and e.key() == Qt.Key.Key_Tab: self.keyPressEvent(e); return True
        return super().event(e)
    def keyPressEvent(self, e):
        text = KEYS.get(e.key()) or e.text()
        ctrl_only = e.modifiers() & Qt.KeyboardModifier.ControlModifier and not e.modifiers() & Qt.KeyboardModifier.AltModifier   # AltGr = Ctrl+Alt
        if self.live and text and not ctrl_only and (text in "\b\n\t" or text.isprintable()): self.engine.send("keys", text)
        else: e.ignore()
    def inputMethodEvent(self, e):
        if self.live and e.commitString(): self.engine.send("keys", e.commitString())
        e.accept()

class Window(QWidget):
    """Only the phone's screen. Everything around it is drawn by the skin, a second window that follows this one."""
    def __init__(self, engine):
        F = Qt.WindowType; super().__init__(None, F.Window | F.FramelessWindowHint | F.WindowSystemMenuHint | F.WindowMinimizeButtonHint)
        self.engine = engine; self.setWindowTitle("iPhone Mirror"); self.setStyleSheet("background:black")
        self.screen_ = Screen(engine); box = QVBoxLayout(self); box.setContentsMargins(0, 0, 0, 0); box.addWidget(self.screen_); self.setMinimumSize(120, 120); self.resize(375, 812)
        self.wide, self.scale_, self.before, self.base, self.text_, self.seen, self.state = False, 1.0, 0.7, "", "", 0, ("", "")
        self.skin = k = Skin(self); self.home, self.apps, self.wifi = k.home, k.apps, k.wifi
        self.screen_.finger, self.screen_.lift = k.finger, k.lift
        for b, kind, key in ((self.home, "home", "Ctrl+H"), (self.apps, "switcher", "Ctrl+Up"), (k.rotate, "rotate", "Ctrl+R")):
            b.clicked.connect(lambda _=False, kind=kind: engine.send(kind)); QShortcut(QKeySequence(key), self, activated=b.click)
        self.wifi.setVisible(bool(engine.receiver and engine.receiver.usable())); self.wifi.clicked.connect(self.on_wifi)
        k.pin.clicked.connect(self.on_pin); k.min.clicked.connect(self.showMinimized); k.close_.clicked.connect(self.close)
        for key, f in (("Ctrl+=", 1.1), ("Ctrl++", 1.1), ("Ctrl+-", 1 / 1.1)): QShortcut(QKeySequence(key), self, activated=lambda f=f: self.rescale(self.scale_ * f))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.toggle_size)
        engine.state.connect(self.on_state); engine.frame.connect(self.on_frame); engine.notice.connect(self.on_notice); engine.air.connect(self.on_air); engine.sound.connect(lambda here: self.skin.show_sound())
        self.clear = QTimer(self, singleShot=True); self.clear.timeout.connect(self.settle)
        self.tick = QTimer(self, interval=1000); self.tick.timeout.connect(self.on_tick); self.tick.start()
        self.on_state("starting", "Looking for your iPhone…")

    # ---- size and place: always the phone's own shape ----
    def notch_side(self): return (90 if self.engine.turn == 90 else 270) if self.width() > self.height() else 0
    def room(self): return self.screen().availableGeometry().adjusted(4, 4, -4, -4)
    def max_scale(self):
        (w, h), r, bar = self.screen_.phone(), self.room(), GAP + DOCK; a, b = (0, bar) if w > h else (bar, 0)
        return min((r.width() - a) / (w + 2 * BEZEL), (r.height() - b) / (h + 2 * BEZEL))
    def rescale(self, scale, anchor=None, side=(False, False)):
        """anchor: the corner that stays put, and which side of the picture it is on (right, bottom). None keeps the middle."""
        self.scale_ = s = max(0.45, min(scale, self.max_scale())); w, h = (round(n * s) for n in self.screen_.phone())
        if anchor: x, y = anchor.x() - w * side[0], anchor.y() - h * side[1]
        else: c = self.geometry().center(); x, y = self.keep_visible(c.x() - w // 2, c.y() - h // 2, w, h)
        self.setGeometry(x, y, w, h)
    def keep_visible(self, x, y, w, h):
        r, b, bar = self.room(), round(BEZEL * self.scale_), GAP + DOCK; right, low = (0, bar) if w > h else (bar, 0)
        return max(r.left() + b, min(x, r.right() + 1 - b - right - w)), max(r.top() + b, min(y, r.bottom() + 1 - b - low - h))
    def fit_to_monitor(self): c = self.screen().availableGeometry().center(); self.move(c - self.rect().center()); self.rescale(1.0)
    def toggle_size(self):
        big = self.max_scale()
        if self.scale_ < big * .98: self.before = self.scale_; self.rescale(big)
        else: self.rescale(min(self.before, big * .75))
    def restore(self, store):
        """Come back where the user left it, if that place still exists."""
        self.fit_to_monitor()
        try: x, y, s = int(store.value("x")), int(store.value("y")), float(store.value("scale"))
        except (TypeError, ValueError): return
        if QGuiApplication.screenAt(QPoint(x, y)): self.move(x - self.width() // 2, y - self.height() // 2); self.rescale(s)
    def remember(self, store): c = self.geometry().center(); store.setValue("x", c.x()); store.setValue("y", c.y()); store.setValue("scale", self.scale_)
    def on_pin(self): on = self.skin.pin.isChecked(); win.on_top(on, int(self.winId()), int(self.skin.winId())); self.skin.pin.setText(ICONS["pinned" if on else "pin"])
    def moveEvent(self, e): self.skin.follow()
    def resizeEvent(self, e): super().resizeEvent(e); self.skin.follow()
    def showEvent(self, e): self.skin.follow(); self.skin.show()
    def closeEvent(self, e): self.skin.hide(); super().closeEvent(e)

    # ---- what is going on ----
    def on_state(self, code, text):
        self.base = text; live = code == "connected"; self.home.setEnabled(live); self.apps.setEnabled(live); self.skin.rotate.setEnabled(live)
        self.state = (code, text); self.cover(); self.wifi_button(); self.show_rate(self.skin.fps if live else "", self.skin.source if live else "")
        if not self.clear.isActive(): self.settle()
    def cover(self):
        """Without control, a Wi-Fi picture is still worth seeing, so the text goes into a small message. A locked phone shows nothing useful."""
        code, text = self.state; live = code == "connected"
        self.screen_.set_message("" if live or (self.screen_.air and code != "locked") else text, live, code)
    def message(self): return self.text_                      # what the small message says, or would say
    def on_notice(self, text, seconds=3.5): self.text_ = text; self.skin.set_toast(text); self.clear.start(round(seconds * 1000))
    def settle(self):
        """Passing messages go away. A lasting one stays only if the screen itself isn't already saying it."""
        self.clear.stop(); self.text_ = self.base; self.skin.set_toast("" if self.state[0] == "connected" or self.screen_.message else self.base)
    def wifi_button(self):
        on = self.screen_.air is not None; self.wifi.setChecked(on); self.wifi.setEnabled(on or self.state[0] == "connected")
        self.wifi.setToolTip("Wi-Fi video is on. Click to use the cable's slower picture" if on else f"Smoother picture over Wi-Fi\nIf the iPhone asks for a password, type {self.engine.receiver.pin}" if self.engine.receiver else "")
    def on_wifi(self):
        self.wifi_button()                                    # the light follows the picture, not the click
        if self.screen_.air: self.engine.receiver.disconnect()
        else: self.on_notice("Turning on Screen Mirroring…", 12); self.engine.send("wifi")
    def sound_here(self): return bool(self.screen_.air or self.engine.sound_here)
    def on_sound(self):
        """During USB video only the sound moves. During Wi-Fi video iOS ties the two together: it ends that video as soon as the
        iPhone's own speaker is chosen, so the picture has to go back to USB."""
        if not self.wifi.isVisibleTo(self.skin): self.on_notice("Sound can only play on the iPhone: the Wi-Fi receiver isn't set up"); return
        if self.screen_.air: self.engine.receiver.disconnect(); self.on_notice("Sound on your iPhone. The picture now comes through the cable", 5)
        else: here = not self.sound_here(); self.on_notice("Moving the sound to this PC…" if here else "Moving the sound to your iPhone…", 12); self.engine.send("sound", here)
    def sound_tip(self):
        if self.screen_.air: return "Sound plays on this PC. Click to play it on the iPhone (the picture goes back to USB)"
        return "Sound plays on this PC. Click to play it on the iPhone" if self.sound_here() else "Sound plays on the iPhone. Click to play it on this PC"
    def on_air(self, picture):
        self.seen = self.engine.shown(); self.screen_.set_air(picture); self.cover(); self.wifi_button(); self.skin.show_sound()
        if picture: self.settle(); self.turn(picture[1] > picture[2])
        elif not self.clear.isActive(): self.settle()
    def on_frame(self, img):
        if self.screen_.air: return                  # a last USB picture arriving late
        self.screen_.show_image(img); self.turn(img.width() > img.height())
    def turn(self, wide):
        if wide != self.wide: self.wide = wide; self.rescale(self.scale_)      # phone turned: turn with it
        self.skin.follow()                                                     # the notch may have changed sides
    def show_rate(self, fps, source): self.skin.set_status(self.state[0], fps, source)
    def on_tick(self):
        n, air, live = self.engine.shown(), self.screen_.air, self.screen_.live; new = max(0, n - self.seen); self.seen = n
        self.show_rate((f"{new} fps" if new or not air else "still") if air or live else "", "Wi-Fi" if air else "USB" if live else ""); self.skin.follow()
        self.screen_.place(); self.screen_.update_target()             # picks up a move to a monitor with other scaling
        if live and not air and time.monotonic() - self.engine.last_frame > 4: self.on_notice("Waiting for video…")
