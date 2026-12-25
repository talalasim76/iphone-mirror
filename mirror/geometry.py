"""Pure maths: where the picture sits in the window, and which phone point a window position means."""

def fit(width, height, content_w, content_h):
    """Largest centred (x, y, w, h) with the content's aspect ratio inside width x height."""
    if min(width, height, content_w, content_h) <= 0:
        return 0.0, 0.0, 0.0, 0.0
    s = min(width / content_w, height / content_h)
    w, h = content_w * s, content_h * s
    return (width - w) / 2, (height - h) / 2, w, h

def to_phone(px, py, rect, phone_w, phone_h, clamp=False):
    """Window position -> phone points, or None when outside the picture (unless clamp)."""
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return None
    u, v = (px - x) / w, (py - y) / h
    if not clamp and not (0 <= u <= 1 and 0 <= v <= 1):
        return None
    return (min(max(u * phone_w, 0.5), phone_w - 0.5), min(max(v * phone_h, 0.5), phone_h - 0.5))

def to_window(x, y, rect, phone_w, phone_h):
    """Phone points -> window position (inverse of to_phone)."""
    return rect[0] + x / phone_w * rect[2], rect[1] + y / phone_h * rect[3]
