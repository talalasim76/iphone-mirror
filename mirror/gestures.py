"""Pure functions turning mouse input into touch steps for the helper app."""
DOWN, UP = {"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}
MAX_DRAG_MS = 1500      # a slow drag is replayed no slower than this
MAX_POINTS = 24
MIN_STEP = 0.016        # measured on the phone: with positions every 8 ms, as mice report them, iOS ignores fast flicks

def _move(x, y, ms=0):
    return {"type": "pointerMove", "duration": int(ms), "x": round(x, 2), "y": round(y, 2)}

def _pause(ms):
    return {"type": "pause", "duration": int(ms)}

def _settle(x, y, ms):
    """Hold still before lifting. iOS judges speed from finger movement, so a plain pause would still
    coast; tiny back-and-forth moves tell it the finger has stopped."""
    n = max(4, min(10, round(ms / 25)))
    return [_move(x, y + (0.4 if i % 2 == 0 else 0), 25) for i in range(n)]

def tap(x, y):
    return [_move(x, y), DOWN, _pause(20), UP]

def long_press(x, y, ms=700):
    return [_move(x, y), DOWN, _pause(ms), UP]

def _thin(points):
    """Positions at least MIN_STEP apart, keeping the exact start and end."""
    kept = [points[0]]
    for p in points[1:-1]:
        if p[0] - kept[-1][0] >= MIN_STEP: kept.append(p)
    if len(kept) > 1 and points[-1][0] - kept[-1][0] < MIN_STEP: kept.pop()
    kept.append(points[-1])
    if len(kept) > MAX_POINTS:
        step = (len(kept) - 1) / (MAX_POINTS - 1); kept = [kept[round(i * step)] for i in range(MAX_POINTS)]
    return kept

def drag(points):
    """points: [(seconds, x, y), ...] as recorded; replayed with the same timing, so flicks still flick."""
    end = len(points) - 1                          # where the mouse arrived at its last position
    while end > 1 and points[end - 1][1:] == points[-1][1:]: end -= 1
    rest = points[-1][0] - points[end][0]          # and how long it stayed there before letting go
    path = _thin(points[:end + 1])
    k = min(1.0, MAX_DRAG_MS / max(1.0, 1000 * (points[-1][0] - points[0][0])))
    steps = [_move(*path[0][1:]), DOWN]
    for (t0, x0, y0), (t1, x1, y1) in zip(path, path[1:]):
        ms = max(1, round(1000 * (t1 - t0) * k))
        steps.append(_pause(ms) if (x0, y0) == (x1, y1) else _move(x1, y1, ms))
    if rest >= 0.06: steps += _settle(*path[-1][1:], 1000 * rest * k)
    return steps + [UP]

IGNORED = 28.0          # measured on the phone: iOS swallows about this much of each scroll before the page moves

def scroll(x, y, dx, dy, w, h):
    """Move the content by (dx, dy) points with one finger near (x, y), staying off the edges iOS reserves."""
    dx, dy = (d + (IGNORED if d > 0 else -IGNORED) if d else 0 for d in (dx, dy))
    mx, my = 24.0, min(70.0, h * 0.18)
    def axis(pos, d, lo, hi):
        d = max(-(hi - lo), min(hi - lo, d))
        start = min(max(pos, lo), hi)
        if start + d > hi: start = hi - d
        if start + d < lo: start = lo - d
        return start, start + d
    x0, x1 = axis(x, dx, mx, w - mx)
    y0, y1 = axis(y, dy, my, h - my)
    return [_move(x0, y0), DOWN, _move(x1, y1, 120), *_settle(x1, y1, 100), UP]

def control_center(w, h):
    """Down from the top right corner, the way iPhones without a Home button open it."""
    return [_move(w - 25, 2), DOWN, *[_move(w - 25, 2 + 30 * i, 20) for i in range(1, 14)], UP]

def app_switcher(w, h):
    # iOS ignores one long move from the edge; it needs many small ones, then a hold.
    n, top = 15, h * 0.6
    ups = [_move(w / 2, h - 1 + (top - h + 1) * i / n, 35) for i in range(1, n + 1)]
    return [_move(w / 2, h - 1), DOWN, *ups, _pause(800), UP]
