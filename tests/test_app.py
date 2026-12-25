import logging, sys, time, unittest
from unittest import mock
sys.path.insert(0, "tests")
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QInputMethodEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from fake_phone import FakePhone
from mirror import geometry, usbmux
from mirror.engine import Engine
from mirror.window import Window
app = QApplication.instance() or QApplication([]); logging.disable(logging.CRITICAL)
class NoHelper:
    def ensure(self, *a): pass
    def stop(self): pass
def wait(cond, sec=6):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        if cond(): return True
        time.sleep(.005)
    return False
class App(unittest.TestCase):
    def setUp(self):
        self.p = FakePhone(); self.m = [mock.patch.object(usbmux, n, getattr(self.p, n)) for n in ("connect", "usb_device_id")]
        for m in self.m: m.start()
        self.e = Engine(NoHelper()); self.w = Window(self.e); self.w.show(); self.s = self.w.screen_; self.e.start()
        self.assertTrue(wait(lambda: self.s.live and self.s.image is not None), "never connected")
    def tearDown(self):
        self.w.close(); self.e.stop(); [m.stop() for m in self.m]; self.p.close()
    def at(self, x, y): return QPointF(*geometry.to_window(x, y, self.s.rect_(), *self.s.phone())).toPoint()
    def click(self, x, y): QTest.mouseClick(self.s, Qt.MouseButton.LeftButton, pos=self.at(x, y))
    def tol(self): r = self.s.rect_(); return .51 * self.s.phone()[0] / r[2] + .02      # half a window pixel
    def assertPoint(self, step, x, y): self.assertAlmostEqual(step["x"], x, delta=self.tol()); self.assertAlmostEqual(step["y"], y, delta=self.tol())
    def test_volume_reaches_the_phone(self):
        for v in (1, 1, -1): self.e.send("volume", v)
        self.assertTrue(wait(lambda: self.p.volume == "++-")); self.assertEqual(self.p.homes, 0)
    def test_rotate_button_turns_and_turns_back(self):
        b = self.w.skin.rotate
        for turn, wide in ((270, True), (0, False)):
            b.click(); self.assertTrue(wait(lambda: self.e.turn == turn and (self.w.width() > self.w.height()) == wide), turn)
        self.assertEqual(self.p.asked_turns, [270, 0]); self.click(100, 200); self.assertTrue(wait(lambda: self.p.touches)); self.assertPoint(self.p.touches[-1][0], 100, 200)
    def test_app_that_cannot_turn_says_so(self):
        self.p.fixed = True; self.w.skin.rotate.click()
        self.assertTrue(wait(lambda: "only works upright" in self.w.message())); self.assertEqual(self.p.asked_turns, [270, 0]); self.assertTrue(self.s.live)
    def test_clicks_at_sizes_and_rotation(self):
        for turn in (0, 270, 90):
            self.p.turn = turn; wide = turn != 0
            self.assertTrue(wait(lambda: (self.s.image.width() > self.s.image.height()) == wide and self.e.turn == turn), turn)
            W, H = self.s.phone(); self.assertEqual((W, H), (812, 375) if wide else (375, 812))
            for size in ((420, 700), (900, 640)):
                self.w.resize(*size); wait(lambda: False, .1)
                for x, y in ((3, 3), (W - 3, 3), (3, H - 3), (W - 3, H - 3), (W / 2, H / 3)):
                    n = len(self.p.touches); self.click(x, y); self.assertTrue(wait(lambda: len(self.p.touches) > n)); self.assertPoint(self.p.touches[-1][0], x, y)
    def test_drag_long_press_and_borders(self):
        a, b = self.at(100, 600), self.at(200, 200); QTest.mousePress(self.s, Qt.MouseButton.LeftButton, pos=a)
        for i in range(1, 11): QTest.mouseMove(self.s, a + (b - a) * i / 10); QTest.qWait(10)
        QTest.mouseRelease(self.s, Qt.MouseButton.LeftButton, pos=b); self.assertTrue(wait(lambda: self.p.touches)); t = self.p.touches[-1]
        self.assertPoint(t[0], 100, 600); self.assertPoint(t[-2] if t[-2]["type"] == "pointerMove" else t[-3], 200, 200)
        QTest.mousePress(self.s, Qt.MouseButton.LeftButton, pos=a); self.assertTrue(wait(lambda: len(self.p.touches) == 2, 2)); QTest.mouseRelease(self.s, Qt.MouseButton.LeftButton, pos=a); wait(lambda: False, .3)
        self.assertEqual(len(self.p.touches), 2); self.assertEqual(self.p.touches[-1][2]["duration"], 700)
        self.w.resize(1000, 500); wait(lambda: False, .1); QTest.mouseClick(self.s, Qt.MouseButton.LeftButton, pos=QPoint(5, 200)); wait(lambda: False, .3); self.assertEqual(len(self.p.touches), 2)
    def wheel(self, notches):
        c = QPointF(self.at(187, 400)); app.sendEvent(self.s, QWheelEvent(c, c, QPoint(), QPoint(0, 120 * notches), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    def test_wheel_and_typing_merge(self):
        self.p.delay = .3; self.click(50, 50); wait(self.e.busy.is_set)
        for _ in range(4): self.wheel(-1)
        self.assertTrue(wait(lambda: len(self.p.touches) == 2)); m = [q for q in self.p.touches[1] if q["type"] == "pointerMove"]; self.assertAlmostEqual(m[1]["y"] - m[0]["y"], -388, 0)
        QTest.keyClicks(self.s, "Hi There! 5%"); QTest.keyClick(self.s, Qt.Key.Key_Backspace); QTest.keyClick(self.s, Qt.Key.Key_Return); ev = QInputMethodEvent(); ev.setCommitString("é"); app.sendEvent(self.s, ev)
        self.assertTrue(wait(lambda: "".join(self.p.typed) == "Hi There! 5%\b\né"), self.p.typed); self.assertLessEqual(len(self.p.typed), 3)
        QTest.keyClick(self.s, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier); wait(lambda: False, .4); self.assertEqual("".join(self.p.typed)[-1], "é")
    def test_typing_without_a_text_box(self):
        self.p.keys_fail = True; QTest.keyClicks(self.s, "a"); self.assertTrue(wait(lambda: "text box" in self.w.message())); self.click(9, 9); self.assertTrue(wait(lambda: self.p.touches))
    def test_unplug_and_replug(self):
        for _ in range(2):
            self.p.unplug(); self.assertTrue(wait(lambda: not self.s.live and "Reconnect" in self.s.message), self.s.message)
            self.click(50, 50); QTest.keyClicks(self.s, "x"); self.p.plugged = True; f = self.e.frames
            self.assertTrue(wait(lambda: self.s.live and self.e.frames > f + 3)); wait(lambda: False, .3); self.assertEqual((self.p.touches, self.p.typed), ([], []), "input made while unplugged was replayed")
        self.click(50, 50); self.assertTrue(wait(lambda: len(self.p.touches) == 1))
    def test_lost_session_taps_exactly_once(self):
        self.p.valid = "other"; self.click(50, 50); self.assertTrue(wait(lambda: self.p.touches)); wait(lambda: False, .4); self.assertEqual(len(self.p.touches), 1)
    def test_session_stolen_forever_does_not_hang_or_crash(self):
        self.p.steal = True; self.p.valid = "other"; self.click(50, 50); self.assertTrue(wait(lambda: not self.s.live or "refused" in self.w.message()))
        self.p.steal = False; self.assertTrue(wait(lambda: self.s.live)); wait(lambda: False, .3); self.p.touches.clear(); self.click(50, 50); self.assertTrue(wait(lambda: len(self.p.touches) == 1))
    def test_lock_and_unlock(self):
        self.p.is_locked = True; self.assertTrue(wait(lambda: "locked" in self.s.message)); self.click(50, 50); wait(lambda: False, .3); self.assertFalse(self.p.touches)
        self.p.is_locked = False; self.assertTrue(wait(lambda: self.s.live))
    def test_old_clicks_are_dropped(self):
        self.p.delay = 1.3
        for _ in range(6): self.click(50, 50)
        self.assertTrue(wait(lambda: "old click" in self.w.message(), 9)); wait(lambda: self.e.q.empty(), 5); self.assertLess(len(self.p.touches), 6)
    def test_buttons(self):
        QTest.mouseClick(self.w.home, Qt.MouseButton.LeftButton); QTest.mouseClick(self.w.apps, Qt.MouseButton.LeftButton); self.assertTrue(wait(lambda: self.p.homes == 1 and self.p.touches)); self.assertEqual(self.p.touches[0][0]["y"], 811)
if __name__ == "__main__": unittest.main()
