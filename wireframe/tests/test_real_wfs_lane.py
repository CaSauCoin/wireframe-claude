"""The plugin's seat client against a real WireFrameShape window, through the shipped bridge. Skipped unless
WFS_BIN names a folder holding `wireframeshape` and `wfs-mcp-server` (and `xvfb-run` is installed). No model, no key, nothing paid.

    WFS_BIN=<folder with wireframeshape and wfs-mcp-server> python3 tests/test_real_wfs_lane.py -v

It starts the window under `xvfb-run -a` with `--control <free port>` (that form leaves the AI clients' own config files alone), in a
profile made of folders under a fresh temporary directory (HOME and the XDG variables) and with WIREFRAMESHAPE_NO_SIGN_IN=1; runs
roomlib's SeatClient on the lane the plugin's own `config.seat_lane` builds (`wfs-mcp-server --meeting-lane --connect 127.0.0.1:<port>`);
then stops the window and deletes the folder.

The Allow is the person's click and nothing here presses it (seat protocol 1.6), so the lane stays `none` or `pending`. The check covers what
the lane answers before the Allow (`seat_describe`, `command_classes`, `not_offered`, the second connection's `lane_held`) and that every call the
Allow gates is refused `needs_allow`, ran nothing and counted nothing. If the person has pressed Allow on a window they can see, the same
calls are held to their answers instead (a read answers, `meeting_not_open`, `no_such_job`, `stop_needs_job`).
"""
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import unittest

import common
from roomlib import config, mcp_client
from roomlib.seat_client import SeatClient
from roomlib.seat_protocol import SeatError, refusal_of

BIN = os.environ.get("WFS_BIN", "")
APP, BRIDGE = os.path.join(BIN, "wireframeshape"), os.path.join(BIN, "wfs-mcp-server")
READY = bool(BIN) and all(os.path.isfile(p) and os.access(p, os.X_OK) for p in (APP, BRIDGE)) and bool(shutil.which("xvfb-run"))
BOOT_S = 240
PROFILE_VARS = ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "WIREFRAMESHAPE_NO_SIGN_IN")
MEETING = {"meeting_id": "m1", "turn": 1, "phase": "requirements", "items": ["A1"]}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Window:
    """The app under xvfb-run in a profile of its own; stopped with its whole process group."""

    def __init__(self, root):
        self.root, self.port, self.proc, self.log = root, free_port(), None, None
        self.home = os.path.join(root, "home")
        for sub in ("", ".local/share", ".config", ".cache", "run"):
            os.makedirs(os.path.join(self.home, sub), exist_ok=True)
        os.chmod(os.path.join(self.home, "run"), 0o700)
        self.env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "LC_ALL", "TERM")}
        self.env.update(HOME=self.home, XDG_DATA_HOME=os.path.join(self.home, ".local/share"), XDG_CONFIG_HOME=os.path.join(self.home, ".config"),
                        XDG_CACHE_HOME=os.path.join(self.home, ".cache"), XDG_RUNTIME_DIR=os.path.join(self.home, "run"),
                        WIREFRAMESHAPE_NO_SIGN_IN="1", WINIT_UNIX_BACKEND="x11", LIBGL_ALWAYS_SOFTWARE="1")

    def start(self):
        self.log = open(os.path.join(self.root, "app.log"), "ab")
        self.proc = subprocess.Popen(["xvfb-run", "-a", "-s", "-screen 0 1600x1000x24 -nolisten tcp", APP, "--control", str(self.port)],
                                     env=self.env, stdout=self.log, stderr=self.log, stdin=subprocess.DEVNULL, cwd=self.root, start_new_session=True)
        end = time.monotonic() + BOOT_S
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                raise RuntimeError("the window ended during start-up (exit %s)" % self.proc.returncode)
            if any("%d.token" % self.port in files for _, _, files in os.walk(self.home)):
                return
            time.sleep(1)
        raise RuntimeError("the window wrote no token file in %d s" % BOOT_S)

    def _app_pids(self):
        """The window's own pid(s) in the group: it is stopped before the display, or it writes a crash report as the display goes."""
        out = []
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            try:
                with open("/proc/%s/cmdline" % name, "rb") as f:
                    argv0 = f.read().split(b"\0")[0].decode(errors="replace")
                if argv0 == APP and os.getpgid(int(name)) == self.proc.pid:
                    out.append(int(name))
            except (OSError, ValueError):
                continue
        return out

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            for pid in self._app_pids():
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            end = time.monotonic() + 15
            while self._app_pids() and time.monotonic() < end:
                time.sleep(0.2)
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(self.proc.pid, sig)
                    self.proc.wait(timeout=15)
                    break
                except (OSError, subprocess.TimeoutExpired):
                    continue
        if self.log:
            self.log.close()


@unittest.skipUnless(READY, "set WFS_BIN to a folder holding wireframeshape and wfs-mcp-server (and have xvfb-run) to check the real WFS lane")
class RealWfsLane(unittest.TestCase):
    seen = {}

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="wfs-lane-")
        cls.window = Window(cls.root)
        cls.saved = {k: os.environ.get(k) for k in PROFILE_VARS}
        try:
            cls.window.start()
            for k in PROFILE_VARS:          # the bridge finds the window's token file through the same profile: the lane child inherits it
                os.environ[k] = cls.window.env[k]
            ex = os.path.join(cls.root, "exchange")
            os.makedirs(os.path.join(ex, "meeting"))
            cls.cfg = config.validate({"room": 1, "exchange": ex, "wfs": {"server": BRIDGE, "port": cls.window.port}})
            cls.client = SeatClient("mechanics", config.seat_lane(cls.cfg, "mechanics"))
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        print("\nreal WFS lane:", cls.seen)
        for k, v in getattr(cls, "saved", {}).items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cls.window.stop()
        for _ in range(3):
            shutil.rmtree(cls.root, ignore_errors=True)
            if not os.path.exists(cls.root):
                break
            time.sleep(1)

    def raw(self, tool, args):
        """One tools/call on a fresh lane connection: (is the answer an error, the typed refusal code or None)."""
        c = mcp_client.McpClient("wireframeshape-meeting")
        try:
            c.start_process(self.client.lane.argv)
            res = c.call(tool, args, 30)
            r = refusal_of(result=res)
            return r[0] if r else None
        except mcp_client.McpError as e:
            return e.code          # a refusal the lane sends as a JSON-RPC error (lane_held)
        finally:
            c.close()

    def test_the_plugin_builds_the_bridge_argv(self):
        self.assertEqual(self.client.lane.argv, [BRIDGE, "--meeting-lane", "--connect", "127.0.0.1:%d" % self.window.port])

    def test_describe_answers_before_the_allow(self):
        d = self.client.describe()
        self.assertEqual((d.app, d.seat, d.protocol, d.mode, d.inferred), ("wfs", "mechanics", "1.0", "app", False))
        self.assertIn(d.allow, ("none", "pending", "allowed"))
        self.assertIn("command_classes", d.app_reads)
        self.assertRegex(d.seat_rules_sha256, r"^[0-9a-f]{64}$")
        type(self).seen["describe"] = (d.app_version, d.allow, d.allow_where)

    def test_command_classes_is_answered_before_the_allow(self):
        r = self.client.read("command_classes")
        self.assertTrue(r.ok, r.refusal)
        self.assertEqual(r.structured["count"], len([l for l in r.structured["table"].split("\n") if l]))

    def test_the_refusals_and_what_the_allow_gates(self):
        got = {"design_status": self.client.read("design_status").code, "read_design": self.client.read("read_design").code,
               "read_guide": self.client.read("read_guide").code, "is_busy": self.client.busy().code,
               "start": self.client.start("t", MEETING, 0).code, "poll unknown job": self.client.poll(987654, 0).code,
               "stop {job: 987654}": self.raw("stop", {"job": 987654}), "ask_penalty without mode": self.raw("ask_penalty", {"task": "t"}),
               "not on the lane": self.raw("submit_bom", {})}
        type(self).seen["refusals"] = got
        # these come before the Allow in this build: the offer, the argument schema and the mode
        self.assertEqual((got["not on the lane"], got["ask_penalty without mode"]), ("not_offered", "not_consult"))
        gated = ("design_status", "read_design", "read_guide", "is_busy", "start", "poll unknown job", "stop {job: 987654}")
        if self.client.describe().allow == "allowed":
            for name in gated:
                self.assertIn(got[name], (None, "meeting_not_open", "no_such_job"), name)
        else:
            for name in gated:
                self.assertEqual(got[name], "needs_allow", name)     # refused, nothing ran, nothing counted

    def test_stop_without_a_job_is_the_typed_refusal(self):
        got = {"stop {}": self.raw("stop", {}), "stop {job: null}": self.raw("stop", {"job": None}),
               "stop {job: 0}": self.raw("stop", {"job": 0}), "stop {job: x}": self.raw("stop", {"job": "x"})}
        type(self).seen["stop without a job"] = got
        if "bad_arguments" in got.values():     # the app's version does not tell a build with the fix from one without it (both report the same)
            self.skipTest("this build answers stop without a job with bad_arguments (a schema error), not stop_needs_job: it predates the fix")
        self.assertEqual(set(got.values()), {"stop_needs_job"}, got)

    def test_a_second_lane_connection_is_lane_held(self):
        holder = mcp_client.McpClient("wireframeshape-meeting")
        holder.start_process(self.client.lane.argv)
        try:
            holder.call("seat_describe", {}, 30)
            code = self.raw("seat_describe", {})
            try:
                SeatClient("mechanics", config.seat_lane(self.cfg, "mechanics")).describe()
                via_client = None
            except SeatError as e:
                via_client = e.code
            type(self).seen["second connection"] = (code, via_client)
            self.assertEqual((code, via_client), ("lane_held", "lane_held"))
        finally:
            holder.close()
        self.assertEqual(self.client.describe().app, "wfs")     # the lane is usable again


if __name__ == "__main__":
    unittest.main()
