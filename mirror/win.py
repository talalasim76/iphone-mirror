"""The few Windows calls the app needs: show another program's live picture in our window, and end that program with ours."""
import ctypes as C, ctypes.wintypes as W
u, k, d = C.WinDLL("user32"), C.WinDLL("kernel32"), C.WinDLL("dwmapi")
ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u.EnumWindows.argtypes = [ENUM, W.LPARAM]; u.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
u.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, C.c_int]; u.IsWindow.argtypes = u.IsWindowVisible.argtypes = u.IsIconic.argtypes = [W.HWND]
u.GetClientRect.argtypes = [W.HWND, C.POINTER(W.RECT)]; u.ShowWindowAsync.argtypes = [W.HWND, C.c_int]; u.SetWindowPos.argtypes = [W.HWND, W.HWND] + [C.c_int] * 4 + [W.UINT]
u.GetWindowLongPtrW.argtypes = [W.HWND, C.c_int]; u.GetWindowLongPtrW.restype = C.c_ssize_t
u.SetWindowLongPtrW.argtypes = [W.HWND, C.c_int, C.c_ssize_t]; u.SetWindowLongPtrW.restype = C.c_ssize_t
k.CreateJobObjectW.restype = W.HANDLE; k.CreateJobObjectW.argtypes = [C.c_void_p, W.LPCWSTR]
k.SetInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]; k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
NOACTIVATE, FRAMECHANGED, ASYNC, NOZORDER = 0x10, 0x20, 0x4000, 0x04
AWAY = -20000        # the receiver's own window waits here, off every monitor

def video_window(pid):
    """The window a GStreamer video sink opened in this process, or None."""
    found = []
    def each(h, _):
        p = W.DWORD(); u.GetWindowThreadProcessId(h, C.byref(p))
        if p.value == pid and u.IsWindowVisible(h):
            name = C.create_unicode_buffer(64); u.GetClassNameW(h, name, 64)
            if name.value.upper().startswith("GST"): found.append(h)
        return True
    u.EnumWindows(ENUM(each), 0); return found[0] if found else None

def tuck_away(h, w, ht):
    """No frame, no taskbar button, never focused, off screen. It must stay 'shown', or Windows stops drawing it."""
    u.ShowWindowAsync(h, 0)
    u.SetWindowLongPtrW(h, -16, 0x90000000 - (1 << 32)); u.SetWindowLongPtrW(h, -20, 0x80 | 0x08000000)
    u.SetWindowPos(h, None, AWAY, 0, w, ht, NOACTIVATE | FRAMECHANGED | NOZORDER | ASYNC); u.ShowWindowAsync(h, 4)

def resize(h, w, ht): u.SetWindowPos(h, None, AWAY, 0, w, ht, NOACTIVATE | NOZORDER | ASYNC)
def size(h): r = W.RECT(); u.GetClientRect(h, C.byref(r)); return r.right, r.bottom
def minimized(h): return bool(u.IsIconic(h))
def on_top(yes, picture, frame):
    """Each window separately: Windows doesn't reliably take the other one along. The frame goes last, so it stays above the picture."""
    for h in (picture, frame): u.SetWindowPos(h, -1 if yes else -2, 0, 0, 0, 0, NOACTIVATE | 0x3 | 0x200)
def exists(h): return bool(u.IsWindow(h))

class _Props(C.Structure):
    _pack_ = 1
    _fields_ = [("flags", W.DWORD), ("dst", W.RECT), ("src", W.RECT), ("opacity", C.c_ubyte), ("visible", W.BOOL), ("client_only", W.BOOL)]
d.DwmRegisterThumbnail.argtypes = [W.HWND, W.HWND, C.POINTER(C.c_void_p)]; d.DwmUpdateThumbnailProperties.argtypes = [C.c_void_p, C.POINTER(_Props)]; d.DwmUnregisterThumbnail.argtypes = [C.c_void_p]

class LivePicture:
    """Windows itself copies the source window into ours on the graphics card. Our window still gets every mouse event."""
    def __init__(self, ours, source):
        self.id = C.c_void_p(); self.ok = d.DwmRegisterThumbnail(ours, source, C.byref(self.id)) == 0
    def place(self, x, y, w, h, visible):
        if not self.ok: return
        p = _Props(flags=0x1 | 0x8 | 0x10, dst=W.RECT(x, y, x + w, y + h), visible=visible, client_only=True)
        self.ok = d.DwmUpdateThumbnailProperties(self.id, C.byref(p)) == 0
    def close(self):
        if self.id: d.DwmUnregisterThumbnail(self.id)
        self.id = C.c_void_p(); self.ok = False

class _Limits(C.Structure):
    _fields_ = [("a", C.c_int64 * 2), ("flags", W.DWORD), ("b", C.c_size_t * 2), ("c", W.DWORD), ("d", C.c_size_t), ("e", W.DWORD * 2), ("io", C.c_uint64 * 6), ("f", C.c_size_t * 4)]

def end_with_us(process_handle):
    """If our app crashes or is killed, Windows ends the receiver too. Keep the returned handle."""
    job = k.CreateJobObjectW(None, None); lim = _Limits(flags=0x2000)
    if not (k.SetInformationJobObject(job, 9, C.byref(lim), C.sizeof(lim)) and k.AssignProcessToJobObject(job, process_handle)): return None
    return job
