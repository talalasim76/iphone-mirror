"""The "Restart service" button. Nothing here touches the real service: only the last step, asking Windows, is replaced."""
import logging, subprocess, threading, time, unittest
from unittest import mock
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from fake_phone import FakePhone
from mirror import helper, service, usbmux
from mirror.engine import Engine
from mirror.window import Window
app = QApplication.instance() or QApplication([]); logging.disable(logging.CRITICAL)
def wait(cond, sec=8):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        if cond(): return True
        time.sleep(.005)
    return False

class Button(unittest.TestCase):
    def setUp(self):
        self.p, self.stuck, self.plugged, self.asked, self.go = FakePhone(), True, True, 0, threading.Event(); outer = self
        class H:
            def ensure(self, dev, *a):
                if outer.stuck: raise helper.ServiceStuck("Apple's USB service on this PC is stuck. Restart it here, or restart the PC")
            def stop(self): pass
        def device():
            if not self.plugged: raise ConnectionError("no iPhone on USB")
            return self.p.usb_device_id()
        self.m = [mock.patch.object(usbmux, "connect", self.p.connect), mock.patch.object(usbmux, "usb_device_id", device), mock.patch.object(service, "restart", self.restart)]
        for m in self.m: m.start()
        self.result = service.DONE; self.e = Engine(H()); self.w = Window(self.e); self.w.show(); self.s = self.w.screen_; self.e.start()
        self.assertTrue(wait(lambda: self.s.fix.isVisible()), "no button")
    def restart(self, stopping):
        self.asked += 1; self.go.wait(5)
        if self.result == service.DONE: self.stuck = self.plugged = False
        return self.result
    def tearDown(self): self.go.set(); self.w.close(); self.e.stop(); [m.stop() for m in self.m]; self.p.close()
    def press(self): QTest.mouseClick(self.s.fix, Qt.MouseButton.LeftButton)

    def test_restart_then_replug_connects(self):
        self.press(); self.press()                                   # a second, impatient click must not ask twice
        self.assertTrue(wait(lambda: "Click Yes" in self.s.message)); self.assertFalse(self.s.fix.isVisible())
        self.go.set(); self.assertTrue(wait(lambda: "running again" in self.s.message), self.s.message); self.assertFalse(self.s.fix.isVisible())
        self.plugged = True; self.assertTrue(wait(lambda: self.s.live and self.s.image)); self.assertEqual(self.asked, 1); self.assertFalse(self.s.fix.isVisible())

    def test_saying_no_brings_the_button_back(self):
        self.result = service.DECLINED; self.go.set(); self.press()
        self.assertTrue(wait(lambda: "permission" in self.w.message())); self.assertTrue(wait(lambda: self.s.fix.isVisible() and self.s.fix.isEnabled())); self.assertEqual(self.asked, 1)

    def test_button_stays_inside_at_every_size(self):
        for size in ((169, 365), (375, 812), (812, 375), (365, 169)):
            self.w.resize(*size); wait(lambda: False, .05); self.assertTrue(self.s.rect().contains(self.s.fix.geometry()), size)

class Script(unittest.TestCase):
    def test_powershell_can_read_both_scripts(self):
        for s in (service.ADMIN, service.ASK):
            check = f"$e = $null; [void][Management.Automation.Language.Parser]::ParseInput([Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('{service.encoded(s)}')), [ref]$null, [ref]$e); exit $e.Count"
            self.assertEqual(subprocess.run([service.POWERSHELL, "-NoProfile", "-EncodedCommand", service.encoded(check)], capture_output=True).returncode, 0)
    def test_result_codes(self):
        for script, want in (("exit 0", service.DONE), ("exit 5", service.DECLINED), ("exit 7", service.FAILED)):
            with mock.patch.object(service, "ASK", script): self.assertEqual(service.restart(threading.Event()), want)
