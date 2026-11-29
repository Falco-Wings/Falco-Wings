// MissionAutoLoader.cs - Mission Planner plugin.
//
// Adds "Scan" / "Stop scanning" buttons to the Flight Plan map.
//   Scan          - starts mission_autoplan.py in the background (no console window).
//   Stop scanning - stops it.
// Every mission the script writes to Documents\mission_autoloader\mission.waypoints is loaded
// into Flight Plan automatically. Nothing is uploaded to the vehicle: review, then "Write WPs".
//
// Install:
//   1. Copy this file to "<Mission Planner install dir>\plugins\".
//   2. Copy mission_autoplan.py to Documents\mission_autoloader\ and set source/home in its
//      DEFAULTS. Relative paths there (e.g. "test.csv") resolve from that folder.
//   3. Restart Mission Planner.

//loadassembly: log4net

using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Text;
using System.Windows.Forms;
using log4net;
using MissionPlanner;
using MissionPlanner.Plugin;

namespace MissionAutoLoader
{
    public class MissionAutoLoader : Plugin
    {
        private static readonly ILog log =
            LogManager.GetLogger(System.Reflection.MethodBase.GetCurrentMethod().DeclaringType);

        // ---- Settings ---------------------------------------------------------------------
        // User's Documents folder (follows OneDrive/folder redirection): script, CSVs and output live here.
        private static readonly string DataDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "mission_autoloader");
        private static readonly string MissionPath = Path.Combine(DataDir, "mission.waypoints");
        private const string ScriptName = "mission_autoplan.py";

        // Empty = try "py -3", then "python". Set a full path to force one, e.g. @"C:\Python312\python.exe".
        private static readonly string PythonExe = "";
        // Pass the vehicle's home position to the script when connected (else the script's DEFAULTS home).
        private static readonly bool UseVehicleHome = true;
        private static readonly bool SwitchToFlightPlan = true;
        private const int PollIntervalMs = 1000;
        private const int MaxStatusChars = 110;
        // -----------------------------------------------------------------------------------

        private System.Windows.Forms.Timer _timer;
        private DateTime _lastWriteUtc = DateTime.MinValue;
        private long _lastLength = -1;
        private bool _loading;

        private Process _process;
        private string _pythonPath;
        private bool _stopRequested;
        private string _lastScriptLine = "";

        private Control _map;
        private FlowLayoutPanel _panel;
        private Button _btnScan;
        private Button _btnStop;
        private Label _status;
        private ToolTip _tooltip;

        public override string Name { get { return "Mission Auto Loader"; } }
        public override string Version { get { return "2.0"; } }
        public override string Author { get { return "mission_autoplan"; } }

        public override bool Init()
        {
            return true;
        }

        // Runs on the UI thread.
        public override bool Loaded()
        {
            Directory.CreateDirectory(DataDir);

            // Don't auto-load a mission left over from an earlier session; Scan produces a fresh one.
            FileInfo fi = new FileInfo(MissionPath);
            if (fi.Exists)
            {
                _lastWriteUtc = fi.LastWriteTimeUtc;
                _lastLength = fi.Length;
            }

            BuildUi();

            _timer = new System.Windows.Forms.Timer();
            _timer.Interval = PollIntervalMs;
            _timer.Tick += OnTick;
            _timer.Start();

            log.Info("MissionAutoLoader watching " + MissionPath);
            return true;
        }

        public override bool Exit()
        {
            if (_timer != null)
            {
                _timer.Stop();
                _timer.Dispose();
                _timer = null;
            }
            StopScript();
            return true;
        }

        // ---- UI ---------------------------------------------------------------------------

        private void BuildUi()
        {
            _map = Host.FPGMapControl;

            _panel = new FlowLayoutPanel();
            _panel.AutoSize = true;
            _panel.AutoSizeMode = AutoSizeMode.GrowAndShrink;
            _panel.WrapContents = false;
            _panel.FlowDirection = FlowDirection.LeftToRight;
            _panel.BackColor = Color.FromArgb(38, 39, 40);
            _panel.Padding = new Padding(3);

            _btnScan = new MissionPlanner.Controls.MyButton();
            _btnScan.Text = "Scan";
            _btnScan.Size = new Size(90, 26);
            _btnScan.Click += delegate { StartScript(); };

            _btnStop = new MissionPlanner.Controls.MyButton();
            _btnStop.Text = "Stop scanning";
            _btnStop.Size = new Size(110, 26);
            _btnStop.Click += delegate { StopScript(); };

            _status = new Label();
            _status.AutoSize = true;
            _status.ForeColor = Color.White;
            _status.Margin = new Padding(8, 6, 6, 0);

            _tooltip = new ToolTip();

            _panel.Controls.Add(_btnScan);
            _panel.Controls.Add(_btnStop);
            _panel.Controls.Add(_status);

            _map.Controls.Add(_panel);
            _panel.BringToFront();
            _map.Resize += delegate { PositionPanel(); };
            _panel.SizeChanged += delegate { PositionPanel(); };

            UpdateButtons();
            SetStatus("Idle");
        }

        private void PositionPanel()
        {
            if (_map == null || _panel == null)
                return;
            _panel.Left = Math.Max(0, (_map.Width - _panel.Width) / 2);
            _panel.Top = Math.Max(0, _map.Height - _panel.Height - 30);
        }

        private void UpdateButtons()
        {
            bool running = IsRunning();
            _btnScan.Enabled = !running;
            _btnStop.Enabled = running;
        }

        private void SetStatus(string text)
        {
            string shown = text.Length > MaxStatusChars ? text.Substring(0, MaxStatusChars - 3) + "..." : text;
            _status.Text = shown;
            _tooltip.SetToolTip(_status, text);
            PositionPanel();
        }

        // Callable from any thread.
        private void PostToUi(Action action)
        {
            if (_panel == null || _panel.IsDisposed || !_panel.IsHandleCreated)
                return;
            try
            {
                _panel.BeginInvoke(action);
            }
            catch (InvalidOperationException)
            {
                // Mission Planner is closing.
            }
        }

        // ---- Script process ---------------------------------------------------------------

        private bool IsRunning()
        {
            try
            {
                return _process != null && !_process.HasExited;
            }
            catch (InvalidOperationException)
            {
                return false;
            }
        }

        private static string FindScript()
        {
            string path = Path.Combine(DataDir, ScriptName);
            return File.Exists(path) ? path : null;
        }

        private string BuildScriptArgs(string script)
        {
            StringBuilder args = new StringBuilder();
            args.Append("-u \"").Append(script).Append('"');
            args.Append(" --out \"").Append(MissionPath).Append('"');
            args.Append(" --parent-pid ").Append(Process.GetCurrentProcess().Id);

            if (UseVehicleHome)
            {
                try
                {
                    if (Host.comPort != null && Host.comPort.BaseStream != null && Host.comPort.BaseStream.IsOpen)
                    {
                        var home = Host.cs.HomeLocation;
                        if (home != null && (Math.Abs(home.Lat) > 1e-6 || Math.Abs(home.Lng) > 1e-6))
                        {
                            // Invariant culture: a decimal comma would break "lat,lon".
                            args.Append(" --home ")
                                .Append(home.Lat.ToString("F7", CultureInfo.InvariantCulture)).Append(',')
                                .Append(home.Lng.ToString("F7", CultureInfo.InvariantCulture));
                        }
                    }
                }
                catch (Exception ex)
                {
                    log.Warn("MissionAutoLoader: vehicle home unavailable: " + ex.Message);
                }
            }
            return args.ToString();
        }

        private void StartScript()
        {
            if (IsRunning())
                return;

            string script = FindScript();
            if (script == null)
            {
                SetStatus(ScriptName + " not found in " + DataDir);
                return;
            }

            // Fresh start: the next mission the script writes is always loaded, even if unchanged.
            try
            {
                if (File.Exists(MissionPath))
                    File.Delete(MissionPath);
            }
            catch (IOException ex)
            {
                log.Warn("MissionAutoLoader: cannot delete old mission: " + ex.Message);
            }
            _lastWriteUtc = DateTime.MinValue;
            _lastLength = -1;

            if (_pythonPath == null)
                _pythonPath = ResolvePython();
            if (_pythonPath == null)
            {
                SetStatus("Python 3 not found: install it or set PythonExe in the plugin");
                return;
            }

            string scriptArgs = BuildScriptArgs(script);
            Process p = CreateProcess(_pythonPath, scriptArgs, Path.GetDirectoryName(script));
            try
            {
                p.Start();
            }
            catch (Win32Exception ex)
            {
                p.Dispose();
                _pythonPath = null; // re-resolve next time
                SetStatus("Cannot start Python: " + ex.Message);
                return;
            }

            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            _process = p;
            _stopRequested = false;
            _lastScriptLine = "";
            log.Info("MissionAutoLoader started: " + _pythonPath + " " + scriptArgs);
            SetStatus(scriptArgs.Contains("--home") ? "Scanning (home from vehicle)..." : "Scanning...");
            UpdateButtons();
        }

        // Returns the real python.exe path. Launching it directly (not via the "py" launcher)
        // means Stop kills the interpreter itself, not a wrapper process.
        private static string ResolvePython()
        {
            string[][] launchers = string.IsNullOrEmpty(PythonExe)
                ? new[] { new[] { "py", "-3 " }, new[] { "python", "" } }
                : new[] { new[] { PythonExe, "" } };

            foreach (string[] launcher in launchers)
            {
                try
                {
                    ProcessStartInfo psi = new ProcessStartInfo(launcher[0],
                        launcher[1] + "-c \"import sys; print(sys.version_info[0]); print(sys.executable)\"");
                    psi.UseShellExecute = false;
                    psi.CreateNoWindow = true;
                    psi.RedirectStandardOutput = true;
                    psi.RedirectStandardError = true;
                    using (Process p = Process.Start(psi))
                    {
                        var stdout = p.StandardOutput.ReadToEndAsync();
                        p.StandardError.ReadToEndAsync();
                        if (!p.WaitForExit(10000))
                        {
                            p.Kill();
                            continue;
                        }
                        string[] lines = stdout.Result
                            .Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
                        if (p.ExitCode == 0 && lines.Length >= 2 && lines[0].Trim() == "3" && File.Exists(lines[1].Trim()))
                            return lines[1].Trim();
                    }
                }
                catch (Exception ex)
                {
                    // Not installed (Win32Exception) or broken; try the next launcher.
                    log.Debug("MissionAutoLoader: " + launcher[0] + ": " + ex.Message);
                }
            }
            return null;
        }

        private Process CreateProcess(string exe, string args, string workDir)
        {
            ProcessStartInfo psi = new ProcessStartInfo(exe, args);
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.WorkingDirectory = workDir;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;
            psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

            Process p = new Process();
            p.StartInfo = psi;
            p.EnableRaisingEvents = true;
            p.OutputDataReceived += OnScriptOutput;
            p.ErrorDataReceived += OnScriptOutput; // Python logging writes to stderr
            p.Exited += OnScriptExited;
            return p;
        }

        private void StopScript()
        {
            Process p = _process;
            if (p == null)
                return;

            _stopRequested = true;
            try
            {
                if (!p.HasExited)
                    p.Kill();
            }
            catch (Exception ex)
            {
                // Already exited or access denied.
                log.Warn("MissionAutoLoader: stop failed: " + ex.Message);
            }
        }

        // Thread-pool thread.
        private void OnScriptOutput(object sender, DataReceivedEventArgs e)
        {
            if (string.IsNullOrWhiteSpace(e.Data))
                return;
            string line = e.Data.Trim();
            log.Info("mission_autoplan: " + line);
            PostToUi(delegate
            {
                _lastScriptLine = line;
                SetStatus(line);
            });
        }

        // Thread-pool thread.
        private void OnScriptExited(object sender, EventArgs e)
        {
            Process p = (Process)sender;
            int code = -1;
            try
            {
                p.WaitForExit(); // flush remaining redirected output
                code = p.ExitCode;
            }
            catch (InvalidOperationException)
            {
            }

            PostToUi(delegate
            {
                if (!ReferenceEquals(_process, p))
                    return;
                _process = null;
                p.Dispose();

                if (_stopRequested)
                    SetStatus("Stopped");
                else
                    SetStatus("Script exited (code " + code + "): " + _lastScriptLine);
                UpdateButtons();
            });
        }

        // ---- Mission file watcher ---------------------------------------------------------

        private void OnTick(object sender, EventArgs e)
        {
            // readQGC110wpfile can show a modal error box, which keeps the timer ticking.
            if (_loading)
                return;

            FileInfo fi = new FileInfo(MissionPath);
            if (!fi.Exists)
                return;
            if (fi.LastWriteTimeUtc == _lastWriteUtc && fi.Length == _lastLength)
                return;

            _loading = true;
            try
            {
                // Load from a private snapshot so the script can replace the file at any time.
                string snapshot = Path.Combine(Path.GetTempPath(), "MissionAuto_loaded.waypoints");
                File.Copy(MissionPath, snapshot, true);

                _lastWriteUtc = fi.LastWriteTimeUtc;
                _lastLength = fi.Length;

                MainV2.instance.FlightPlanner.readQGC110wpfile(snapshot);
                if (SwitchToFlightPlan)
                    MainV2.View.ShowScreen("FlightPlanner");

                log.Info("MissionAutoLoader loaded mission from " + MissionPath);
            }
            catch (IOException ex)
            {
                // File is being replaced right now; state not updated, so the next tick retries.
                log.Debug("MissionAutoLoader retry: " + ex.Message);
            }
            catch (Exception ex)
            {
                log.Error("MissionAutoLoader failed to load mission", ex);
            }
            finally
            {
                _loading = false;
            }
        }
    }
}
