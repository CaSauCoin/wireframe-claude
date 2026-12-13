"""One plugin for both apps: what each server is in a work folder and in a meeting room, the person's settings,
the guard on `wfe` in a room, and the bridge to WireFrameEDA (waiting for the app, the app coming and going)."""
import json
import os
import queue
import socket
import stat
import subprocess
import sys
import threading
import time

import common
from roomlib import config, guard, mcp_server, servers, userconfig, worksetup

ROOM_SERVER = os.path.join(common.PLUGIN, "bin", "room-server")
WIREFRAME = os.path.join(common.PLUGIN, "bin", "wireframe")
E = "mcp__plugin_wireframe_wfe__"


def program(folder, name):
    p = os.path.join(folder, name)
    with open(p, "w") as f:
        f.write("#!/bin/sh\nexit 0\n")
    os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
    return p


class FakeWfe:
    """WireFrameEDA's MCP socket, enough for the bridge: initialize, tools/list, tools/call (`hang` never answers)."""

    def __init__(self, path):
        self.path, self.inits, self.calls, self.conns = path, [], [], []
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(path)
        self.srv.listen(4)
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.conns.append(c)
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        buf = b""
        while True:
            try:
                chunk = c.recv(65536)
            except OSError:
                return
            if not chunk:
                c.close()
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                m = json.loads(line)
                if "id" not in m:
                    continue
                if m["method"] == "initialize":
                    self.inits.append(m["params"])
                    res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake-wfe", "version": "9"},
                           "instructions": "the app's own"}
                elif m["method"] == "tools/list":
                    res = {"tools": [{"name": "design_status", "inputSchema": {"type": "object"}}]}
                elif m["method"] == "tools/call":
                    self.calls.append(m["params"]["name"])
                    if m["params"]["name"] == "hang":
                        continue
                    res = {"content": [{"type": "text", "text": "ok " + m["params"]["name"]}]}
                else:
                    res = {}
                try:
                    c.sendall((json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": res}) + "\n").encode())
                except OSError:
                    return

    def quit(self):
        self.srv.close()
        for c in self.conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            c.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass


class Client:
    """Claude's end of a stdio server."""

    def __init__(self, argv, env):
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.q = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()
        self.n = 0

    def read(self):
        for line in self.p.stdout:
            self.q.put(json.loads(line))
        self.q.put(None)

    def send(self, msg):
        self.p.stdin.write((json.dumps(msg) + "\n").encode())
        self.p.stdin.flush()

    def request(self, method, params=None):
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        return self.n

    def next(self, timeout=10):
        return self.q.get(timeout=timeout)

    def answer(self, rid, timeout=10):
        """The reply to rid; notifications on the way are kept in self.seen."""
        deadline = time.time() + timeout
        while True:
            m = self.next(max(0.1, deadline - time.time()))
            if m is None:
                raise AssertionError("the server closed")
            if m.get("id") == rid and "method" not in m:
                return m
            self.seen.append(m)

    seen = None

    def close(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.p.stdout.close()
        self.p.stderr.close()


class WorkMode(common.TempCase):
    def setUp(self):
        super().setUp()
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)
        self.env = {"XDG_CONFIG_HOME": os.path.join(self.tmp, "cfg"), "HOME": self.tmp, "PATH": os.path.join(self.tmp, "nobin"),
                    "XDG_RUNTIME_DIR": os.path.join(self.tmp, "run")}

    def plan(self, kind, folder=None, **kw):
        return servers.plan(kind, ["--room", folder or self.work], self.env, **kw)

    def test_settings_round_trip_and_refusals(self):
        self.assertEqual(userconfig.load(self.env), {"wfs": {"server": None, "cli": None, "port": None}, "wfe": {"socket": None, "bridge": None}})
        cli = program(self.tmp, "wfs-mcp-server")
        out = worksetup.apply({"wfs_server": cli, "wfs_port": 7878}, self.env)
        self.assertEqual(out["saved"], os.path.join(self.tmp, "cfg", "wireframe", "claude.json"))
        self.assertEqual(userconfig.load(self.env)["wfs"], {"server": cli, "cli": None, "port": 7878})
        worksetup.apply({"wfs_port": None}, self.env)
        self.assertEqual(common.load_json(out["saved"]), {"wfs": {"server": cli}})
        for bad in ({"wfs_server": "relative/server"}, {"wfs_server": os.path.join(self.tmp, "missing")}, {"what": 1}):
            with self.assertRaises(userconfig.UserConfigError):
                worksetup.apply(bad, self.env)
        other = program(self.tmp, "sh-wrapper")
        with self.assertRaises(userconfig.UserConfigError):      # an agent's call names the program itself
            worksetup.apply({"wfs_server": other}, self.env, strict_names=True)
        with open(out["saved"], "w") as f:
            f.write('{"wfs": {"cli": "/x", "chair": true}}')
        with self.assertRaises(userconfig.UserConfigError):
            userconfig.load(self.env)
        self.assertEqual(self.plan("wfs")[0], "notice")         # a broken settings file starts nothing
        self.assertIn("not usable", self.plan("wfs")[2])

    def test_the_work_server_is_the_bridge_never_the_development_cli(self):
        os.makedirs(os.path.join(self.tmp, "nobin"))
        program(os.path.join(self.tmp, "nobin"), "wireframeshape-cli")      # a CLI on PATH is not looked for
        self.assertEqual(self.plan("wfs")[0], "notice")
        self.assertIn("wfs-mcp-server", self.plan("wfs")[2])
        bridge = program(self.tmp, "wfs-mcp-server")
        self.env["WIREFRAME_WFS_SERVER"] = bridge                           # its own environment name
        self.assertEqual(self.plan("wfs"), ("exec", [bridge]))
        self.env["WIREFRAME_WFS_SERVER"] = os.path.join(self.tmp, "missing")
        self.assertEqual(self.plan("wfs")[0], "notice")
        del self.env["WIREFRAME_WFS_SERVER"]
        self.assertEqual(self.plan("wfs")[0], "notice")
        os.makedirs(os.path.dirname(userconfig.path(self.env)))
        with open(userconfig.path(self.env), "w") as f:                     # an old file with wfs.cli loads; the CLI is never started
            json.dump({"wfs": {"cli": program(self.tmp, "old-cli")}}, f)
        self.assertEqual(self.plan("wfs")[0], "notice")
        self.assertEqual(servers.wfs_work_argv("/x/wfs-mcp-server", 7001), ["/x/wfs-mcp-server", "--connect", "127.0.0.1:7001"])

    def _apps(self):
        """A temporary /Applications and ~/Applications, each possibly holding WireFrameShape.app's bridge."""
        sysapps, homeapps = os.path.join(self.tmp, "sysapps"), os.path.join(self.tmp, "home", "Applications")
        self.env["HOME"] = os.path.join(self.tmp, "home")
        inner = os.path.join("WireFrameShape.app", "Contents", "MacOS")
        for d in (sysapps, homeapps):
            os.makedirs(os.path.join(d, inner))
        return [sysapps, homeapps], os.path.join(sysapps, inner), os.path.join(homeapps, inner)

    def test_macos_finds_the_bridge_in_applications_after_path(self):
        dirs, sysin, homein = self._apps()
        kw = {"platform": "darwin", "app_dirs": dirs}
        self.assertEqual(self.plan("wfs", **kw)[0], "notice")           # nothing anywhere
        mine = program(homein, "wfs-mcp-server")
        self.assertEqual(self.plan("wfs", **kw), ("exec", [mine]))      # ~/Applications
        system = program(sysin, "wfs-mcp-server")
        self.assertEqual(self.plan("wfs", **kw), ("exec", [system]))    # /Applications first
        os.makedirs(os.path.join(self.tmp, "nobin"))
        onpath = program(os.path.join(self.tmp, "nobin"), "wfs-mcp-server")
        self.assertEqual(self.plan("wfs", **kw), ("exec", [onpath]))    # PATH wins
        explicit = program(self.tmp, "wfs-mcp-server")
        self.env["WIREFRAME_WFS_SERVER"] = explicit                     # a set path wins over both
        self.assertEqual(self.plan("wfs", **kw), ("exec", [explicit]))

    def test_macos_skips_a_candidate_that_is_not_an_executable_file(self):
        dirs, sysin, homein = self._apps()
        kw = {"platform": "darwin", "app_dirs": dirs}
        with open(os.path.join(sysin, "wfs-mcp-server"), "w") as f:      # a file without the executable bit
            f.write("x")
        os.makedirs(os.path.join(homein, "wfs-mcp-server"))              # a folder of that name
        self.assertEqual(self.plan("wfs", **kw)[0], "notice")
        os.rmdir(os.path.join(homein, "wfs-mcp-server"))
        ok = program(homein, "wfs-mcp-server")
        self.assertEqual(self.plan("wfs", **kw), ("exec", [ok]))

    def test_linux_never_looks_in_applications(self):
        dirs, sysin, homein = self._apps()
        program(sysin, "wfs-mcp-server")
        plan = self.plan("wfs", platform="linux", app_dirs=dirs)
        self.assertEqual(plan[0], "notice")
        self.assertIn("was not found on PATH, so its tools are off", plan[2])
        self.assertNotIn("Applications", plan[2])
        self.assertIsNone(config.find_wfs_server(self.env, "linux", dirs))

    def test_the_macos_notice_names_the_applications_path_and_setup(self):
        dirs, sysin, homein = self._apps()
        plan = self.plan("wfs", platform="darwin", app_dirs=dirs)
        self.assertEqual(plan[0], "notice")
        self.assertIn(os.path.join(dirs[0], "WireFrameShape.app", "Contents", "MacOS", "wfs-mcp-server"), plan[2])
        self.assertIn("/wireframe-setup", plan[2])
        self.assertEqual(config.mac_app_dirs({"HOME": "/h"}), ["/Applications", "/h/Applications"])

    def test_room_mode_resolves_the_bare_default_name_the_same_way(self):
        dirs, sysin, homein = self._apps()
        room = os.path.join(self.tmp, "room")
        os.makedirs(room)
        raw = {"room": 1, "exchange": self.tmp, "wfs": {"port": 7001}}
        with open(os.path.join(room, "room.json"), "w") as f:
            json.dump(raw, f)
        kw = {"platform": "darwin", "app_dirs": dirs}
        cfg = config.load(room)
        self.assertEqual(cfg["wfs"]["server"], "wfs-mcp-server")         # room.json and its defaults stay the bare name
        self.assertEqual(config.wfs_argv(cfg, "pm", self.env, **kw)[0], "wfs-mcp-server")      # a miss: as before
        mine = program(homein, "wfs-mcp-server")
        self.assertEqual(config.wfs_argv(cfg, "pm", self.env, **kw)[0], mine)
        self.assertEqual(config.seat_lane(cfg, "mechanics", self.env, **kw).argv[0], mine)
        self.assertEqual(self.plan("wfs", room, **kw)[1][0], mine)
        self.assertEqual(config.wfs_argv(cfg, "pm", self.env, platform="linux", app_dirs=dirs)[0], "wfs-mcp-server")
        self.assertEqual(common.load_json(os.path.join(room, "room.json")), raw)
        path = program(self.tmp, "wfs-mcp-server")                        # a path in wfs.server is used as written
        cfg2 = config.validate(dict(raw, exchange=self.tmp, wfs={"server": path, "port": 7001}))
        self.assertEqual(config.wfs_argv(cfg2, "pm", self.env, **kw)[0], path)

    def test_setup_find_fills_the_applications_path_on_macos(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("wireframe_cli", WIREFRAME)
        spec = importlib.util.spec_from_loader("wireframe_cli", loader)
        cli = importlib.util.module_from_spec(spec)
        loader.exec_module(cli)
        dirs, sysin, homein = self._apps()
        found = program(sysin, "wfs-mcp-server")
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["wireframe", "setup", "--find"], self.env, "darwin", dirs), 0)
            self.assertEqual(userconfig.load(self.env)["wfs"]["server"], os.path.realpath(found))
            worksetup.apply({"wfs_server": None}, self.env)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(cli.main(["wireframe", "setup", "--find"], self.env, "linux", dirs), 1)
            self.assertIn("not on PATH", err.getvalue())
        self.assertIsNone(userconfig.load(self.env)["wfs"]["server"])

    def test_settings_file_place(self):
        self.assertEqual(userconfig.path({"HOME": "/h"}), "/h/.config/wireframe/claude.json")
        self.assertEqual(userconfig.path({"XDG_CONFIG_HOME": "/c", "HOME": "/h"}), "/c/wireframe/claude.json")

    def test_work_servers(self):
        self.assertEqual(self.plan("wfs")[0], "notice")         # no bridge anywhere: a server that says how to set it
        self.assertIn("wireframe-setup", self.plan("wfs")[2])
        cli = program(self.tmp, "wfs-mcp-server")
        worksetup.apply({"wfs_server": cli}, self.env)
        self.assertEqual(self.plan("wfs"), ("exec", [cli]))
        worksetup.apply({"wfs_port": 7999}, self.env)
        self.assertEqual(self.plan("wfs"), ("exec", [cli, "--connect", "127.0.0.1:7999"]))
        self.env["WIREFRAME_WFS_PORT"] = "8001"
        self.assertEqual(self.plan("wfs")[1][-1], "127.0.0.1:8001")
        self.env["WIREFRAME_WFS_PORT"] = "port"
        self.assertEqual(self.plan("wfs")[0], "notice")
        del self.env["WIREFRAME_WFS_PORT"]
        os.makedirs(os.path.join(self.tmp, "nobin"))
        on_path = program(os.path.join(self.tmp, "nobin"), "wfs-mcp-server")
        worksetup.apply({"wfs_server": None, "wfs_port": None}, self.env)
        self.assertEqual(self.plan("wfs"), ("exec", [on_path]))
        self.assertEqual(self.plan("wfe"), ("bridge", os.path.join(self.tmp, "run", "wireframe", "mcp.sock")))
        self.env["WIREFRAME_WFE_SOCKET"] = "/s/mcp.sock"
        self.assertEqual(self.plan("wfe"), ("bridge", "/s/mcp.sock"))
        bridge = program(self.tmp, "wf-mcp-server")
        worksetup.apply({"wfe_bridge": bridge}, self.env)
        self.assertEqual(self.plan("wfe"), ("exec", [bridge]))
        room = self.plan("room")
        self.assertEqual(room[0], "notice")
        self.assertEqual(sorted(room[3]), ["room_state", "wireframe_check", "wireframe_setup"])
        self.assertEqual(room[3]["room_state"]["handler"]({})["room"], False)

    def test_windows_runs_the_apps_own_bridge(self):
        self.assertEqual(self.plan("wfe", windows=True)[0], "notice")
        os.makedirs(os.path.join(self.tmp, "nobin"))
        b = program(os.path.join(self.tmp, "nobin"), "wf-mcp-server")
        self.assertEqual(self.plan("wfe", windows=True), ("exec", [b]))

    def test_wfe_socket_follows_the_app(self):
        d = config.default_wfe_socket
        self.assertEqual(d({"XDG_RUNTIME_DIR": "/run/u", "HOME": "/h"}, False), "/run/u/wireframe/mcp.sock")
        self.assertEqual(d({"HOME": "/h"}, False), "/h/.wireframe/mcp.sock")
        self.assertIsNone(d({"LOCALAPPDATA": "C:/L"}, False))
        self.assertEqual(d({"LOCALAPPDATA": "C:/L", "HOME": "/h"}, True), os.path.join("C:/L", "wireframe", "mcp.sock"))
        self.assertEqual(d({"USERPROFILE": "C:/U"}, True), os.path.join("C:/U", ".wireframe", "mcp.sock"))
        self.assertIsNone(d({}, True))

    def test_a_room_folder_keeps_the_room_servers(self):
        cfg = self.make_room()
        worksetup.apply({"wfs_server": program(self.tmp, "wfs-mcp-server"), "wfs_port": 9}, self.env)  # never widens a room
        self.assertEqual(self.plan("wfs", self.room), ("exec", config.wfs_argv(cfg, "pm")))
        self.assertIn(config.SCOPE_PM, self.plan("wfs", self.room)[1])
        self.assertEqual(self.plan("wfe", self.room), ("bridge", cfg["wfe"]["socket"]))
        self.assertEqual(self.plan("room", self.room), ("conductor",))
        with open(os.path.join(self.room, "room.json"), "w") as f:
            f.write("{}")
        self.assertEqual(self.plan("wfs", self.room)[0], "notice")     # a broken room starts no server, not a work one
        self.assertEqual(self.plan("wfe", self.room)[0], "notice")

    def test_no_server_carries_the_chair(self):
        cli = program(self.tmp, "wfs-mcp-server")
        worksetup.apply({"wfs_server": cli, "wfs_port": 7878}, self.env)
        argvs = [self.plan(k)[1] for k in ("wfs",)]
        self.make_room()
        argvs.append(self.plan("wfs", self.room)[1])
        for argv in argvs:
            for bad in config.FORBIDDEN_WORDS:
                self.assertFalse(any(bad in a for a in argv), argv)
        with self.assertRaises(config.ConfigError):
            servers.wfs_work_argv("/x/--meeting-chair", None)

    def test_check_reports_what_is_missing(self):
        res = worksetup.check(self.work, self.env)
        self.assertEqual(res["mode"], "work")
        self.assertFalse(res["ready"])
        self.assertTrue(any("wireframe-setup" in t for t in res["todo"]))
        self.assertFalse(res["servers"]["wfe"]["app_running"])
        os.makedirs(os.path.join(self.tmp, "run", "wireframe"))
        app = FakeWfe(os.path.join(self.tmp, "run", "wireframe", "mcp.sock"))
        self.addCleanup(app.quit)
        worksetup.apply({"wfs_server": program(self.tmp, "wfs-mcp-server")}, self.env)
        res = worksetup.check(self.work, self.env)
        self.assertTrue(res["servers"]["wfe"]["app_running"])
        self.assertTrue(res["ready"], res["todo"])


class RoomGuardOnWfe(common.TempCase):
    def test_the_pm_only_reads_wireframe_eda(self):
        cfg = self.make_room()

        def dec(tool, args=None):
            return guard.decide({"tool_name": E + tool, "tool_input": args or {}, "permission_mode": "default", "cwd": self.room}, cfg, self.room)

        for tool in guard.WFE_READS:
            self.assertEqual(dec(tool), (None, None), tool)
        for tool in ("call_tool", "submit_bom", "save_design", "run_command", "open_project", "wfe_link_lock", "unknown_new_tool"):
            self.assertEqual(dec(tool, {"name": "score_board"})[0], "deny", tool)
        self.assertIn("room_turns", dec("ask_penalty", {"task": "x"})[1])
        self.assertEqual(guard.decide({"tool_name": E + "read_design", "tool_input": {}, "permission_mode": "bypassPermissions"}, cfg, self.room)[0], "deny")

    def test_room_settings_allow_only_reads_of_wfe(self):
        s = common.load_json(os.path.join(common.PLUGIN, "templates", "settings.json"))
        wfe = [a for a in s["permissions"]["allow"] if a.startswith(E)]
        self.assertTrue(wfe)
        self.assertTrue(all(a[len(E):] in guard.WFE_READS for a in wfe), wfe)

    def test_mcp_json_starts_three_servers(self):
        m = common.load_json(os.path.join(common.PLUGIN, ".mcp.json"))["mcpServers"]
        self.assertEqual(sorted(m), ["room", "wfe", "wfs"])
        for kind, s in m.items():
            self.assertEqual(s["args"], [kind])


class Bridge(common.TempCase):
    def setUp(self):
        super().setUp()
        self.sock = os.path.join(self.tmp, "w.sock")
        work = os.path.join(self.tmp, "work")
        os.makedirs(work)
        self.env = dict(os.environ, XDG_CONFIG_HOME=os.path.join(self.tmp, "cfg"), WIREFRAME_ROOM_DIR=work,
                        WIREFRAME_WFE_SOCKET=self.sock)
        self.env.pop("CLAUDE_PROJECT_DIR", None)

    def start(self):
        c = Client([sys.executable, ROOM_SERVER, "wfe"], self.env)
        c.seen = []
        self.addCleanup(c.close)
        return c

    def handshake(self, c):
        r = c.answer(c.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "claude-code", "version": "t"}}))
        c.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return r["result"]

    def wait_for(self, c, method, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if any(m.get("method") == method for m in c.seen):
                c.seen = [m for m in c.seen if m.get("method") != method]
                return
            try:
                m = c.next(0.2)
            except queue.Empty:
                continue
            if m is not None:
                c.seen.append(m)
        raise AssertionError("no %s" % method)

    def test_waits_for_the_app_then_forwards(self):
        c = self.start()
        init = self.handshake(c)
        self.assertIn("WireFrameEDA is not running", init["instructions"])
        self.assertTrue(init["capabilities"]["tools"]["listChanged"])
        self.assertEqual(c.answer(c.request("tools/list"))["result"]["tools"], [])
        r = c.answer(c.request("tools/call", {"name": "design_status", "arguments": {}}))["result"]
        self.assertTrue(r["isError"])
        self.assertEqual(c.answer(c.request("ping"))["result"], {})
        self.assertIn("error", c.answer(c.request("resources/read")))
        app = FakeWfe(self.sock)
        self.addCleanup(app.quit)
        self.wait_for(c, "notifications/tools/list_changed")
        self.assertEqual(app.inits[0]["clientInfo"]["name"], "claude-code")      # introduced as Claude, with its own words
        self.assertEqual([t["name"] for t in c.answer(c.request("tools/list"))["result"]["tools"]], ["design_status"])
        self.assertEqual(c.answer(c.request("tools/call", {"name": "read_design"}))["result"]["content"][0]["text"], "ok read_design")
        # the app quits while a call waits: the call is answered, the tools go, and the bridge waits again
        rid = c.request("tools/call", {"name": "hang"})
        deadline = time.time() + 5
        while "hang" not in app.calls and time.time() < deadline:
            time.sleep(0.05)
        app.quit()
        r = c.answer(rid)["result"]
        self.assertTrue(r["isError"])
        self.assertIn("closed", r["content"][0]["text"])
        self.wait_for(c, "notifications/tools/list_changed")
        self.assertEqual(c.answer(c.request("tools/list"))["result"]["tools"], [])
        app2 = FakeWfe(self.sock)
        self.addCleanup(app2.quit)
        self.wait_for(c, "notifications/tools/list_changed")
        self.assertEqual(c.answer(c.request("tools/call", {"name": "x"}))["result"]["content"][0]["text"], "ok x")

    def test_app_up_at_start_is_a_plain_pump(self):
        app = FakeWfe(self.sock)
        self.addCleanup(app.quit)
        c = self.start()
        init = self.handshake(c)
        self.assertEqual(init["serverInfo"]["name"], "fake-wfe")       # the app's own answer, unchanged
        self.assertEqual(init["instructions"], "the app's own")
        self.assertEqual(c.answer(c.request("tools/call", {"name": "y"}))["result"]["content"][0]["text"], "ok y")
        self.assertEqual(len(app.inits), 1)
        c.p.stdin.close()                     # Claude goes: the bridge ends once the app has answered
        self.assertEqual(c.p.wait(10), 0)

    def test_room_server_outside_a_room(self):
        env = dict(self.env)
        c = Client([sys.executable, ROOM_SERVER, "room"], env)
        c.seen = []
        self.addCleanup(c.close)
        init = self.handshake(c)
        self.assertIn("not a design meeting room", init["instructions"])
        names = [t["name"] for t in c.answer(c.request("tools/list"))["result"]["tools"]]
        self.assertEqual(names, ["room_state", "wireframe_check", "wireframe_setup"])
        r = c.answer(c.request("tools/call", {"name": "wireframe_setup", "arguments": {"wfs_server": "/bin/sh"}}))["result"]
        self.assertTrue(r["isError"])                       # an agent's setup names the program itself
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "cfg", "wireframe", "claude.json")))
        r = c.answer(c.request("tools/call", {"name": "wireframe_check", "arguments": {}}))["result"]
        self.assertEqual(r["structuredContent"]["mode"], "work")

    def test_wireframe_cli(self):
        cli = program(self.tmp, "wfs-mcp-server")
        out = subprocess.run([sys.executable, WIREFRAME, "setup", "--wfs-server", cli, "--wfs-port", "7000"], env=self.env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(userconfig.load(self.env)["wfs"], {"server": cli, "cli": None, "port": 7000})
        out = subprocess.run([sys.executable, WIREFRAME, "check", "--json"], env=self.env, capture_output=True, text=True)
        res = json.loads(out.stdout)
        self.assertEqual(res["servers"]["wfs"]["runs"], [cli, "--connect", "127.0.0.1:7000"])
        self.assertEqual(out.returncode, 1)                 # neither app is up here
        out = subprocess.run([sys.executable, WIREFRAME, "setup", "--wfs-server", "/nope/server"], env=self.env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)

    def test_server_instructions(self):
        s = mcp_server.Server("x", "1", {}, instructions="say this")
        self.assertEqual(s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]["instructions"], "say this")
        self.assertNotIn("instructions", mcp_server.Server("x", "1", {}).handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})["result"])


if __name__ == "__main__":
    import unittest
    unittest.main()
