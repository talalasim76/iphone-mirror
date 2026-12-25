"""Splits the helper's video stream into JPEG pictures."""
class MjpegParser:
    LIMIT = 16_000_000
    def __init__(self):
        self.buf = bytearray(); self.count = 0
    def feed(self, data):
        """Add bytes; return the newest complete picture (older ones are skipped to avoid lag) or None."""
        self.buf += data; newest = None
        while True:
            head = self.buf.lower().find(b"content-length:") if len(self.buf) < 4096 else self.buf[:4096].lower().find(b"content-length:")
            if head < 0: break
            end = self.buf.find(b"\r\n\r\n", head)
            if end < 0: break
            size = int(self.buf[head + 15:self.buf.find(b"\r\n", head)])
            if not 0 < size < self.LIMIT: raise ValueError("bad picture size in video stream")
            if len(self.buf) < end + 4 + size: break
            newest = bytes(self.buf[end + 4:end + 4 + size]); self.count += 1
            del self.buf[:end + 4 + size]
        if len(self.buf) > self.LIMIT: raise ValueError("video stream out of step")
        return newest
