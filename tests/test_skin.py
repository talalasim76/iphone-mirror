import unittest.mock
import tempfile, time, unittest
from PySide6.QtCore import QRectF, QEvent, QPoint, QPointF, QRect, QSettings, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from mirror.engine import Engine
from mirror.window import Window
app = QApplication.instance() or QApplication([])
def picture(w, h): i = QImage(w, h, QImage.Format.Format_RGB32); i.fill(QColor("white")); return i
def hover(k, p): N = Qt.MouseButton.NoButton; app.sendEvent(k, QMouseEvent(QEvent.Type.MouseMove, QPointF(p), QPointF(k.mapToGlobal(p)), N, N, Qt.KeyboardModifier.NoModifier))      # QTest loses some at 150%
class Frame(unittest.TestCase):
    def setUp(self):
        self.sent = []; self.e = Engine(); self.e.send = lambda *a: self.sent.append(a); self.w = Window(self.e); self.k = self.w.skin; self.w.fit_to_monitor(); self.w.show(); self.w.on_state("connected", "Connected by USB"); app.processEvents()
    def tearDown(self): self.w.close(); self.w.deleteLater(); app.processEvents()
    def follows(self): return self.k.geometry().topLeft() + self.k.hole().topLeft() == self.w.geometry().topLeft() and self.k.hole().size() == self.w.size()
    def test_frame_follows_every_move_size_and_turn(self):
        for wide in (False, True, False):
            self.w.on_frame(picture(812, 375) if wide else picture(375, 812))
            for s in (.45, .7, 1.0, 5):
                self.w.rescale(s); self.w.move(self.w.pos() + QPoint(7, 5)); app.processEvents()
                self.assertTrue(self.follows(), (wide, s)); a, b = sorted(self.w.screen_.phone()); x, y = sorted((self.w.width(), self.w.height())); self.assertAlmostEqual(y / x, b / a, delta=.01); self.assertEqual(self.w.width() > self.w.height(), wide)
                r = self.w.screen_.rect_(); self.assertLess(max(abs(r[0]), abs(r[1])), 1.5, "no black bars")
    def test_whole_phone_and_bar_fit_the_monitor(self):
        for wide in (False, True):
            self.w.on_frame(picture(812, 375) if wide else picture(375, 812)); self.w.move(5000, 5000); self.w.rescale(9); o = self.k.geometry().topLeft()
            for part in (self.k.shell(), self.k.bar()): self.assertTrue(self.w.screen().availableGeometry().contains(part.translated(o)), (wide, part))
    def test_screen_stays_see_through_and_the_body_is_solid(self):
        im = self.k.grab().toImage(); d = im.devicePixelRatio(); at = lambda p: im.pixelColor(QPoint(round(p.x() * d), round(p.y() * d))).alpha(); h = self.k.hole()
        self.assertEqual(at(h.center()), 0); self.assertEqual(at(h.topLeft() + QPoint(2, 2)), 255, "rounded corner"); self.assertEqual(at(QPoint(h.center().x(), h.top() + 4)), 255, "notch"); self.assertEqual(at(QPoint(h.left() - 6, h.center().y())), 255, "bezel"); self.assertEqual(at(QPoint(1, 1)), 0)
    def test_dragging_the_body_moves_it_and_a_corner_resizes(self):
        self.w.rescale(.7); k = self.k; g = self.w.geometry(); L = Qt.MouseButton.LeftButton; p = QPoint(k.shell().center().x(), k.shell().bottom() - 3)
        QTest.mousePress(k, L, pos=p); QTest.mouseMove(k, p + QPoint(-20, -10)); app.processEvents(); self.assertEqual(self.w.pos(), g.topLeft() + QPoint(-20, -10)); QTest.mouseRelease(k, L)
        g = self.w.geometry(); self.assertEqual(self.sent, []); k.grab_ = ((False, False), QPoint(0, 0), g)
        class M:
            def globalPosition(s): return QPointF(60, 60)
            def buttons(s): return s.held
            def position(s): return QPointF(60, 60)
            held = L
        k.mouseMoveEvent(M()); self.assertLess(self.w.width(), g.width()); self.assertLessEqual(abs(self.w.geometry().right() - g.right()) + abs(self.w.geometry().bottom() - g.bottom()), 2, "the far corner stays put")
        g = self.w.geometry(); M.held = Qt.MouseButton.NoButton; k.mouseMoveEvent(M()); self.assertIsNone(k.grab_); self.assertEqual(self.w.geometry(), g, "a lost release must not leave it stuck to the mouse")
    def test_buttons_status_and_messages(self):
        self.w.home.click(); self.w.apps.click(); self.assertEqual([a[0] for a in self.sent], ["home", "switcher"])
        self.w.on_notice("Hello", .05); self.assertEqual(self.k.toast, "Hello"); QTest.qWait(150); self.assertEqual(self.k.toast, "")
        for code, text in (("locked", "iPhone is locked. Unlock it to carry on"), ("unplugged", "iPhone unplugged. Reconnect the cable"), ("error", "Odd"), ("starting", "Starting")):
            self.w.on_state(code, text); self.w.grab(); self.assertEqual((self.w.screen_.message, self.w.home.isEnabled(), self.k.toast, self.k.code), (text, False, "", code)); self.assertEqual(self.w.screen_.spin.isActive(), code == "starting")
        self.w.on_state("connected", "ok"); self.assertTrue(self.w.home.isEnabled()); self.assertFalse(self.w.screen_.spin.isActive())
    def test_volume_buttons(self):
        L = Qt.MouseButton.LeftButton; k = self.k; vol = lambda: [a[1] for a in self.sent if a[0] == "volume"]
        for wide, turn in ((False, 0), (True, 90), (True, 270)):
            self.e.turn = turn; self.w.on_frame(picture(812, 375) if wide else picture(375, 812))
            for scale in (.45, 1.0):
                self.w.rescale(scale); app.processEvents(); g = self.w.geometry(); self.sent.clear(); up, down = (k.side_area(v) for v in (1, -1)); c = {v: k.side_area(v).center().toPoint() for v in (1, -1)}; msg = (wide, turn, scale)
                self.assertFalse(up.intersects(down), msg); self.assertTrue(QRect(QPoint(), k.size()).contains(up.united(down).toAlignedRect()), msg); self.assertFalse(up.united(down).intersects(k.hole()), msg); self.assertFalse(up.united(down).intersects(k.bar()), msg); self.assertGreaterEqual(min(up.width(), up.height()), 18, msg)
                s = k.shell(); side = {(False, 0): c[1].x() < s.left() + 20 and c[1].y() < c[-1].y() < s.center().y(), (True, 90): c[1].y() < s.top() + 20 and c[1].x() > c[-1].x() > s.center().x(), (True, 270): c[1].y() > s.bottom() - 20 and c[1].x() < c[-1].x() < s.center().x()}[(wide, turn)]; self.assertTrue(side, (msg, c, s))
                for v in (1, -1, -1): hover(k, c[v]); self.assertEqual(k.over, v); QTest.mousePress(k, L, pos=c[v]); k.grab(); self.assertEqual(k.pressed, v); QTest.mouseRelease(k, L, pos=c[v]); self.assertEqual(k.pressed, 0)
                self.assertEqual(vol(), [1, -1, -1], msg); self.assertEqual(self.w.geometry(), g, "the window must not move"); self.assertFalse(k.again.isActive())
    def test_sound_switch_opens_its_two_choices(self):
        L = Qt.MouseButton.LeftButton; k = self.k; n = []; self.w.on_sound = lambda: n.append(1)
        for wide, turn in ((False, 0), (True, 90), (True, 270)):
            self.e.turn = turn; self.w.on_frame(picture(812, 375) if wide else picture(375, 812))
            for scale in (.45, .62, 1.0, 1.4):
                self.w.rescale(scale); app.processEvents(); msg = (wide, turn, scale); k.set_side_look(0, 0); rest = k.side_area(2); pill, pc, phone = k.choices(); around = pill.united(rest)
                self.assertTrue(pill.adjusted(-1, -1, 1, 1).contains(rest), f"{msg}: the switch must stay under the pill, or it flickers"); self.assertFalse(around.intersects(k.side_area(1)), msg); self.assertFalse(pill.intersects(QRectF(k.hole())), msg); self.assertTrue(QRectF(k.rect()).contains(pill), msg); self.assertLess(pc.intersected(phone).height() * pc.intersected(phone).width(), .01, msg)
                hover(k, rest.center().toPoint()); self.assertEqual(k.over, 2, msg)
                for r in (pc, phone): c = r.center().toPoint(); hover(k, c); self.assertEqual(k.over, 2, msg); n.clear(); QTest.mouseClick(k, L, pos=c); self.assertEqual(n, [1], msg); k.grab()
    def test_edge_buttons_never_stay_lit(self):
        L = Qt.MouseButton.LeftButton; k = self.k; self.w.on_sound = lambda: None; away = k.shell().center()
        for v in (2, 1):
            c = k.side_area(v).center().toPoint(); QTest.mousePress(k, L, pos=c); app.sendEvent(k, QEvent(QEvent.Type.Leave)); QTest.mouseRelease(k, L, pos=away); self.assertEqual((k.over, k.pressed), (0, 0), "let go outside")
            hover(k, c); self.assertEqual(k.over, v)
            with unittest.mock.patch("mirror.skin.QCursor.pos", lambda: k.mapToGlobal(c)): QTest.qWait(300); self.assertEqual(k.over, v, "still under the mouse")
            with unittest.mock.patch("mirror.skin.QCursor.pos", lambda: k.mapToGlobal(away)): QTest.qWait(300); self.assertEqual(k.over, 0, "left without a word from Windows")
    def test_holding_a_volume_button_repeats_until_let_go(self):
        L = Qt.MouseButton.LeftButton; k = self.k; c = k.side_area(1).center().toPoint(); QTest.mousePress(k, L, pos=c); QTest.qWait(300); self.assertEqual(len(self.sent), 1); QTest.qWait(700); n = len(self.sent); self.assertGreaterEqual(n, 4); self.e.busy.set(); QTest.qWait(300); self.assertEqual(len(self.sent), n, "no faster than the phone"); self.e.busy.clear()
        QTest.mouseRelease(k, L, pos=c); n = len(self.sent); QTest.qWait(400); self.assertEqual(len(self.sent), n); QTest.mouseDClick(k, L, pos=c); self.assertGreater(len(self.sent), n)
        self.sent.clear(); self.w.on_state("locked", "x"); QTest.mouseClick(k, L, pos=c); self.assertEqual(self.sent, [], "nothing without a connection")
    def test_the_finger_shows_and_goes_away(self):
        s = self.w.screen_; self.w.on_frame(picture(375, 812)); c = s.rect().center(); L = Qt.MouseButton.LeftButton; QTest.mousePress(s, L, pos=c); self.assertEqual(len(self.k.trail), 1); QTest.mouseMove(s, c + QPoint(0, 40)); QTest.mouseRelease(s, L, pos=c + QPoint(0, 40)); self.k.grab(); QTest.qWait(500); self.assertEqual(self.k.trail, []); self.assertFalse(self.k.fade.isActive())
    def test_place_is_remembered(self):
        store = QSettings(tempfile.mktemp(".ini"), QSettings.Format.IniFormat); self.w.rescale(.6); self.w.move(self.w.pos() + QPoint(-30, 12)); self.w.rescale(.6); g = self.w.geometry(); self.w.remember(store); self.w.rescale(1); self.w.restore(store); h = self.w.geometry()
        self.assertEqual(h.size(), g.size()); self.assertLessEqual((h.topLeft() - g.topLeft()).manhattanLength(), 3); store.setValue("x", "junk"); self.w.restore(store); store.setValue("x", 99999); self.w.restore(store); self.assertTrue(self.w.screen().availableGeometry().contains(self.w.geometry().center()))
