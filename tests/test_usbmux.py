"""Telling a stuck Apple USB service apart from a phone that doesn't answer."""
import plistlib, socket, struct, threading, time, unittest
from unittest import mock
from mirror import helper, usbmux

class Service(unittest.TestCase):
    def serve(self, number):
        """A stand-in for Apple's service. number None: hangs up without an answer."""
        srv = socket.create_server(("127.0.0.1", 0)); self.addCleanup(srv.close)
        def run():
            while True:
                try: c, _ = srv.accept()
                except OSError: return
                with c:
                    n = struct.unpack("<IIII", usbmux._recvn(c, 16))[0]; usbmux._recvn(c, n - 16)
                    if number is not None: p = plistlib.dumps({"Number": number}); c.sendall(struct.pack("<IIII", len(p) + 16, 1, 8, 1) + p)
        threading.Thread(target=run, daemon=True).start()
        p = mock.patch.object(usbmux, "_open", lambda: socket.create_connection(srv.getsockname(), timeout=3)); p.start(); self.addCleanup(p.stop)

    def test_only_a_service_that_hangs_up_is_stuck(self):
        for number, stuck in ((None, True), (0, False), (3, False)):
            with self.subTest(number=number): self.serve(number); self.assertEqual(usbmux.service_stuck(1), stuck)

    def test_message_names_the_real_problem(self):
        for number, words in ((None, "USB service on this PC is stuck"), (0, "not answering")):
            with self.subTest(number=number):
                self.serve(number); h = helper.Helper()
                with mock.patch.object(h, "answering", return_value=False), mock.patch.object(h, "stop"), mock.patch.object(h, "_ios", return_value="Lockdown connection failed with: EOF"):
                    with self.assertRaisesRegex(helper.HelperError, words): h.ensure(1, threading.Event(), lambda s: None)

    def test_stuck_service_is_left_alone(self):
        self.serve(None); h = helper.Helper()
        with mock.patch.object(h, "answering", return_value=False), mock.patch.object(h, "_ios") as ios:
            with self.assertRaises(helper.ServiceStuck): h.ensure(1, threading.Event(), lambda s: None)
        ios.assert_not_called()

    def test_waits_until_the_phone_is_plugged_in_again(self):
        from mirror.engine import Engine
        e = Engine(helper=mock.Mock()); ids = iter([7, 7, 8]); t = time.monotonic()
        with mock.patch.object(usbmux, "usb_device_id", lambda: next(ids)): e._leave_alone(7)
        self.assertLess(time.monotonic() - t, 6); self.assertIsNone(next(ids, None))
        with mock.patch.object(usbmux, "usb_device_id", side_effect=ConnectionError("no iPhone")): e._leave_alone(7)
