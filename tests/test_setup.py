"""What people see on a PC or iPhone that isn't set up yet."""
import logging, pathlib, subprocess, tempfile, threading, unittest
from unittest import mock
from mirror import helper, service, usbmux
from mirror.engine import Engine
logging.disable(logging.CRITICAL)
APPS = "com.facebook.WebDriverAgentRunner.xctrunner.ABC WebDriverAgentRunner 1.0\n"

class Phone(unittest.TestCase):
    def ensure(self, version=(16, 7, 16), apps=APPS, devmode='{"DeveloperModeEnabled":true}', mounted=False, image="", ddi=False):
        """Run the checks with go-ios answering from here, and return what went wrong and what was asked."""
        h, asked = helper.Helper(), []
        def ios(*a, **k):
            asked.append(a[:2])
            if a[0] == "apps": return apps
            if a[0] == "devmode": return devmode
            if a[:2] == ("image", "list"): return "image signature" if mounted or (not image and any(x in (("image", "auto"), ("image", "mount")) for x in asked)) else "none"
            return image
        with tempfile.TemporaryDirectory() as d:
            there = pathlib.Path(d) / "x.dmg"
            if ddi: there.write_bytes(b"x")
            with mock.patch.object(h, "answering", return_value=False), mock.patch.object(h, "stop"), mock.patch.object(h, "_ios", ios), mock.patch.object(usbmux, "service_stuck", return_value=False), \
                 mock.patch.object(usbmux, "ios_version", return_value=version), mock.patch.object(helper, "DDI", there), mock.patch.object(helper, "IMAGES", pathlib.Path(d) / "i"), \
                 mock.patch.object(h, "logfile", pathlib.Path(d) / "l/h.log"), mock.patch.object(subprocess, "Popen", side_effect=helper.HelperError("started")):
                try: h.ensure(1, threading.Event(), lambda s: None)
                except helper.HelperError as e: return str(e), asked
    def test_each_missing_thing_has_its_own_message(self):
        for kw, words in (({"version": (18, 1)}, "iOS 18 isn't supported"), ({"apps": "com.apple.x\n"}, "helper app isn't on"), ({"apps": "Lockdown connection failed with: EOF"}, "not answering"),
                          ({"devmode": '{"DeveloperModeEnabled": false}'}, "Developer Mode is off"), ({"image": "dial tcp: lookup deviceboxhq.com: no such host"}, "internet"), ({"image": "device locked"}, "Unlock your iPhone"), ({}, "started")):
            with self.subTest(words): self.assertIn(words, self.ensure(**kw)[0])
    def test_right_developer_tools_for_the_ios_version(self):
        for kw, want in (({"ddi": True}, "mount"), ({"ddi": True, "version": (16, 5)}, "auto"), ({}, "auto"), ({"version": (15, 8, 3)}, "auto")):
            with self.subTest(kw): self.assertIn(("image", want), self.ensure(**kw)[1])
        self.assertFalse([a for a in self.ensure(mounted=True)[1] if a in (("image", "auto"), ("image", "mount"))])
    def test_ios_15_has_no_developer_mode(self): self.assertNotIn(("devmode", "get"), self.ensure(version=(15, 8))[1])

class Pc(unittest.TestCase):
    def state(self, installed):
        e = Engine(helper=mock.Mock()); e.stopping = mock.Mock(); e.stopping.is_set.side_effect = [False, True]; e.repair = mock.Mock(is_set=lambda: False)
        with mock.patch.object(usbmux, "usb_device_id", side_effect=ConnectionRefusedError("refused")), mock.patch.object(service, "installed", return_value=installed): e._control()
        return e.code
    def test_missing_driver_and_stopped_service_differ(self): self.assertEqual((self.state(False)[0], self.state(True)[0]), ("setup", "stuck"))
    def test_buttons(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from mirror import window
        e = mock.Mock(); w = window.Window(Engine(mock.Mock())); s = w.screen_; w.show(); w.engine.restart_service = e.restart; s.engine = w.engine
        with mock.patch.object(window.QDesktopServices, "openUrl") as opened:
            w.on_state("setup", "This PC needs Apple's USB driver. It comes with iTunes, which is free"); self.assertEqual((s.fix.isVisible(), s.fix.text()), (True, "Get iTunes")); s.fix.click(); self.assertEqual(opened.call_args[0][0].toString(), service.ITUNES); e.restart.assert_not_called()
            w.on_state("stuck", "x. y"); self.assertEqual(s.fix.text(), "Restart service"); s.fix.click(); e.restart.assert_called_once()
        w.close()
    def test_installed_reads_real_services(self): self.assertTrue(service.installed("EventLog")); self.assertFalse(service.installed("No Such Service 123"))
