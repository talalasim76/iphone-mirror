// iPhone Mirror.exe: unpacks the app into the user's own folder the first time, then starts it. No admin rights, nothing outside that folder.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
[assembly: AssemblyTitle("iPhone Mirror")]
[assembly: AssemblyProduct("iPhone Mirror")]
[assembly: AssemblyDescription("Shows and controls an iPhone from Windows")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

static class Launcher {
    static string Text(string name) { using (var r = new StreamReader(Open(name))) return r.ReadToEnd().Trim(); }
    static Stream Open(string name) { return Assembly.GetExecutingAssembly().GetManifestResourceStream(name); }

    [STAThread]
    static int Main() {
        Application.EnableVisualStyles();
        string home = Environment.GetEnvironmentVariable("IPHONE_MIRROR_HOME");      // only for testing
        if (string.IsNullOrEmpty(home)) home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "iPhone Mirror");
        try {
            string versions = Path.Combine(home, "app"), dir = Path.Combine(versions, Text("id"));
            using (var one = new Mutex(false, "iPhoneMirrorUnpack")) {
                try { one.WaitOne(); } catch (AbandonedMutexException) { }
                try { if (!Directory.Exists(dir)) { Unpack(versions, dir); } } finally { one.ReleaseMutex(); }
            }
            var s = new ProcessStartInfo(Path.Combine(dir, "pythonw.exe"), "-m mirror") { WorkingDirectory = dir, UseShellExecute = false };
            s.EnvironmentVariables["IPHONE_MIRROR_DATA"] = home;
            foreach (var n in new[] { "PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH" }) s.EnvironmentVariables.Remove(n);
            using (var p = Process.Start(s)) {
                if (p.WaitForExit(6000) && p.ExitCode != 0) throw new Exception("The app closed right away (code " + p.ExitCode + ").\nDetails may be in " + Path.Combine(home, "logs"));
            }
            return 0;
        } catch (Exception e) {
            MessageBox.Show("iPhone Mirror could not start.\n\n" + e.Message, "iPhone Mirror", MessageBoxButtons.OK, MessageBoxIcon.Error); return 1;
        }
    }

    static void Unpack(string versions, string dir) {
        Exception failed = null; string part = dir + ".part"; float k; using (var g = Graphics.FromHwnd(IntPtr.Zero)) k = g.DpiX / 96f;
        var f = new Form { Text = "iPhone Mirror", FormBorderStyle = FormBorderStyle.FixedDialog, ControlBox = false, StartPosition = FormStartPosition.CenterScreen, ClientSize = new Size((int)(360 * k), (int)(92 * k)), BackColor = Color.FromArgb(28, 28, 30), ForeColor = Color.White, Font = new Font("Segoe UI", 10), Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath) };
        f.Controls.Add(new Label { Text = "Getting ready. This happens only once…", AutoSize = true, Location = new Point((int)(20 * k), (int)(18 * k)) });
        var bar = new ProgressBar { Location = new Point((int)(20 * k), (int)(52 * k)), Size = new Size((int)(320 * k), (int)(16 * k)), Maximum = 1000 }; f.Controls.Add(bar);
        f.Shown += delegate {
            var t = new Thread(delegate () {
                try {
                    if (Directory.Exists(part)) Directory.Delete(part, true);
                    Directory.CreateDirectory(part); string root = Path.GetFullPath(part) + Path.DirectorySeparatorChar;
                    using (var z = new ZipArchive(Open("app"), ZipArchiveMode.Read)) {
                        long all = 1, done = 0; int shown = 0; foreach (var e in z.Entries) all += e.Length;
                        foreach (var e in z.Entries) {
                            string to = Path.GetFullPath(Path.Combine(part, e.FullName)); if (!to.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("bad path in package");
                            Directory.CreateDirectory(Path.GetDirectoryName(to)); e.ExtractToFile(to, true); done += e.Length;
                            int v = (int)(done * 1000 / all); if (v != shown) { shown = v; f.BeginInvoke((Action)delegate { bar.Value = Math.Min(1000, v); }); }
                        }
                    }
                    for (int i = 0; ; i++) {                         // a virus scanner may still be reading the new files
                        try { Directory.Move(part, dir); break; } catch (IOException) { if (i > 40) throw; Thread.Sleep(500); } catch (UnauthorizedAccessException) { if (i > 40) throw; Thread.Sleep(500); }
                    }
                    foreach (var old in Directory.GetDirectories(versions)) {
                        if (string.Equals(old, dir, StringComparison.OrdinalIgnoreCase)) continue;
                        try { string gone = old.EndsWith(".old") ? old : old + ".old"; if (gone != old) Directory.Move(old, gone); Directory.Delete(gone, true); } catch (Exception) { }      // still open: next time
                    }
                } catch (Exception e) { failed = e; }
                f.BeginInvoke((Action)f.Close);
            }); t.IsBackground = true; t.Start();
        };
        Application.Run(f);
        if (failed != null) throw failed;
    }
}
