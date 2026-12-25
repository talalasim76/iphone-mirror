"""A stand-in iPhone on 127.0.0.1: answers like the helper and streams JPEGs, and can be unplugged, locked or broken."""
import http.server, json, socket, socketserver, threading, time
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage

def jpeg(w, h, colour="red"):
    i = QImage(w, h, QImage.Format.Format_RGB32); i.fill(QColor(colour)); b = QBuffer(); b.open(QIODevice.OpenModeFlag.WriteOnly); i.save(b, "JPG", 40); return bytes(b.data())

class FakePhone:
    def __init__(self):
        self.volume = ""; self.steal = False; self.plugged = True; self.is_locked = False; self.turn = 0; self.fixed = False; self.asked_turns = []; self.picture = jpeg(1125, 2436)
        self.touches, self.typed, self.homes, self.sessions, self.delay, self.valid, self.keys_fail = [], [], 0, 0, 0, None, False; self.menu = 2      # Home presses that close the open menus
        self.on_touch = lambda steps: None; self.labels, self.looked, self.stale = [], [], 0; self.conns = set(); me = self
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(s, *a): pass
            def reply(s, v, st=200):
                b = json.dumps({"value": v}).encode(); s.send_response(st); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
            def go(s):
                n = int(s.headers.get("Content-Length") or 0); body = json.loads(s.rfile.read(n) or b"{}") if n else {}; p = s.path
                if p == "/status": return s.reply({"ready": True})
                if p == "/wda/locked": return s.reply(me.is_locked)
                if p.endswith("/wda/activeAppInfo"): return s.reply({"bundleId": "com.apple.springboard" if me.homes < me.menu else "com.example.app"})
                if p == "/wda/homescreen": return s.reply(None)
                if p == "/session": me.sessions += 1; me.valid = f"S{me.sessions}"; v = me.valid; me.valid = "other" if me.steal else v; return s.reply({"sessionId": v})
                if not p.startswith(f"/session/{me.valid}/"): return s.reply({"error": "invalid session id", "message": "gone"}, 404)
                p = p.split("/", 3)[3]
                if p == "wda/screen": return s.reply({"screenSize": {"width": 375, "height": 812}})
                if p == "rotation" and body:                 # like the real helper: says no at once, turns a moment later
                    me.asked_turns.append(body["z"])
                    if not me.fixed: threading.Timer(.4, lambda z=body["z"]: setattr(me, "turn", z)).start()
                    return s.reply({"error": "invalid element state", "message": "The current rotation cannot be set to"}, 400)
                if p == "rotation": return s.reply({"x": 0, "y": 0, "z": me.turn})
                if p == "wda/performIoHidEvent": me.homes += body["usage"] == 0x40; me.volume += {0xE9: "+", 0xEA: "-"}.get(body["usage"], ""); time.sleep(me.delay); return s.reply(None)
                if p == "actions": time.sleep(me.delay); me.touches.append(body["actions"][0]["actions"]); me.on_touch(me.touches[-1]); return s.reply(None)
                if p == "elements": me.looked.append(body["value"]); _, how, q = body["value"].split(" ", 2); q = q.strip("'"); return s.reply([{"ELEMENT": str(i)} for i, t in enumerate(me.labels) if (t == q if how == "==" else t.startswith(q) if how == "BEGINSWITH" else q in t)])
                if p.startswith("element/") and me.stale: me.stale -= 1; return s.reply({"error": "stale element reference", "message": "stale element reference: not in the current view"}, 404)
                if p.startswith("element/"): return s.reply({"x": 100, "y": 100 * int(p.split("/")[1]) + 200, "width": 60, "height": 40})
                if p == "wda/keys":
                    if me.keys_fail: return s.reply({"error": "invalid element state", "message": "no keyboard"}, 400)
                    time.sleep(me.delay); me.typed.append("".join(body["value"])); return s.reply(None)
                return s.reply({})
            do_GET = do_POST = go
        class V(socketserver.BaseRequestHandler):
            def handle(s):
                try:
                    s.request.recv(4096); s.request.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace; boundary=--B\r\n\r\n")
                    while me.plugged: b = me.picture; s.request.sendall(b"--B\r\nContent-type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(b) + b + b"\r\n\r\n"); time.sleep(.03)
                except OSError: pass
        class T(socketserver.ThreadingTCPServer): daemon_threads = True; allow_reuse_address = False
        self.servers = {8100: T(("127.0.0.1", 0), H), 9100: T(("127.0.0.1", 0), V)}
        for s in self.servers.values(): threading.Thread(target=s.serve_forever, args=(.05,), daemon=True).start()
    def usb_device_id(self):
        if not self.plugged: raise ConnectionError("no iPhone on USB")
        return 1
    def connect(self, port, device_id=None):
        self.usb_device_id(); s = socket.create_connection(self.servers[port].server_address, 3); self.conns.add(s); return s
    def unplug(self):
        self.plugged = False
        for s in list(self.conns):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.conns.clear()
    def close(self):
        self.unplug()
        for s in self.servers.values(): s.shutdown(); s.server_close()
