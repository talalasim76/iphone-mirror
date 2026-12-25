"""Repackage Appium's WebDriverAgent zip as an unsigned IPA that iloader can sign.

- leaves out debug symbols (*.dSYM), which break some signers
- makes the inner test bundle's ID extend the main app's ID, which iloader requires
"""
import plistlib, sys, zipfile
src, dst = sys.argv[1:3]
APP = "WebDriverAgentRunner-Runner.app/"
TEST = APP + "PlugIns/WebDriverAgentRunner.xctest/Info.plist"
with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as b:
    main_id = plistlib.loads(a.read(APP + "Info.plist"))["CFBundleIdentifier"]
    for i in a.infolist():
        if ".dSYM/" in i.filename: continue
        data = a.read(i)
        if i.filename == TEST:
            p = plistlib.loads(data); p["CFBundleIdentifier"] = main_id + ".tests"
            data = plistlib.dumps(p, fmt=plistlib.FMT_BINARY)
        o = zipfile.ZipInfo("Payload/" + i.filename, i.date_time); o.external_attr = i.external_attr; o.create_system = i.create_system
        o.compress_type = zipfile.ZIP_STORED if i.is_dir() else zipfile.ZIP_DEFLATED
        b.writestr(o, data)
with zipfile.ZipFile(dst) as z:
    assert z.testzip() is None
    ids = {n: plistlib.loads(z.read(n))["CFBundleIdentifier"] for n in z.namelist() if n.endswith("Info.plist")}
    for n, v in ids.items(): print(v, "<-", n.split("/")[-2])
    assert ids["Payload/" + TEST].startswith(ids["Payload/" + APP + "Info.plist"] + ".")
print("OK", dst)
