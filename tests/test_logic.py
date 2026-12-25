import random, unittest
from mirror import geometry as g, gestures
from mirror.helper import explain
from mirror.mjpeg import MjpegParser

class Geometry(unittest.TestCase):
    def test_round_trip_any_size_and_orientation(self):
        rnd = random.Random(1)
        for _ in range(3000):
            pw, ph = rnd.choice([(375, 812), (812, 375)]); r = g.fit(rnd.randint(200, 3000), rnd.randint(200, 2000), pw, ph)
            self.assertAlmostEqual(r[2] / r[3], pw / ph, 6); x, y = rnd.uniform(1, pw - 1), rnd.uniform(1, ph - 1)
            a, b = g.to_phone(*g.to_window(x, y, r, pw, ph), r, pw, ph); self.assertAlmostEqual(a, x, 6); self.assertAlmostEqual(b, y, 6)
    def test_black_borders_are_not_the_phone(self):
        r = g.fit(1000, 500, 375, 812); self.assertIsNone(g.to_phone(5, 250, r, 375, 812)); self.assertEqual(g.to_phone(5, 250, r, 375, 812, True)[0], .5)

class Gestures(unittest.TestCase):
    def check(self, steps, w, h):
        self.assertEqual([s["type"] for s in steps].count("pointerDown"), 1); self.assertEqual(steps[-1]["type"], "pointerUp")
        for s in steps:
            if s["type"] == "pointerMove": self.assertTrue(0 <= s["x"] <= w and 0 <= s["y"] <= h, s)
    def test_scroll_direction_and_bounds(self):
        rnd = random.Random(2)
        for w, h in [(375, 812), (812, 375)]:
            for _ in range(2000):
                dy = rnd.uniform(-3000, 3000); s = gestures.scroll(rnd.uniform(0, w), rnd.uniform(0, h), 0, dy, w, h); self.check(s, w, h)
                m = [q for q in s if q["type"] == "pointerMove"]; self.assertGreaterEqual((m[1]["y"] - m[0]["y"]) * dy, 0)
    def test_drag_keeps_timing_and_is_capped(self):
        s = gestures.drag([(0, 10, 10), (.1, 50, 50), (.2, 90, 90)]); self.check(s, 375, 812); self.assertEqual(sum(q.get("duration", 0) for q in s), 200)
        s = gestures.drag([(i * .1, 10 + i, 10) for i in range(80)]); self.assertLessEqual(len(s), 27); self.assertLessEqual(sum(q.get("duration", 0) for q in s), 1530)
        self.assertEqual((s[-2]["x"], s[-2]["y"]), (89, 10))

    def test_fast_flicks_are_not_sent_too_densely(self):
        for hz in (60, 125, 500, 1000):
            for ms in (30, 80, 200):
                n = max(2, ms * hz // 1000); pts = [(i / hz, 187, 600 - 120 * i / n) for i in range(n + 1)]; s = gestures.drag(pts + [(pts[-1][0] + .004, 187, 480)]); moves = [q for q in s if q["type"] == "pointerMove"][1:]
                self.assertEqual((s[0]["y"], moves[-1]["y"], s[-1]), (600, 480, gestures.UP)); self.assertAlmostEqual(sum(q["duration"] for q in moves), 1000 * n / hz, delta=len(moves)); self.assertNotIn("pause", [q["type"] for q in s])
                if len(moves) > 1: self.assertGreaterEqual(min(q["duration"] for q in moves), 15, (hz, ms))
    def test_stopping_before_letting_go_does_not_coast(self):
        s = gestures.drag([(0, 100, 500), (.02, 100, 450), (.04, 100, 400), (.3, 100, 400)]); self.assertGreaterEqual(len([q for q in s if q["type"] == "pointerMove" and abs(q["y"] - 400) < 1]), 5)

class Stream(unittest.TestCase):
    def test_any_chunking_and_newest_only(self):
        pics = [bytes([i]) * (500 + i * 37) for i in range(1, 30)]
        raw = b"HTTP/1.0 200 OK\r\n\r\n" + b"".join(b"--B\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(p) + p + b"\r\n\r\n" for p in pics)
        for n in (1, 7, 100, 4096): 
            q = MjpegParser(); got = [x for i in range(0, len(raw), n) if (x := q.feed(raw[i:i + n]))]; self.assertEqual(q.count, 29); self.assertEqual(got[-1], pics[-1]); self.assertTrue(set(got) <= set(pics))
        q = MjpegParser(); self.assertEqual(q.feed(raw), pics[-1])
    def test_nonsense_is_rejected(self):
        with self.assertRaises(ValueError): MjpegParser().feed(b"Content-Length: 99999999999\r\n\r\n")

class Messages(unittest.TestCase):
    def test_reasons(self):
        self.assertIn("Unlock", explain("because the device was not, or could not be, unlocked"))
        self.assertIn("Sideloadly", explain("it has an invalid code signature, inadequate entitlements or its profile has not been explicitly trusted by the user"))
if __name__ == "__main__": unittest.main()
