"""Talks to the WebDriverAgent helper on the iPhone, through the USB cable only."""
import http.client, json
from . import usbmux
PORT, VIDEO_PORT = 8100, 9100

class WdaError(Exception):
    pass

class Wda:
    def __init__(self, device_id):
        self.dev, self.conn, self.session = device_id, None, None
        self.size = (375, 812)

    def close(self):
        if self.conn: self.conn.close()
        self.conn = None

    def call(self, method, path, body=None, timeout=10):
        if self.conn is None:
            c = http.client.HTTPConnection("iphone")
            c.sock = usbmux.connect(PORT, self.dev); self.conn = c
        self.conn.sock.settimeout(timeout)
        try:
            self.conn.request(method, path, None if body is None else json.dumps(body), {"Content-Type": "application/json"})
            r = self.conn.getresponse(); data = r.read(); closing = r.will_close
        except Exception:
            self.close(); raise
        if closing: self.close()
        try: value = json.loads(data).get("value")
        except ValueError: raise WdaError(f"unreadable reply (HTTP {r.status})")
        if r.status != 200 or (isinstance(value, dict) and value.get("error")):
            v = value if isinstance(value, dict) else {}
            raise WdaError(f"{v.get('error', 'HTTP ' + str(r.status))}: {str(v.get('message', ''))[:200]}")
        return value

    def open_session(self):
        v = self.call("POST", "/session", {"capabilities": {"alwaysMatch": {"shouldWaitForQuiescence": False}}}, 20)
        self.session = "/session/" + v["sessionId"]
        self.call("POST", self.session + "/appium/settings", {"settings": {
            # Without this the helper inspects the whole screen for every finger movement (6.5 s per scroll in Settings).
            "snapshotMaxDepth": 1,
            "waitForIdleTimeout": 0, "animationCoolOffTimeout": 0, "mjpegScalingFactor": 100,
            "mjpegServerScreenshotQuality": 25, "mjpegServerFramerate": 60}})
        s = self.call("GET", self.session + "/wda/screen")["screenSize"]
        self.size = (min(s["width"], s["height"]), max(s["width"], s["height"]))

    def in_session(self, method, path, body=None, timeout=10):
        try:
            return self.call(method, self.session + path, body, timeout)
        except WdaError as e:
            # The phone did nothing in this case, so repeating once cannot double a tap.
            if "invalid session id" not in str(e): raise
        self.open_session()
        return self.call(method, self.session + path, body, timeout)

    def touch(self, steps):
        self.in_session("POST", "/actions", {"actions": [{"type": "pointer", "id": "finger1", "parameters": {"pointerType": "touch"}, "actions": steps}]}, 20)
    def keys(self, text): self.in_session("POST", "/wda/keys", {"value": list(text)}, 30)
    def home(self):
        # The Home press closes Search, which /wda/homescreen ignores; /wda/homescreen leaves the app switcher.
        self.in_session("POST", "/wda/performIoHidEvent", {"page": 0x0C, "usage": 0x40, "duration": 0.02})
        self.call("POST", "/wda/homescreen", {})
    def menu_or_home(self):
        """iOS names the Home Screen as the front app also while Control Center covers another app."""
        return self.in_session("GET", "/wda/activeAppInfo").get("bundleId") == "com.apple.springboard"
    def close_menu(self):
        """A single Home press. Over Control Center it closes only that; the app underneath stays open."""
        self.in_session("POST", "/wda/performIoHidEvent", {"page": 0x0C, "usage": 0x40, "duration": 0.02})
    def volume(self, step):
        """Press the phone's own volume button once: +1 up, -1 down."""
        self.in_session("POST", "/wda/performIoHidEvent", {"page": 0x0C, "usage": 0xE9 if step > 0 else 0xEA, "duration": 0.02})
    def settings(self, **s): self.in_session("POST", "/appium/settings", {"settings": s})
    def find(self, text, how="CONTAINS"):
        """Centre points of things on screen by label. how: CONTAINS, BEGINSWITH or ==."""
        out = []
        for e in self.in_session("POST", "/elements", {"using": "predicate string", "value": f"label {how} '{text}'"}, 15) or []:
            try: r = self.in_session("GET", f"/element/{next(iter(e.values()))}/rect")
            except WdaError as x:
                if "stale element" in str(x): continue      # redrawn since we found it, as while a menu slides in; look again
                raise
            if r["width"] and r["height"]: out.append((r["width"] * r["height"], r["x"] + r["width"] / 2, r["y"] + r["height"] / 2))
        return [(x, y) for _, x, y in sorted(out)]
    def locked(self): return bool(self.call("GET", "/wda/locked"))
    def turn(self):
        """Degrees to turn the always-portrait video so it is upright. (/orientation can't tell the two sideways ways apart.)"""
        return int(self.in_session("GET", "/rotation")["z"]) % 360
    def rotate(self, z):
        """Ask for a turn. The helper checks too soon and says it failed while the phone is still turning, so the caller looks at turn()."""
        try: self.in_session("POST", "/rotation", {"x": 0, "y": 0, "z": z})
        except WdaError as e:
            if "rotation" not in str(e): raise
