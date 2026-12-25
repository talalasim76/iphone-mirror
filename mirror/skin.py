"""What the phone looks like on the desktop: an iPhone X body, a small control bar beside it, and messages on its screen.

It is a see-through window that always sits on top of the picture window, because Windows draws the live Wi-Fi picture as a plain
rectangle above anything the picture window paints. All sizes are in phone points and scale with the window."""
import ctypes, ctypes.wintypes, time
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QCursor, QFont, QFontMetrics, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QToolButton, QWidget
BEZEL, CORNER, NOTCH_W, NOTCH_H = 25, 39, 209, 30       # iPhone X: border, screen corner radius, notch
EDGE, GAP, DOCK, BAR_LONG = 14, 10, 54, 386              # window pixels: room for the shadow, space to the bar, bar width and length
GLYPHS = "Segoe MDL2 Assets"
ICONS = {"home": "\uE80F", "apps": "\uE7C4", "rotate": "\uE7AD", "wifi": "\uE701", "usb": "\uE88E", "pin": "\uE718", "pinned": "\uE77A", "min": "\uE921", "close": "\uE8BB", "lock": "\uE72E", "pc": "\uE7F8", "phone": "\uE8EA", "warn": "\uE7BA"}
STATUS = {"connected": "#30d158", "locked": "#ffd60a", "starting": "#ffd60a", "unplugged": "#ff453a", "error": "#ff453a", "stuck": "#ff453a", "setup": "#ff453a"}      # iOS system colours
WORDS = {"starting": "starting", "unplugged": "no cable", "locked": "locked", "error": "problem", "stuck": "problem", "setup": "problem"}
BAR = """QToolButton{color:#f2f2f7;background:transparent;border:none;border-radius:10px}
QToolButton:hover{background:#3a3a3c} QToolButton:pressed{background:#545458} QToolButton:disabled{color:#5a5a5e}
QToolButton:checked{background:#0a84ff;color:white} QToolButton:checked:hover{background:#3b9cff}
QToolButton#close:hover{background:#ff453a}
QToolTip{color:#f2f2f7;background:#2c2c2e;border:1px solid #48484a;padding:4px}"""

def font(px, weight=QFont.Weight.Normal, family="Segoe UI"): f = QFont(family); f.setPixelSize(max(1, round(px))); f.setWeight(weight); return f
def rounded(r, radius): p = QPainterPath(); p.addRoundedRect(QRectF(r), radius, radius); return p

def notch(s, w):
    """The notch hanging from the top edge of a screen w wide, with the small outward curves where it meets the edge."""
    a, b, h, o, r = (w - NOTCH_W * s) / 2, (w + NOTCH_W * s) / 2, NOTCH_H * s, 6 * s, 20 * s
    p = QPainterPath(QPointF(a - o, -1)); p.lineTo(a - o, 0); p.quadTo(a, 0, a, o); p.lineTo(a, h - r)
    p.cubicTo(a, h - r * .45, a + r * .45, h, a + r, h); p.lineTo(b - r, h); p.cubicTo(b - r * .45, h, b, h - r * .45, b, h - r)
    p.lineTo(b, o); p.quadTo(b, 0, b + o, 0); p.lineTo(b + o, -1); p.closeSubpath(); return p

SOUND = 2; SIDE = {SOUND: (104, 30), 1: (163, 58), -1: (235, 58)}      # left edge: sound switch (the real phone's ringer switch), volume up, down: start and length in points
def upright(hole, turn):
    """From an upright phone with its screen at 0,0 to where the phone is drawn. Also returns the screen's short and long side."""
    w, h = sorted((hole.width(), hole.height())); c = QRectF(hole).center(); t = QTransform().translate(c.x(), c.y())
    if hole.width() > hole.height(): t.rotate(90 if turn == 90 else -90)
    return t.translate(-w / 2, -h / 2), w, h

def draw_body(p, hole, turn):
    """hole: where the screen is. turn: 0 upright, 90 notch on the right, 270 notch on the left."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing); t, w, h = upright(hole, turn); s = w / 375
    p.save(); p.setTransform(t, True)                      # from here on the phone is upright, screen at 0,0
    b, band = BEZEL * s, max(2.0, 3.4 * s); outer = QRectF(-b, -b, w + 2 * b, h + 2 * b); radius = (CORNER + BEZEL) * s
    p.setPen(Qt.PenStyle.NoPen); cut = rounded(QRectF(0, 0, w, h), CORNER * s)      # nothing may cover the screen, not even the shadow
    for i in range(EDGE - 2, 0, -1): p.setBrush(QColor(0, 0, 0, 2 if i > 7 else 4 if i > 3 else 9)); p.drawPath(rounded(outer.adjusted(-i, -i, i, i), radius + i).subtracted(cut))
    steel = QLinearGradient(-b - 3 * s, 0, w + b + 3 * s, 0)
    for at, c in ((0, "#2b2b2e"), (.5, "#77777c"), (1, "#2b2b2e")): steel.setColorAt(at, QColor(c))
    out = 2.6 * s                                          # silence switch, volume up, volume down; side button
    y, n = SIDE[SOUND]; p.setBrush(QColor("#161618")); p.drawRoundedRect(QRectF(-b - 1.5 * s, (y - 3) * s, 4 * s, (n + 6) * s), s, s)      # the slot the ringer switch sits in
    for x, y, n in (*((-b - out, *at) for at in SIDE.values()), (w + b - 4 * s, 178, 96)):
        g = QLinearGradient(0, y * s, 0, (y + n) * s); g.setColorAt(0, QColor("#6e6e73")); g.setColorAt(.12, QColor("#a5a5aa")); g.setColorAt(.88, QColor("#8a8a8f")); g.setColorAt(1, QColor("#4a4a4d"))
        p.setBrush(g); p.drawRoundedRect(QRectF(x, y * s, out + 4 * s, n * s), 1.4 * s, 1.4 * s)
    ring = QConicalGradient(outer.center(), 60)            # polished steel: light and dark alternate around the edge
    for at, c in ((0, "#d9d9de"), (.12, "#8b8b90"), (.27, "#c9c9ce"), (.42, "#6f6f74"), (.55, "#d2d2d7"), (.68, "#87878c"), (.83, "#c2c2c7"), (1, "#d9d9de")): ring.setColorAt(at, QColor(c))
    p.setBrush(QBrush(ring)); p.drawPath(rounded(outer, radius).subtracted(cut))
    p.setBrush(QColor("#050506")); p.drawPath(rounded(outer.adjusted(band, band, -band, -band), radius - band).subtracted(cut))
    p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 26), max(.8, s))); e = band + .6; p.drawPath(rounded(outer.adjusted(e, e, -e, -e), radius - e))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#050506")); p.drawPath(notch(s, w))
    p.setBrush(QColor("#1d1d20")); p.drawRoundedRect(QRectF(w / 2 - 25 * s, 7.5 * s, 50 * s, 5.4 * s), 2.7 * s, 2.7 * s)      # speaker
    c = QPointF(w / 2 + 48 * s, 10.5 * s); p.setBrush(QColor("#15171f")); p.drawEllipse(c, 5.2 * s, 5.2 * s); p.setBrush(QColor("#25304f")); p.drawEllipse(c, 2.4 * s, 2.4 * s)      # camera
    p.restore()

def app_icon():
    icon = QIcon()
    for n in (16, 32, 48, 256):
        m = QPixmap(n, n); m.fill(Qt.GlobalColor.transparent); p = QPainter(m); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        h = n * .94; w = h * .54; x, y, b = (n - w) / 2, (n - h) / 2, max(1, n * .045)
        p.setBrush(QColor("#c9c9ce")); p.drawPath(rounded(QRectF(x, y, w, h), w * .24)); g = QLinearGradient(0, y, n, h); g.setColorAt(0, QColor("#5e5ce6")); g.setColorAt(1, QColor("#0a84ff"))
        p.setBrush(QColor("#050506")); p.drawPath(rounded(QRectF(x + b * .5, y + b * .5, w - b, h - b), w * .21)); p.setBrush(g); p.drawPath(rounded(QRectF(x + b * 1.5, y + b * 1.5, w - 3 * b, h - 3 * b), w * .16))
        p.setBrush(QColor("#050506")); p.drawPath(rounded(QRectF(n / 2 - w * .24, y, w * .48, b * 3), b)); p.end(); icon.addPixmap(m)
    return icon

class Skin(QWidget):
    def __init__(self, window):
        F = Qt.WindowType; super().__init__(window, F.Tool | F.FramelessWindowHint | F.NoDropShadowWindowHint | F.WindowDoesNotAcceptFocus)
        self.w, self.body, self.look = window, None, None
        A = Qt.WidgetAttribute
        for a in (A.WA_TranslucentBackground, A.WA_ShowWithoutActivating, A.WA_AlwaysShowToolTips): self.setAttribute(a)
        self.setMouseTracking(True); self.setStyleSheet(BAR)
        self.code, self.fps, self.source, self.toast, self.grab_ = "", "", "", "", None
        self.over, self.pressed = 0, 0                     # edge button under the mouse, and held down (a key of SIDE)
        self.again = QTimer(self); self.again.timeout.connect(self._hold)
        self.watch = QTimer(self, interval=120); self.watch.timeout.connect(self._still_over)
        self.trail, self.faded = [], 0.0                   # the finger being shown, and when it was lifted
        self.fade = QTimer(self, interval=16); self.fade.timeout.connect(self._fade)
        self.home, self.apps, self.wifi = self._button("home", "Home  (Ctrl+H)"), self._button("apps", "Open apps  (Ctrl+Up)"), self._button("wifi", "")
        self.rotate = self._button("rotate", "Turn the screen  (Ctrl+R)")
        self.pin, self.min, self.close_ = self._button("pin", "Keep on top of other windows"), self._button("min", "Minimise", 10), self._button("close", "Close", 10)
        self.wifi.setCheckable(True); self.pin.setCheckable(True); self.close_.setObjectName("close")
    def _button(self, icon, tip, px=16):
        b = QToolButton(self); b.setText(ICONS[icon]); b.setFont(font(px, family=GLYPHS)); b.setToolTip(tip); b.setAccessibleName(tip); b.setFixedSize(40, 40)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus); b.setCursor(Qt.CursorShape.ArrowCursor); return b

    # ---- where things are ----
    def scale(self): return min(self.w.width(), self.w.height()) / 375
    def flat(self): return self.w.width() > self.w.height()          # phone on its side: the bar goes underneath
    def margins(self):
        b = round(BEZEL * self.scale()) + EDGE; bar = GAP + DOCK; return (b, b, b, b + bar) if self.flat() else (b, b, b + bar, b)
    def hole(self): l, t, _, _ = self.margins(); return QRect(l, t, self.w.width(), self.w.height())
    def shell(self): b = round(BEZEL * self.scale()); return self.hole().adjusted(-b, -b, b, b)
    def bar(self):
        s = self.shell()
        if self.flat(): return QRect(s.center().x() - BAR_LONG // 2, s.bottom() + 1 + GAP, BAR_LONG, DOCK)
        return QRect(s.right() + 1 + GAP, s.top() + max(0, (s.height() - BAR_LONG) // 2), DOCK, BAR_LONG)
    def follow(self):
        """Go where the picture window is."""
        l, t, r, b = self.margins(); g = QRect(self.w.x() - l, self.w.y() - t, self.w.width() + l + r, self.w.height() + t + b)
        if g != self.geometry(): self.setGeometry(g)
        look = (g.size(), self.w.notch_side(), self.devicePixelRatioF())
        if look != self.look: self.look, self.body = look, None; self._lay_out(); self.update()
    def _lay_out(self):
        r, at, side = self.bar(), 58, (DOCK - 40) // 2
        for b in (self.home, self.apps, self.rotate, self.wifi, self.pin, self.min, self.close_):
            if b is self.pin: at += 14
            b.move(r.x() + at, r.y() + side) if self.flat() else b.move(r.x() + side, r.y() + at); at += 44

    # ---- buttons on the phone's edge: thin strips, with a hand-sized area around them ----
    def side_area(self, which):
        """Reaches from just outside the phone (short of the control bar) across most of its border."""
        t, _, _ = upright(self.hole(), self.w.notch_side()); s, b, (y, n) = self.scale(), BEZEL * self.scale(), SIDE[which]
        if which == SOUND and self.over == SOUND: return self.choices()[0]
        return t.mapRect(QRectF(-b - GAP + 1, (y - 6) * s, GAP - 1 + b * .9, (n + 12) * s))
    def choices(self):
        """What opens over the sound switch while it is pointed at: the whole pill, its PC half and its iPhone half. It covers the
        switch, and ends just short of the volume buttons."""
        t, _, _ = upright(self.hole(), self.w.notch_side()); s = self.scale(); d = BEZEL * s + EDGE - 4; n = max(2 * d, 60 * s); y = (SIDE[1][0] - 7) * s - n
        return tuple(t.mapRect(QRectF(-d - 1, y + at, d, long)) for at, long in ((0, n), (0, n / 2), (n / 2, n / 2)))
    def side_at(self, pos): return next((v for v in SIDE if (self.w.screen_.live or v == SOUND and self.w.screen_.air) and self.side_area(v).contains(QPointF(pos))), 0)
    def set_side_look(self, over, pressed):
        if (over, pressed) == (self.over, self.pressed): return
        self.over, self.pressed = over, pressed; self.watch.start() if over else self.watch.stop()
        for a in (self.choices()[0], self.side_area(1), self.side_area(-1)): self.update(a.toAlignedRect().adjusted(-2, -2, 2, 2))
    def _still_over(self):
        """Windows doesn't always say when the mouse leaves, so a lit button checks for itself."""
        if not self.pressed and self.side_at(self.mapFromGlobal(QCursor.pos())) != self.over: self.set_side_look(0, 0)
    def press_side(self, which):
        self.set_side_look(which, which)
        if which == SOUND: self.w.on_sound()
        else: self.w.engine.send("volume", which); self.again.start(450)
    def show_sound(self): self.update(self.choices()[0].toAlignedRect())
    def _hold(self):
        """Held down: keep stepping, but only as fast as the phone keeps up, so it stops the moment you let go."""
        self.again.setInterval(110); e = self.w.engine
        if not self.pressed or not self.w.screen_.live: self.let_go()
        elif e.q.empty() and not e.busy.is_set(): e.send("volume", self.pressed)
    def let_go(self): self.again.stop(); self.set_side_look(self.over, 0)
    def _paint_side(self, p):
        """Pointed at, the sound switch shows the PC and the iPhone, lit where the sound plays; the volume buttons show + and -."""
        if not self.over: return
        if self.over == SOUND:
            pill, *halves = self.choices(); here = self.w.sound_here()
            p.setPen(QPen(QColor("#5a5a5e"), 1)); p.setBrush(QColor("#1c1c1e")); p.drawRoundedRect(pill.adjusted(.5, .5, -.5, -.5), 8, 8); p.setPen(Qt.PenStyle.NoPen)
            for r, name, lit in zip(halves, ("pc", "phone"), (here, not here)):
                side = min(r.width(), r.height()); q = QRectF(0, 0, side, side); q.moveCenter(r.center())
                if lit: p.setBrush(QColor("#409cff" if self.pressed else "#0a84ff")); p.drawRoundedRect(q.adjusted(3, 3, -3, -3), 6, 6)
                icon = QPainterPath(); icon.addText(0, 0, font(side * .56, family=GLYPHS), ICONS[name]); icon.translate(r.center() - icon.boundingRect().center())      # as a shape: no coloured fringes
                p.setBrush(QColor("#ffffff" if lit else "#98989d")); p.drawPath(icon)
            return
        t, _, _ = upright(self.hole(), self.w.notch_side()); s = self.scale(); b = BEZEL * s; y, n = (v * s for v in SIDE[self.over]); out = max(2.0, 2.6 * s) + (0 if self.pressed else 2)
        p.save(); p.setTransform(t, True); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#0a84ff" if self.pressed else "#e5e5ea")); p.drawRoundedRect(QRectF(-b - out, y, out + 1, n), 1.5, 1.5)
        c, r = QPointF(-b * .5, y + n / 2), max(3.5, 5 * s); p.setPen(QPen(QColor("#4da3ff" if self.pressed else "#f2f2f7"), max(1.6, 1.8 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        across, along = QPointF(r, 0), QPointF(0, r); flat = self.flat()      # the minus stays level when the phone lies on its side
        if self.over > 0 or not flat: p.drawLine(c - across, c + across)
        if self.over > 0 or flat: p.drawLine(c - along, c + along)
        p.restore()

    # ---- what is shown ----
    def set_status(self, code, fps, source):
        if (code, fps, source) != (self.code, self.fps, self.source): self.code, self.fps, self.source = code, fps, source; self.update(self.bar())
    def set_toast(self, text):
        if text != self.toast: self.toast = text; self.update(self.hole())
    def finger(self, points):
        """Show the touch at once, since the phone's own reaction arrives a moment later. points: window positions so far."""
        old = self._finger_area(); self.trail, self.faded = [QPointF(p) for p in points[-60:]], 0.0; self.fade.stop(); self.update(old.united(self._finger_area()))
    def lift(self):
        if self.trail and not self.faded: self.faded = time.monotonic(); self.fade.start()
    def _fade(self):
        area = self._finger_area()
        if time.monotonic() - self.faded > .3: self.trail = []; self.fade.stop()
        self.update(area)
    def _finger_area(self):
        if not self.trail: return QRect()
        xs, ys, o = [p.x() for p in self.trail], [p.y() for p in self.trail], self.hole().topLeft()
        return QRectF(min(xs) - 40, min(ys) - 40, max(xs) - min(xs) + 80, max(ys) - min(ys) + 80).toAlignedRect().translated(o)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); hole = self.hole()
        if self.body is None:
            d = self.devicePixelRatioF(); self.body = QPixmap(self.size() * d); self.body.setDevicePixelRatio(d); self.body.fill(Qt.GlobalColor.transparent)
            q = QPainter(self.body); draw_body(q, QRectF(hole), self.w.notch_side()); q.end()
        p.save(); clip = rounded(hole, CORNER * self.scale()); p.setClipPath(clip); self._paint_finger(p, hole); self._paint_toast(p, hole); p.restore()
        p.drawPixmap(0, 0, self.body); self._paint_side(p); self._paint_bar(p)
    def _paint_finger(self, p, hole):
        if not self.trail: return
        k = 1 - min(1, (time.monotonic() - self.faded) / .3) if self.faded else 1; p.save(); p.translate(hole.topLeft()); r = max(11, 19 * self.scale()) + (1 - k) * 8
        if len(self.trail) > 1:
            path = QPainterPath(self.trail[0]); [path.lineTo(q) for q in self.trail[1:]]
            p.setPen(QPen(QColor(10, 132, 255, int(120 * k)), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        p.setPen(QPen(QColor(255, 255, 255, int(200 * k)), 2)); p.setBrush(QColor(120, 120, 128, int(110 * k))); p.drawEllipse(self.trail[-1], r, r); p.restore()
    def _paint_toast(self, p, hole):
        if not self.toast: return
        f = font(13, QFont.Weight.DemiBold); room = hole.width() - 72; flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        t = QFontMetrics(f).boundingRect(QRect(0, 0, room, 200), flags, self.toast); box = QRectF(0, 0, t.width() + 36, t.height() + 20)
        box.moveCenter(QPointF(hole.center().x() + .5, 0)); box.moveBottom(hole.bottom() - 34 * self.scale())
        p.setPen(QPen(QColor(255, 255, 255, 30), 1)); p.setBrush(QColor(28, 28, 30, 238)); p.drawRoundedRect(box, 17, 17); p.setPen(QColor("#f2f2f7")); p.setFont(f); p.drawText(box, flags, self.toast)
    def _paint_bar(self, p):
        r = QRectF(self.bar()); p.setPen(QPen(QColor(255, 255, 255, 28), 1)); p.setBrush(QColor(28, 28, 30, 245)); p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 17, 17)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(STATUS.get(self.code, "#8e8e93"))); up = 5 if self.flat() else 0; p.drawEllipse(QPointF(r.x() + DOCK / 2, r.y() + 15 - up), 4, 4)
        if not self.fps: p.setPen(QColor("#c7c7cc")); p.setFont(font(10.5)); p.drawText(QRectF(r.x(), r.y() + 26 - up, DOCK, 16), Qt.AlignmentFlag.AlignCenter, WORDS.get(self.code, ""))
        p.setPen(QColor("#f2f2f7")); p.setFont(font(12, QFont.Weight.DemiBold)); p.drawText(QRectF(r.x(), r.y() + 22 - up, DOCK, 16), Qt.AlignmentFlag.AlignCenter, self.fps)
        p.setPen(QColor("#98989f")); p.setFont(font(10)); p.drawText(QRectF(r.x(), r.y() + 37 - up, DOCK, 13), Qt.AlignmentFlag.AlignCenter, self.source)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1)); at = 58 + 4 * 44 + 5; a, b = (QPointF(at, 14), QPointF(at, DOCK - 14)) if self.flat() else (QPointF(14, at), QPointF(DOCK - 14, at)); p.drawLine(r.topLeft() + a, r.topLeft() + b)

    # ---- mouse: the screen belongs to the phone, the body moves the window, its corners resize it ----
    def nativeEvent(self, kind, message):
        if kind == b"windows_generic_MSG":
            m = ctypes.wintypes.MSG.from_address(int(message))
            if m.message == 0x84:                              # "what is under the mouse?" -1: look through me, to the picture window
                r = ctypes.wintypes.RECT(); ctypes.windll.user32.GetWindowRect(ctypes.wintypes.HWND(m.hWnd), ctypes.byref(r)); d = self.devicePixelRatioF()
                x, y = (ctypes.c_short(m.lParam >> n & 0xFFFF).value for n in (0, 16))
                if self.hole().contains(QPoint(int((x - r.left) / d), int((y - r.top) / d))): return True, -1
        return super().nativeEvent(kind, message)
    def corner(self, pos):
        s = self.shell(); n = max(26, round(44 * self.scale()))
        for right in (False, True):
            for low in (False, True):
                if (QPointF(s.right() if right else s.left(), s.bottom() if low else s.top()) - QPointF(pos)).manhattanLength() < n * 1.3: return right, low
    def event(self, e):
        if e.type() == QEvent.Type.ToolTip and QRect(self.bar().topLeft(), QSize(DOCK, 54)).contains(e.pos()): self.setToolTip(self.w.base)
        elif e.type() == QEvent.Type.ToolTip: self.setToolTip({1: "Volume up. Hold to keep going", -1: "Volume down. Hold to keep going", SOUND: self.w.sound_tip()}.get(self.side_at(e.pos()), ""))
        elif e.type() == QEvent.Type.Leave: self.set_side_look(self.pressed, self.pressed)
        elif e.type() == QEvent.Type.Hide: self.let_go()
        return super().event(e)
    def mousePressEvent(self, e):
        self.w.activateWindow()
        v = self.side_at(e.position())
        if e.button() == Qt.MouseButton.LeftButton and v: self.press_side(v)
        elif e.button() == Qt.MouseButton.LeftButton: self.grab_ = (self.corner(e.position()), e.globalPosition().toPoint(), self.w.geometry())
    def mouseMoveEvent(self, e):
        if not e.buttons() & Qt.MouseButton.LeftButton: self.grab_ = None      # a release we never heard about must not leave the window stuck to the mouse
        if not self.grab_:
            v = self.side_at(e.position()); c = self.corner(e.position()); C = Qt.CursorShape
            if self.pressed and e.buttons() & Qt.MouseButton.LeftButton: return
            self.let_go(); self.set_side_look(v, 0)
            if v: self.setCursor(C.PointingHandCursor); return
            self.setCursor(C.ArrowCursor if self.bar().contains(e.position().toPoint()) else C.SizeAllCursor if c is None else C.SizeFDiagCursor if c[0] == c[1] else C.SizeBDiagCursor); return
        corner, start, g = self.grab_; d = e.globalPosition().toPoint() - start
        if corner is None: self.w.move(g.topLeft() + d); return
        right, low = corner; dx, dy = d.x() if right else -d.x(), d.y() if low else -d.y()
        self.w.rescale(g.width() / self.w.screen_.phone()[0] + (dx + dy) / sum(n + 2 * BEZEL for n in self.w.screen_.phone()), QPoint(g.left() if right else g.right() + 1, g.top() if low else g.bottom() + 1), (not right, not low))
    def mouseReleaseEvent(self, e): self.grab_ = None; self.let_go(); self.set_side_look(self.side_at(e.position()), 0)      # it may have been let go somewhere else
    def mouseDoubleClickEvent(self, e):
        v = self.side_at(e.position())                       # two quick clicks are two steps
        if e.button() == Qt.MouseButton.LeftButton and v: v != SOUND and self.press_side(v)      # but a double-click must not flip the sound there and back
        elif e.button() == Qt.MouseButton.LeftButton and not self.bar().contains(e.position().toPoint()): self.grab_ = None; self.w.toggle_size()
