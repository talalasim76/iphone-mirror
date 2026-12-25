"""Builds dist/iPhone Mirror.exe: one file that needs no Python and no installing. Run it with the project's own Python:

    .venv\\Scripts\\python packaging\\build.py

It uses the C# compiler that is part of Windows. Nothing is downloaded."""
import hashlib, os, shutil, subprocess, sys, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; HERE = ROOT / "packaging"; WORK, DIST = ROOT / "build", ROOT / "dist"; STAGE = WORK / "app"
BASE = Path(sys.base_prefix); SITE = ROOT / ".venv/Lib/site-packages"; UXPLAY = ROOT / "vendor/uxplay/uxplay-windows.zip"
CSC = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
NO_LIB = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "site-packages", "__pycache__", "lib2to3", "venv", "pydoc_data"}
# Not ours to pass on, and not needed: Windows has its own shader compiler, and Bonjour installs its own dnssd.dll.
NOT_UXPLAY = {"d3dcompiler_47.dll", "dnssd.dll", "compile_commands.json"}
QT = ["__init__.py", "_config.py", "_git_pyside_version.py", "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd", "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "pyside6.abi3.dll", "plugins/platforms/qwindows.dll", "plugins/imageformats/qjpeg.dll", "plugins/imageformats/qico.dll", "plugins/styles/qmodernwindowsstyle.dll"]

def copy(src, dst): dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, dst)
def tree(src, dst): shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyi", "*.pdb"), copy_function=shutil.copyfile)
def write_zip(path, files, method=zipfile.ZIP_DEFLATED):
    """Same input, same bytes: names sorted, dates fixed."""
    with zipfile.ZipFile(path, "w", method, compresslevel=6) as z:
        for name, f in sorted(files):
            i = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)); i.compress_type = method; z.writestr(i, f.read_bytes(), compresslevel=6)

def stage():
    shutil.rmtree(WORK, ignore_errors=True); STAGE.mkdir(parents=True); DIST.mkdir(exist_ok=True)
    v = f"python{sys.version_info.major}{sys.version_info.minor}"
    for n in ("python.exe", "pythonw.exe", v + ".dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"): copy(BASE / n, STAGE / n)
    copy(BASE / "LICENSE.txt", STAGE / "licenses/Python.txt")
    for f in (BASE / "DLLs").iterdir():
        if f.suffix in (".pyd", ".dll") and not f.name.startswith(("_test", "_tkinter", "tcl", "tk", "_ctypes_test", "xxlimited")): copy(f, STAGE / "DLLs" / f.name)
    lib = [f for f in (BASE / "Lib").rglob("*.py") if not NO_LIB & set(f.relative_to(BASE / "Lib").parts)]
    write_zip(STAGE / (v + ".zip"), [(f.relative_to(BASE / "Lib").as_posix(), f) for f in lib])
    (STAGE / (v + "._pth")).write_text(f"{v}.zip\nDLLs\nlib\n.\n")                    # look nowhere else, whatever Python the PC may have
    for n in QT: copy(SITE / "PySide6" / n, STAGE / "lib/PySide6" / n)
    for f in (SITE / "PySide6").glob("*140*.dll"): copy(f, STAGE / "lib/PySide6" / f.name)
    tree(SITE / "shiboken6", STAGE / "lib/shiboken6"); tree(ROOT / "mirror", STAGE / "mirror"); tree(HERE / "licenses", STAGE / "licenses/more")
    copy(ROOT / "vendor/go-ios/bin/ios.exe", STAGE / "vendor/go-ios/bin/ios.exe")
    with zipfile.ZipFile(UXPLAY) as z:                                                 # from the untouched download, never from the copy in use
        for i in z.infolist():
            if not i.is_dir() and i.filename.lower() not in NOT_UXPLAY: z.extract(i, STAGE / "vendor/uxplay/app")

def check():
    """Nothing personal may get in."""
    names = [f.relative_to(STAGE).as_posix() for f in STAGE.rglob("*") if f.is_file()]
    bad = [n for n in names if n.endswith((".pem", ".log", ".ini", ".plist", ".dmg", ".mobileprovision", ".msi")) or n.split("/")[-1] in ("wifi.json", "paired.txt")]
    me = [w.encode() for w in {os.environ["USERNAME"], os.environ["COMPUTERNAME"]} if len(w) > 3]
    bad += [f"{f.relative_to(STAGE)} (names this PC)" for f in (STAGE / "mirror").rglob("*") if f.is_file() and any(w in f.read_bytes() for w in me)]
    if bad: sys.exit(f"left out on purpose, but found: {bad}")
    return names

def pack(names):
    payload = WORK / "app.zip"; write_zip(payload, [(n, STAGE / n) for n in names]); digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    (WORK / "id.txt").write_text(digest[:16]); exe = DIST / "iPhone Mirror.exe"
    refs = [f"/r:{n}.dll" for n in ("System", "System.Core", "System.Drawing", "System.Windows.Forms", "System.IO.Compression", "System.IO.Compression.FileSystem")]
    subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001", *refs, f"/win32icon:{ROOT / 'iphone_mirror.ico'}", f"/win32manifest:{HERE / 'app.manifest'}",
        f"/resource:{payload},app", f"/resource:{WORK / 'id.txt'},id", f"/out:{exe}", str(HERE / "launcher.cs")], check=True)
    print(f"{exe} {exe.stat().st_size / 1e6:.0f} MB, {len(names)} files inside, sha256 {hashlib.sha256(exe.read_bytes()).hexdigest()}")

if __name__ == "__main__": stage(); pack(check())
