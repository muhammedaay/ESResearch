using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("ESResearch")]
[assembly: AssemblyProduct("ESResearch")]
[assembly: AssemblyDescription("Electrospinning scientific workbench")]
[assembly: AssemblyCompany("ESResearch")]
[assembly: AssemblyVersion("1.0.0.3")]
[assembly: AssemblyFileVersion("1.0.0.3")]
[assembly: AssemblyInformationalVersion("1.0.0-rc.3")]

internal static class Launcher {
    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length == 1 && args[0] == "--test-session";
        string root = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Resources");
        try {
            var start = new ProcessStartInfo(Path.Combine(root, "runtime", "python.exe"),
                "-I -B start.py" + (test ? " --test-session" : ""));
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.RedirectStandardInput = true;
            // A GUI process started from Explorer has no console handles.
            // Give the Python logging stack real streams in both launch modes.
            start.RedirectStandardOutput = true;
            start.RedirectStandardError = true;
            using (var server = Process.Start(start)) {
                server.BeginErrorReadLine();
                if (test) {
                    Console.WriteLine(server.StandardOutput.ReadLine());
                    Console.Out.Flush();
                } else {
                    server.BeginOutputReadLine();
                }
                server.WaitForExit();
                if (server.ExitCode == 0) return 0;
            }
        } catch (Exception) { }
        if (!test) MessageBox.Show(
            "Keep the entire extracted folder together. Check free space, your default browser and write access to Local AppData. If needed, extract a fresh Windows x64 copy.",
            "ESResearch could not start or stopped unexpectedly", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }
}
