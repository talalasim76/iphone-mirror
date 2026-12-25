"""Ask every USB hub what is really plugged into each port (read-only, no admin). Windows' device list can lag behind when a driver hangs."""
import ctypes as C, struct, subprocess
from ctypes import wintypes as W
k = C.WinDLL("kernel32", use_last_error=True)
k.CreateFileW.restype = W.HANDLE; k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
k.DeviceIoControl.argtypes = [W.HANDLE, W.DWORD, C.c_void_p, W.DWORD, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]; k.CloseHandle.argtypes = [W.HANDLE]
STATUS = ["empty", "connected", "failed to start", "general failure", "too much current", "not enough power", "not enough bandwidth", "hub nested too deep", "in legacy hub", "starting", "resetting"]
def ask(h, code, buf):
    n = W.DWORD(); b = C.create_string_buffer(bytes(buf), len(buf))
    return b.raw if k.DeviceIoControl(h, code, b, len(b), b, len(b), C.byref(n), None) else None
ids = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-PnpDevice -PresentOnly -Class USB | Where-Object { $_.FriendlyName -match 'Hub' } | ForEach-Object { $_.InstanceId }"], capture_output=True, text=True).stdout.split("\n")
for i in filter(None, map(str.strip, ids)):
    h = k.CreateFileW("\\\\?\\" + i.replace("\\", "#") + "#{f18a0e88-c30c-11d0-8815-00a0c906bed8}", 0x40000000, 2, None, 3, 0, None)
    if h in (None, W.HANDLE(-1).value): print("could not open", i.split("\\")[1], C.get_last_error()); continue
    info = ask(h, 0x220408, bytes(80)); ports = info[6] if info else 0
    print(i.split("\\")[1], "ports:", ports)
    for p in range(1, ports + 1):
        r = ask(h, 0x220448, struct.pack("<I", p) + bytes(400))           # port, 18-byte device descriptor, config, speed, is hub, address, open pipes, status
        if not r: print("  port", p, "no answer", C.get_last_error()); continue
        vid, pid = struct.unpack_from("<HH", r, 12); speed, status, pipes = r[23], struct.unpack_from("<I", r, 31)[0], struct.unpack_from("<I", r, 27)[0]
        if status: print(f"  port {p}: {STATUS[status] if status < len(STATUS) else status} {vid:04x}:{pid:04x} speed {speed} open pipes {pipes}{'   <- iPhone' if vid == 0x05AC else ''}")
    k.CloseHandle(h)
