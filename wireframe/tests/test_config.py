import json
import os
import subprocess
import sys

import common
from roomlib import config, init, jsonio, paths


class ConfigTests(common.TempCase):
    def test_a_valid_room_loads_with_defaults(self):
        cfg = self.make_room()
        self.assertEqual(cfg["budget"], dict(config.BUDGET_MAX))
        self.assertEqual(cfg["wfs"]["port"], 7878)
        self.assertIn("wireframeshape", cfg["deny_servers"])

    def test_refuses_meeting_chair_and_drive_ui_anywhere(self):
        for bad in ({"note": "--meeting-chair wfs"}, {"wfs": {"server": "x", "port": 1, "orchestrate": False}, "deny_servers": ["drive_ui"]},
                    {"product": "WIREFRAMESHAPE_MEETING_CHAIR"}):
            raw = {"room": 1, "exchange": "/tmp/x"}
            raw.update(bad)
            with self.assertRaises(config.ConfigError):
                config.validate(raw)

    def test_a_budget_above_adr_0019_is_refused(self):
        for k, v in config.BUDGET_MAX.items():
            with self.assertRaises(config.ConfigError):
                config.validate({"room": 1, "exchange": "/tmp/x", "budget": {k: v + 1}})
        ok = config.validate({"room": 1, "exchange": "/tmp/x", "budget": {"rounds": 2}})
        self.assertEqual(ok["budget"]["rounds"], 2)

    def test_hostile_values_are_config_errors(self):
        for raw in ([], {"room": 2}, {"room": 1}, {"room": 1, "exchange": "rel"}, {"room": 1, "exchange": "/x", "extra": 1},
                    {"room": 1, "exchange": "/x", "wfs": {"port": 0}}, {"room": 1, "exchange": "/x", "wfs": {"port": True}},
                    {"room": 1, "exchange": "/x", "boards": [1]}, {"room": 1, "exchange": "/x", "wfe": {"socket": "rel"}},
                    {"room": 1, "exchange": "/x", "budget": {"rounds": True}}, {"room": 1, "exchange": "/x", "budget": {"x": 1}}):
            with self.assertRaises(config.ConfigError, msg=str(raw)):
                config.validate(raw)

    def test_no_server_argv_holds_drive_ui_the_chair_or_a_wider_scope(self):
        """Security: no actor ever gets drive_ui, the chair's call or --meeting-chair; the PM and the recorder their scopes only."""
        cfg = self.make_room()
        want = {"pm": "read_project,inspect_geometry,meeting_records", "record": "read_project,meeting_records"}
        for kind, scope in want.items():
            argv = config.wfs_argv(cfg, kind)
            self.assertEqual(argv, [common.FAKE_WFS, "--connect", "127.0.0.1:7878", "--scope", scope, "--allow-path", cfg["exchange"]])
            self.assertNotIn("mcp", argv)
            flat = " ".join(argv)
            self.assertNotIn("meeting-chair", flat)
            self.assertNotIn("drive_ui", flat)
            self.assertEqual(argv[argv.index("--scope") + 1], scope)
            for dangerous in ("create_draft", "commit_document", "export_file", "sync_to_wfe", "--allow-any-path", "--token"):
                self.assertNotIn(dangerous, flat)
        with self.assertRaises(config.ConfigError):
            config.wfs_argv(cfg, "ask")                      # the asking child is gone: a seat is a lane
        # the PM's server has no design scope
        for s in ("create_draft", "commit_document", "export_file", "sync_to_wfe"):
            self.assertNotIn(s, config.SCOPE_PM)
        with self.assertRaises(config.ConfigError):
            config.check_argv(["wfs-mcp-server", "--meeting-chair", "wfs"])
        for word in config.FORBIDDEN_WORDS:
            with self.assertRaises(config.ConfigError, msg=word):
                config.check_argv(["wfs-mcp-server", "--meeting-lane", "--connect", "127.0.0.1:1", word])

    def test_no_seat_argv_carries_a_scope_or_the_chair(self):
        cfg = self.make_room(wfs={"server": "/x/wfs-mcp-server", "port": 7001})
        lane = config.seat_lane(cfg, "mechanics")
        self.assertEqual(lane.argv, ["/x/wfs-mcp-server", "--meeting-lane", "--connect", "127.0.0.1:7001"])
        self.assertEqual(config.seat_lane(cfg, "electronics").path, cfg["wfe"]["socket"])
        self.assertIsNone(config.seat_lane(self.make_room(dryrun=True), "mechanics"))
        with self.assertRaises(config.ConfigError):
            config.seat_lane(cfg, "chair")
        hostile = self.make_room(wfs={"server": "/x/server", "port": 7001})
        hostile["wfs"]["server"] = "/x/server --meeting-chair"
        with self.assertRaises(config.ConfigError):
            config.seat_lane(hostile, "mechanics")

    def test_wfs_orchestrate_is_accepted_ignored_and_not_written(self):
        cfg = config.validate({"room": 1, "exchange": "/tmp/x", "wfs": {"orchestrate": True}})
        self.assertEqual(cfg["wfs"], {"server": "wfs-mcp-server", "port": 7878})
        self.assertIn("no longer used", " ".join(cfg["notes"]))
        self.assertNotIn("orchestrate", init.room_json(cfg)["wfs"])
        self.assertEqual(config.validate({"room": 1, "exchange": "/tmp/x"})["notes"], [])

    def test_the_plugin_files_never_name_the_chair_or_drive_ui_as_something_given(self):
        for dirpath, _, files in os.walk(os.path.join(common.PLUGIN, "bin")):
            for fn in files:
                if fn.endswith((".py",)) or fn in ("room", "room-server", "room-conductor"):
                    text = open(os.path.join(dirpath, fn), encoding="utf-8").read()
                    # the only mentions are refusals: the words appear in FORBIDDEN_WORDS, comments or deny text
                    for line in text.splitlines():
                        if "--meeting-chair" in line or "drive_ui" in line:
                            self.assertTrue(any(w in line.lower() for w in ("never", "refus", "forbidden", "no scope", "\"--meeting-chair\"", "no server", "no actor", "chair")), (fn, line))
        tmpl = open(os.path.join(common.PLUGIN, ".mcp.json")).read()
        self.assertNotIn("meeting-chair", tmpl)
        self.assertNotIn("drive_ui", tmpl)

    def test_a_room_json_with_only_the_old_wfs_cli_says_wfs_server_is_missing(self):
        raw = {"room": 1, "exchange": "/tmp/x", "wfs": {"cli": "/x/wireframeshape-cli", "port": 7878}}
        with self.assertRaises(config.ConfigError) as cx:
            config.validate(raw)
        self.assertIn("wfs.server is missing", str(cx.exception))
        self.assertIn("wfs-mcp-server", str(cx.exception))
        room = os.path.join(self.tmp, "old")
        os.makedirs(room)
        json.dump(raw, open(os.path.join(room, "room.json"), "w"))
        self.assertTrue(any("wfs.server is missing" in p for p in init.check(room)))
        p = subprocess.run([sys.executable, os.path.join(common.PLUGIN, "bin", "room"), "check-config", room], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 1)
        self.assertIn("wfs.server is missing", p.stdout)
        from roomlib import servers      # a broken room starts a server that says why, and no work server
        plan = servers.plan("wfs", ["--room", room], {"PATH": ""}, windows=False)
        self.assertEqual(plan[0], "notice")
        self.assertIn("wfs.server is missing", plan[2])
        # with both keys, the server is started and the cli stays for the dry run
        both = config.validate(dict(raw, wfs={"cli": "/x/cli", "server": "/x/srv", "port": 7001}))
        self.assertEqual(both["wfs"], {"cli": "/x/cli", "server": "/x/srv", "port": 7001})
        self.assertEqual(config.wfs_argv(both, "pm")[0], "/x/srv")
        self.assertEqual(config.seat_lane(both, "mechanics").argv[0], "/x/srv")

    def test_wfe_socket_follows_wfe_socket_path(self):
        cfg = {"wfe": {"socket": None}}
        self.assertEqual(config.wfe_socket(cfg, {"XDG_RUNTIME_DIR": "/run/u", "HOME": "/h"}), "/run/u/wireframe/mcp.sock")
        self.assertEqual(config.wfe_socket(cfg, {"HOME": "/h"}), "/h/.wireframe/mcp.sock")
        self.assertIsNone(config.wfe_socket(cfg, {}))
        self.assertEqual(config.wfe_socket({"wfe": {"socket": "/s"}}, {}), "/s")

    def test_dryrun_argv_is_headless_and_still_scoped(self):
        cfg = self.make_room(dryrun=True, wfs={"cli": "/x/wireframeshape-cli", "port": 7878})
        argv = config.wfs_argv(cfg, "record")
        self.assertEqual(argv[:3], ["/x/wireframeshape-cli", "mcp", "--headless"])    # the development CLI, the dry run only
        self.assertIn("--headless", argv)
        self.assertNotIn("--connect", argv)
        self.assertEqual(argv[argv.index("--scope") + 1], config.SCOPE_RECORD)


class JsonioPathTests(common.TempCase):
    def test_depth_and_size_limits(self):
        with self.assertRaises(jsonio.Hostile):
            jsonio.loads("[" * 100 + "]" * 100)
        with self.assertRaises(jsonio.Hostile):
            jsonio.loads(b"\xff\xfe")
        with self.assertRaises(jsonio.Hostile):
            jsonio.loads("x" * (4 * 1024 * 1024 + 1))
        self.assertEqual(jsonio.loads('{"a": "[[[[["}'), {"a": "[[[[["})

    def test_paths_must_stay_inside(self):
        self.make_room()
        inside = os.path.join(self.room, "a.txt")
        self.assertEqual(paths.inside(inside, self.room), os.path.realpath(inside))
        os.symlink("/etc", os.path.join(self.room, "link"))
        for bad in ("/etc/passwd", os.path.join(self.room, "..", "x"), os.path.join(self.room, "link", "passwd"), "", "a\0b"):
            with self.assertRaises(paths.PathRefused):
                paths.inside(bad, self.room)


class InitTests(common.TempCase):
    def test_init_writes_only_inside_the_folder_and_refuses_an_existing_room(self):
        ex = os.path.join(self.tmp, "ex")
        os.makedirs(os.path.join(ex, "meeting"))
        os.makedirs(os.path.join(ex, "brief", "sk1-main"))
        open(os.path.join(ex, "brief", "sk1-main", "B2.json"), "w").write("{}")
        folder = os.path.join(self.tmp, "sk1")
        written = init.init(folder, ex, "/x/wfs-mcp-server", 7878, ["sk1-main"], "SK-1")
        for p in written:
            self.assertTrue(p.startswith(folder))
        s = json.load(open(os.path.join(folder, ".claude", "settings.json")))
        self.assertEqual(s["enabledPlugins"], {"wireframe@wireframe": True})
        self.assertIn("Bash", s["permissions"]["deny"])
        self.assertIn("mcp__wireframeshape__*", s["permissions"]["deny"])
        self.assertIn("mcp__plugin_wireframe_room__*", s["permissions"]["allow"])
        self.assertFalse(any("ask_penalty" in a or "execute" in a or "batch" in a for a in s["permissions"]["allow"]))
        self.assertEqual(init.check(folder), [])
        with self.assertRaises(config.ConfigError):
            init.init(folder, ex)
        init.init(folder, ex, update=True)

    def test_init_takes_wfs_server_and_writes_it(self):
        ex = os.path.join(self.tmp, "ex5")
        os.makedirs(ex)
        r = subprocess.run([sys.executable, os.path.join(common.PLUGIN, "bin", "room"), "init", os.path.join(self.tmp, "r5"), "--exchange", ex,
                            "--wfs-server", "/opt/wfs/wfs-mcp-server"], env=dict(os.environ, HOME=self.tmp), capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        w = json.load(open(os.path.join(self.tmp, "r5", "room.json")))["wfs"]
        self.assertEqual(w, {"server": "/opt/wfs/wfs-mcp-server", "port": 7878})
        d = init.init(os.path.join(self.tmp, "r6"), ex)
        self.assertEqual(json.load(open(d[0]))["wfs"]["server"], "wfs-mcp-server")
        init.init(os.path.join(self.tmp, "r7"), ex, dryrun=True, wfs_cli="/x/wireframeshape-cli")
        self.assertEqual(json.load(open(os.path.join(self.tmp, "r7", "room.json")))["wfs"], {"cli": "/x/wireframeshape-cli", "port": 7878})

    def test_init_writes_the_marketplace_with_auto_update_and_update_keeps_other_keys(self):
        ex = os.path.join(self.tmp, "ex4")
        os.makedirs(ex)
        folder = os.path.join(self.tmp, "room4")
        init.init(folder, ex)
        path = os.path.join(folder, ".claude", "settings.json")
        s = json.load(open(path))
        self.assertEqual(s["extraKnownMarketplaces"], {"wireframe": {"source": {"source": "github", "repo": "CaSauCoin/wireframe-claude"}, "autoUpdate": True}})
        self.assertEqual(s["enabledPlugins"], {"wireframe@wireframe": True})
        s["enabledPlugins"]["other@elsewhere"] = True
        s["extraKnownMarketplaces"]["mine"] = {"source": {"source": "github", "repo": "a/b"}}
        s["permissions"]["allow"].append("mcp__mine__x")
        s["env"] = {"A": "1"}
        json.dump(s, open(path, "w"))
        init.init(folder, ex, update=True)
        t = json.load(open(path))
        self.assertEqual(t["env"], {"A": "1"})
        self.assertTrue(t["enabledPlugins"]["other@elsewhere"] and t["enabledPlugins"]["wireframe@wireframe"])
        self.assertIn("mine", t["extraKnownMarketplaces"])
        self.assertTrue(t["extraKnownMarketplaces"]["wireframe"]["autoUpdate"])
        self.assertIn("mcp__mine__x", t["permissions"]["allow"])
        self.assertEqual(len(t["permissions"]["allow"]), len(set(t["permissions"]["allow"])))

    def test_check_names_what_is_missing(self):
        ex = os.path.join(self.tmp, "ex2")
        os.makedirs(ex)
        folder = os.path.join(self.tmp, "ms2")
        init.init(folder, ex, boards=["b"])
        problems = " ".join(init.check(folder))
        self.assertIn("no meeting/ folder", problems)
        self.assertIn("no brief for board b", problems)

    def test_the_cli_runs_without_touching_the_home_folder(self):
        ex = os.path.join(self.tmp, "ex3")
        os.makedirs(ex)
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        r = subprocess.run([sys.executable, os.path.join(common.PLUGIN, "bin", "room"), "init", os.path.join(self.tmp, "r3"), "--exchange", ex],
                           env=dict(os.environ, HOME=home), capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(os.listdir(home), [])


if __name__ == "__main__":
    import unittest
    unittest.main()
