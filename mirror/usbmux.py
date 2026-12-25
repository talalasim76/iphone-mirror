"""Open TCP connections to ports on a USB-connected iPhone. Standard library only."""
import plistlib, socket, struct

def _recvn(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c: raise ConnectionError("usbmux closed the connection")
        b += c
    return b

def _req(s, msg):
    p = plistlib.dumps({"ClientVersionString": "iphone-mirror", "ProgName": "iphone-mirror", **msg})
    s.sendall(struct.pack("<IIII", len(p) + 16, 1, 8, 1) + p)
    n = struct.unpack("<IIII", _recvn(s, 16))[0]
    return plistlib.loads(_recvn(s, n - 16))

def _open():
    s = socket.create_connection(("127.0.0.1", 27015), timeout=5)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return s

def usb_device_id():
    with _open() as s:
        for d in _req(s, {"MessageType": "ListDevices"}).get("DeviceList", []):
            if d["Properties"].get("ConnectionType") == "USB": return d["DeviceID"]
    raise ConnectionError("no iPhone on USB")

def ios_version(device_id):
    """(16, 7, 16), or None if the phone doesn't say."""
    try:
        with connect(62078, device_id) as s:
            s.settimeout(5); m = plistlib.dumps({"Label": "iphone-mirror", "Request": "GetValue", "Key": "ProductVersion"}); s.sendall(struct.pack(">I", len(m)) + m)
            return tuple(int(n) for n in plistlib.loads(_recvn(s, struct.unpack(">I", _recvn(s, 4))[0]))["Value"].split("."))
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException): return None

def service_stuck(device_id):
    """True when Apple's USB service on the PC hangs up by itself, without asking the phone (it answers for any port when healthy)."""
    try: connect(62078, device_id).close()
    except ConnectionRefusedError: return False
    except OSError: return True
    return False

def connect(port, device_id=None):
    dev = usb_device_id() if device_id is None else device_id
    s = _open()
    r = _req(s, {"MessageType": "Connect", "DeviceID": dev, "PortNumber": socket.htons(port)})
    if r.get("Number") != 0:
        s.close(); raise ConnectionRefusedError(f"iPhone port {port} refused (code {r.get('Number')})")
    return s
