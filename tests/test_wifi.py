import os, subprocess, sys, threading, time, unittest
from unittest import mock
sys.path.insert(0, "tests")
from test_app import App, NoHelper, Qt, QTest, wait
from fake_phone import FakePhone
from mirror import airplay, engine, usbmux, window
from mirror.engine import Engine
from mirror.helper import Helper

class FakeReceiver:
    pin, confirmed, frames, failed = "1234", True, 0, 0
    def __init__(self): self.dropped = 0; self.changed = None
    def usable(self): return True
    def findable(self): return True
    def start(self): pass
    def stop(self): pass
    def disconnect(self): self.dropped += 1; self.changed(None)
class FakeWin:
    """Records what would be asked of Windows."""
    def __init__(self): self.places, self.open = [], 0
    def LivePicture(self, ours, source):
        me = self; me.open += 1
        class P:
            def place(s, *a): me.places.append(a)
            def close(s): me.open -= 1
        return P()

class Wifi(App):
    """Uses the app tests' helpers; only the tests below run here."""
    def setUp(self):
        self.win = FakeWin(); self.pw = mock.patch.object(window, "win", self.win); self.pw.start()
        self.p = FakePhone(); self.m = [mock.patch.object(usbmux, n, getattr(self.p, n)) for n in ("connect", "usb_device_id")]
        for m in self.m: m.start()
        self.r = FakeReceiver(); self.e = Engine(NoHelper(), self.r); self.w = window.Window(self.e); self.w.show(); self.s = self.w.screen_; self.e.start()
        self.assertTrue(wait(lambda: self.s.live and self.s.image is not None))
    def tearDown(self): super().tearDown(); self.pw.stop()
    def on(self, w=500, h=1080): self.r.changed((77, w, h)); self.assertTrue(wait(lambda: self.s.air == (77, w, h)))
    def test_taps_hit_the_same_points_on_the_wifi_picture(self):
        for turn, size in ((0, (500, 1080)), (270, (1920, 886)), (90, (1920, 886))):
            self.p.turn = turn; self.assertTrue(wait(lambda: self.e.turn == turn)); self.on(*size); W, H = self.s.phone(); self.assertEqual((W, H), (812, 375) if turn else (375, 812))
            for win_size in ((420, 700), (900, 640)):
                self.w.resize(*win_size); wait(lambda: False, .1)
                for x, y in ((3, 3), (W - 3, H - 3), (W / 2, H / 3)):
                    n = len(self.p.touches); self.click(x, y); self.assertTrue(wait(lambda: len(self.p.touches) > n)); self.assertPoint(self.p.touches[-1][0], x, y)
                x, y, w, h, visible = self.win.places[-1]; r = self.s.rect_(); d = self.s.devicePixelRatioF()
                self.assertTrue(visible); self.assertAlmostEqual(w, r[2] * d, delta=1); self.assertAlmostEqual(h, r[3] * d, delta=1)
        self.assertEqual(self.win.open, 1)
    def press_sound(self): from mirror import skin; k = self.w.skin; QTest.mouseClick(k, Qt.MouseButton.LeftButton, pos=k.side_area(skin.SOUND).center().toPoint())
    def test_sound_moves_alone_during_usb_video(self):
        self.p.labels = ["Media Controls", "iPhone-Mirror", "iPhone"]; self.assertFalse(self.w.sound_here())
        for here, y in ((True, 320), (False, 420)):
            self.p.touches.clear(); self.p.homes = 0; self.press_sound(); self.assertTrue(wait(lambda: self.w.sound_here() == here)); self.assertTrue(wait(lambda: self.p.homes == 2)); self.assertEqual([t[0]["y"] for t in self.p.touches], [2, 220 - engine.PLAYER_CORNER, y])
        self.assertIsNone(self.s.air); self.assertTrue(self.s.live); self.assertEqual(self.r.dropped, 0)
    def test_sound_button_follows_a_change_made_on_the_phone(self):
        self.r.sounding(True); self.assertTrue(wait(lambda: "on this PC." in self.w.sound_tip())); self.r.sounding(False); self.assertTrue(wait(lambda: "on the iPhone." in self.w.sound_tip()))
    def test_sound_to_the_phone_ends_wifi_video(self):
        self.on(); self.assertTrue(self.w.sound_here()); self.press_sound(); self.assertEqual(self.r.dropped, 1); self.assertTrue(wait(lambda: self.s.air is None and not self.w.sound_here()))
    def test_says_so_when_the_speaker_list_lacks_the_pc(self):
        self.p.labels = ["Media Controls"]; self.press_sound(); self.assertTrue(wait(lambda: "same Wi-Fi" in self.w.message() or "same Wi-Fi" in self.w.skin.toast, 12)); self.assertFalse(self.w.sound_here())
    def test_usb_video_rests_and_comes_back(self):
        self.on(); wait(lambda: False, .3); n = self.e.frames; wait(lambda: False, .5); self.assertLessEqual(self.e.frames - n, 1); self.assertIsNone(self.s.image)
        QTest.mouseClick(self.w.wifi, Qt.MouseButton.LeftButton); self.assertEqual(self.r.dropped, 1)
        self.assertTrue(wait(lambda: self.s.air is None and self.s.image is not None and self.e.frames > n + 5)); self.assertEqual(self.win.open, 0)
    def test_cable_out_keeps_the_picture_but_not_control(self):
        self.on(); self.p.unplug(); self.assertTrue(wait(lambda: not self.s.live)); self.assertEqual(self.s.message, ""); self.assertIn("cable", self.w.message())
        self.click(50, 50); self.p.plugged = True; self.assertTrue(wait(lambda: self.s.live)); wait(lambda: False, .3); self.assertEqual(self.p.touches, [])
        self.click(50, 50); self.assertTrue(wait(lambda: len(self.p.touches) == 1))
    def test_locked_phone_hides_the_picture(self):
        self.on(); self.p.is_locked = True; self.assertTrue(wait(lambda: "locked" in self.s.message)); self.assertFalse(self.win.places[-1][-1])
        self.p.is_locked = False; self.assertTrue(wait(lambda: self.s.live)); self.assertTrue(self.win.places[-1][-1])
    def test_button_opens_mirroring_and_shows_the_code(self):
        self.p.labels = ["Screen Mirroring", "iPhone-Mirror"]; QTest.mouseClick(self.w.wifi, Qt.MouseButton.LeftButton)
        self.assertTrue(wait(lambda: len(self.p.touches) == 3)); self.assertTrue(wait(lambda: "1234" in self.w.message())); self.assertEqual(self.p.homes, 0)
        self.assertEqual([t[0]["y"] for t in self.p.touches], [2, 220, 320]); self.click(50, 50); self.assertTrue(wait(lambda: len(self.p.touches) == 4), "control must not wait for the code")
        self.on(); self.assertTrue(wait(lambda: self.p.homes == 2)); wait(lambda: False, 1.2); self.assertEqual(self.p.homes, 2, "a third press would leave the app"); self.assertNotIn("1234", self.w.message())
    def test_leaves_an_open_app_alone_when_the_menu_is_already_gone(self):
        self.p.menu = 0; self.p.labels = ["Screen Mirroring", "iPhone-Mirror"]; QTest.mouseClick(self.w.wifi, Qt.MouseButton.LeftButton)
        self.assertTrue(wait(lambda: len(self.p.touches) == 3)); self.on(); wait(lambda: False, 1.5); self.assertEqual(self.p.homes, 0)
    def test_a_button_redrawn_while_the_menu_opens_is_looked_up_again(self):
        self.p.labels = ["Screen Mirroring", "iPhone-Mirror"]; self.p.stale = 2; QTest.mouseClick(self.w.wifi, Qt.MouseButton.LeftButton)
        self.assertTrue(wait(lambda: len(self.p.touches) == 3)); self.assertEqual([t[0]["y"] for t in self.p.touches], [2, 220, 320]); self.assertEqual(self.p.stale, 0)
    def test_tries_the_menu_again_only_when_it_is_stuck(self):
        with mock.patch.object(engine, "NUDGE", .6):
            self.p.labels = ["Screen Mirroring", "iPhone-Mirror"]; go = lambda: QTest.mouseClick(self.w.wifi, Qt.MouseButton.LeftButton)
            go(); self.assertTrue(wait(lambda: len(self.p.touches) == 5, 9)); self.assertEqual(self.p.touches[3], self.p.touches[2]); wait(lambda: False, 1.5); self.assertEqual(len(self.p.touches), 5)
            self.p.touches.clear(); self.p.labels.append("AirPlay Password"); go(); wait(lambda: len(self.p.touches) == 3); wait(lambda: False, 3); self.assertEqual(len(self.p.touches), 3, "must leave the password prompt alone")
            self.p.touches.clear(); self.p.labels.pop(); go(); wait(lambda: len(self.p.touches) == 3); self.click(50, 50); wait(lambda: False, 3); self.assertEqual(len(self.p.touches), 4, "must stop once the user acts")
    def test_closes_the_failure_alert_and_starts_over(self):
        good = ["Screen Mirroring", "iPhone-Mirror"]; alert = ["Unable to connect to “iPhone-Mirror”.", "OK"]
        def touched(steps):
            if self.p.labels == alert and steps[0]["y"] == 320: self.p.labels = list(good)      # OK is the second label
        self.p.on_touch = touched; self.p.labels = list(alert); QTest.mouseClick(self.w.wifi, Qt.MouseButton.LeftButton)      # left over from last time
        self.assertTrue(wait(lambda: self.e.nudges, 15)); self.assertEqual([t[0]["y"] for t in self.p.touches][-3:], [2, 220, 320])
        with mock.patch.object(engine, "NUDGE", .4):      # and when it appears after our tap, even if it never gets better
            self.p.labels = list(alert); self.e.nudges = [0, 0]; self.p.on_touch = lambda steps: None; quiet = [0, time.monotonic()]
            def still():
                if len(self.p.touches) != quiet[0]: quiet[:] = [len(self.p.touches), time.monotonic()]
                return time.monotonic() - quiet[1] > 7.0
            self.assertTrue(wait(still, 40), "must give up in the end"); self.assertEqual(self.e.nudges, [])
    def test_button_when_the_phone_cannot_see_the_pc(self):
        self.p.labels = ["Screen Mirroring"]; QTest.mouseClick(self.w.wifi, Qt.MouseButton.LeftButton)
        self.assertTrue(wait(lambda: "same Wi-Fi" in self.w.message(), 12)); self.click(50, 50); self.assertTrue(wait(lambda: len(self.p.touches) == 3))

class Rules(unittest.TestCase):
    def test_only_this_phone(self):
        a = airplay.arguments("1234", "AA:BB:CC:DD:EE:FF").split()
        for x in ("-restrict", "-reg", "-key"): self.assertIn(x, a)
        self.assertEqual((a[a.index("-allow") + 1], a.count("-allow"), a[a.index("-pin") + 1]), ("AA:BB:CC:DD:EE:FF", 1, "1234"))
    def test_no_phone_known_means_no_receiver(self):
        with mock.patch.object(airplay, "SETTINGS", airplay.ROOT / "logs/none.json"), mock.patch.object(airplay.Receiver, "_launch") as go:
            r = airplay.Receiver(); r.start()
            for bad in (None, "", "no -allow x", "AA:BB:CC:DD:EE"): r.allow(bad)
            wait(lambda: False, .8); r.stop(); go.assert_not_called(); self.assertIsNone(r.phone)
    def test_vulkan_is_borrowed_only_when_missing(self):
        import pathlib, tempfile
        with tempfile.TemporaryDirectory() as d:
            app, system, edge = (pathlib.Path(d) / n for n in ("app", "sys", "edge")); [x.mkdir(parents=True) for x in (app, system, edge / "159.0", edge / "160.0")]
            self.assertFalse(airplay.borrow_vulkan(app, system, [edge])); (edge / "159.0/vulkan-1.dll").write_bytes(b"old"); (edge / "160.0/vulkan-1.dll").write_bytes(b"new")
            (system / "vulkan-1.dll").write_bytes(b"s"); self.assertTrue(airplay.borrow_vulkan(app, system, [edge])); self.assertFalse((app / "vulkan-1.dll").exists())
            (system / "vulkan-1.dll").unlink(); self.assertTrue(airplay.borrow_vulkan(app, system, [edge])); self.assertEqual((app / "vulkan-1.dll").read_bytes(), b"new")
    def test_windows_11_file_is_set_aside_only_on_windows_10(self):
        import pathlib, tempfile
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); f = d / "d3dcompiler_47.dll"; f.write_bytes(b"new"); airplay.set_aside_windows_11_file(d, 26100); self.assertTrue(f.exists())
            airplay.set_aside_windows_11_file(d, 19045); self.assertFalse(f.exists()); self.assertEqual((d / "d3dcompiler_47.dll.windows11").read_bytes(), b"new"); airplay.set_aside_windows_11_file(d, 19045)
    def test_speaker_sound_is_on_and_not_counted_as_frames(self):
        self.assertIn("-as wasapi2sink", airplay.arguments("1234", "x"))
        with mock.patch.object(airplay, "SETTINGS", airplay.ROOT / "logs/none.json"): r = airplay.Receiver()
        r._parse([b"x:<wasapi2sink0> rendering object 1", b"x:<autovideosink_h264-actual-sink-d3d11video> rendering object 2"]); self.assertEqual(r.frames, 1)
        heard = []; r.sounding = heard.append; r._parse([b"x:<wasapi2sink1> READY to PAUSED", b"x:<autovideosink> PAUSED to READY", b"x:<wasapi2sink1> PLAYING to PAUSED, we are", b"x:<wasapi2sink1> PAUSED to READY, don't"]); self.assertEqual(heard, [True, False])
    def test_hears_the_receiver_through_the_pipe(self):
        with mock.patch.object(airplay, "SETTINGS", airplay.ROOT / "logs/none.json"): r = airplay.Receiver()
        code = "import os,time;f=open(os.environ['P'],'w');print('caps video/x-raw, width=(int)500, height=(int)1080, x',file=f,flush=True);[print('rendering object 1',file=f,flush=True) for _ in range(5)];time.sleep(1)"
        def launch(pipe): return subprocess.Popen([sys.executable, "-c", code], env=dict(os.environ, P=pipe))
        with mock.patch.object(r, "_launch", launch), mock.patch.object(airplay.win, "video_window", lambda pid: None): threading.Timer(1.5, r.stopping.set).start(); r._session()
        self.assertEqual((r.size, r.frames), ((500, 1080), 5)); before = threading.active_count()
        r.stopping.clear()
        with mock.patch.object(r, "_launch", lambda pipe: subprocess.Popen([sys.executable, "-c", "import time;time.sleep(9)"])), mock.patch.object(airplay.win, "video_window", lambda pid: None): threading.Timer(.5, r.stopping.set).start(); r._session()
        time.sleep(.3); self.assertLessEqual(threading.active_count(), before, "the listener must not be left waiting")
    def test_phone_id_among_log_lines(self):
        h = Helper()
        for text in ('{"EthernetAddress":"AA:BB:CC:DD:EE:FF","x":1}\n\n{"level":"info"}', '{\n  "EthernetAddress": "AA:BB:CC:DD:EE:FF",\n "x": 1\n}\n{"level":"warn"}'):
            with mock.patch.object(h, "_ios", return_value=text): self.assertEqual(h.airplay_id(), "AA:BB:CC:DD:EE:FF")
        with mock.patch.object(h, "_ios", return_value='{"level":"error"}'): self.assertIsNone(h.airplay_id())
    def test_reads_picture_size(self):
        m = airplay.SIZE.search(b"requested caps video/x-raw, format=(string)I420, width=(int)500, height=(int)1080, interlace"); self.assertEqual((m[1], m[2]), (b"500", b"1080"))

del App      # its own tests run from test_app
for name in [n for n in dir(Wifi) if n.startswith("test_") and n not in Wifi.__dict__]: setattr(Wifi, name, None)
if __name__ == "__main__": unittest.main()
