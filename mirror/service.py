"""Restart Apple's USB service when it is stuck. Windows asks the user for permission every time; the app itself never runs as admin."""
import base64, logging, os, subprocess, time, winreg
log = logging.getLogger("mirror")
POWERSHELL = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DONE, DECLINED, FAILED = 0, 5, 1
APPLE, ITUNES = "Apple Mobile Device Service", "https://www.apple.com/itunes/"

def installed(name=APPLE):
    try: winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{name}")); return True
    except OSError: return False

# A stuck service can take a minute to close. Starting it before the old one is gone does nothing, so wait for that first.
ADMIN = """
$n = 'Apple Mobile Device Service'
$p = Get-Process AppleMobileDeviceService -ErrorAction SilentlyContinue
if ($p) { Stop-Process -Id $p.Id -Force; for ($i = 0; $i -lt 90 -and (Get-Process -Id $p.Id -ErrorAction SilentlyContinue); $i++) { Start-Sleep 1 } }
if ($p -and (Get-Process -Id $p.Id -ErrorAction SilentlyContinue)) { exit 1 }
for ($i = 0; $i -lt 15 -and (Get-Service $n).Status -ne 'Running'; $i++) { Start-Service $n -ErrorAction SilentlyContinue; Start-Sleep 1 }
if ((Get-Service $n).Status -eq 'Running') { exit 0 } else { exit 1 }
"""
def encoded(script): return base64.b64encode(script.encode("utf-16-le")).decode()
ASK = f"""
try {{ $p = Start-Process '{POWERSHELL}' -Verb RunAs -WindowStyle Hidden -PassThru -Wait -ErrorAction Stop -ArgumentList '-NoProfile -EncodedCommand {encoded(ADMIN)}' }} catch {{ exit {DECLINED} }}
exit $p.ExitCode
"""

def restart(stopping, limit=200):
    """Blocks until it is done. Returns DONE, DECLINED or FAILED."""
    p = subprocess.Popen([POWERSHELL, "-NoProfile", "-EncodedCommand", encoded(ASK)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    end = time.monotonic() + limit
    while p.poll() is None:
        if stopping.wait(0.3) or time.monotonic() > end: return FAILED
    log.info("usb: service restart ended with %s", p.returncode)
    return p.returncode if p.returncode in (DONE, DECLINED) else FAILED
