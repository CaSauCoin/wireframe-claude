import json
import unittest
import os
import socket
import sys
import threading
import time

import common
import fake_seat
from roomlib import mcp_client, seat_client
from roomlib.seat_client import ProcessLane, SeatClient, SocketLane
from roomlib.seat_protocol import SeatError

MEETING = {"meeting_id": "m1", "turn": 3, "phase": "requirements", "items": ["A1", "B2"]}


class CountingLane:
    """Counts, on the client's side, the connections open at once: the conductor's own rule (1.4) is about these."""

    def __init__(self, lane):
        self.lane, self.now, self.max, self.total = lane, 0, 0, 0
        self.lock = threading.Lock()

    def open(self, timeout=10):
        c = self.lane.open(timeout)
        with self.lock:
            self.now += 1
            self.total += 1
            self.max = max(self.max, self.now)
        close = c.close

        def counted_close():
            with self.lock:
                self.now -= 1
            close()
        c.close = counted_close
        return c


class LaneCase(common.TempCase):
    def socket_seat(self, app="wfe", script=None, name="s"):
        d = os.path.join(self.tmp, "fake-" + name)
        path = os.path.join(self.tmp, name + ".sock")
        fake = fake_seat.FakeSeat(path, app, d, script)
        self.addCleanup(fake.close)
        return fake, SeatClient("electronics" if app == "wfe" else "mechanics", SocketLane(path))

    def process_seat(self, app="wfs", script=None, name="p"):
        d = os.path.join(self.tmp, "fake-" + name)
        os.makedirs(d, exist_ok=True)
        argv = [sys.executable, fake_seat.__file__, "--app", app, "--dir", d, "--script", json.dumps(script or {})]
        return d, SeatClient("mechanics" if app == "wfs" else "electronics", ProcessLane(argv))

    def finish(self, client, first, limit=20):
        r = first
        for _ in range(limit):
            if r.status != "running":
                return r
            r = client.poll(r.job, 1)
        self.fail("the turn never ended")


class TurnTests(LaneCase):
    def test_both_bindings_run_the_same_turn(self):
        fake, sock = self.socket_seat("wfs", {"polls": 1})
        d, proc = self.process_seat("wfs", {"polls": 1})
        seen = []
        for client in (sock, proc):
            d = client.describe()
            self.assertEqual((d.app, d.seat, d.allow), ("wfs", "mechanics", "allowed"))
            r = client.start("task", MEETING)
            self.assertTrue(r.ok, r.refusal)
            self.assertEqual(r.status, "running")
            r = self.finish(client, r)
            t = seat_client.reply_to_turn("mechanics", r)
            seen.append({k: t[k] for k in ("status", "statement", "tool_calls", "models", "tokens", "design_revision")})
            self.assertEqual(t["status"], "done")
            self.assertEqual(t["tool_calls"], [{"tool": "measure", "failed": False, "id": "c1"}])
            self.assertEqual([i["item"] for i in t["statement"]["items"]], ["A1", "B2"])
        self.assertEqual(seen[0], seen[1])

    def test_a_turn_is_polled_and_stopped_from_new_connections(self):
        fake, client = self.socket_seat("wfe", {"hang": True})
        r = client.start("task", MEETING)
        job = r.job
        self.assertEqual(r.status, "running", r.refusal)
        before = fake.total
        s = client.stop(job)
        self.assertTrue(s.ok, s.refusal)
        self.assertEqual(s.structured, {"job": job, "stopping": True})
        r = client.poll(job, 1)
        self.assertEqual(r.status, "stopped", r.refusal)
        self.assertEqual(seat_client.reply_to_turn("electronics", r)["status"], "cancelled")
        self.assertGreaterEqual(fake.total - before, 2)         # every call a connection of its own
        self.assertEqual(fake.max_open, 1)
        self.assertEqual(client.stop(99).structured["stopping"], False)
        self.assertEqual(client.poll(99, 0).code, "no_such_job")

    def test_start_sends_the_seat_the_consult_mode_and_a_capped_wait(self):
        fake, client = self.socket_seat("wfe")
        client.start("the task", dict(MEETING, seat="mechanics"), wait_s=500)
        sent = [q for q in fake.requests() if q["tool"] == "ask_penalty"][0]["args"]
        self.assertEqual(sent["mode"], "consult")
        self.assertEqual(sent["wait_s"], 50)
        self.assertEqual(sent["meeting"]["seat"], "electronics")
        self.assertEqual(sent["task"], "the task")

    def test_one_connection_at_a_time_per_lane(self):
        fake, client = self.socket_seat("wfe", {"hang": True, "one_client": True, "delay": 0.02})
        client.lane = counting = CountingLane(client.lane)
        r = client.start("task", MEETING)
        stop = threading.Event()
        errors = []
        polled = []

        def poller():
            while not stop.is_set():
                if client.poll(r.job, 0).code == "lane_held":
                    errors.append("poll")
                polled.append(1)

        t = threading.Thread(target=poller)
        t.start()
        try:
            for _ in range(8):
                got = client.read("design_status")
                if got.code == "lane_held" or not got.ok:
                    errors.append(got.refusal)
            deadline = time.time() + 10
            while len(polled) < 10 and time.time() < deadline:
                time.sleep(0.01)
        finally:
            stop.set()
            t.join()
        client.stop(r.job)
        self.assertEqual(errors, [])
        self.assertEqual(counting.max, 1)
        self.assertGreaterEqual(counting.total, 12)

    def test_a_held_lane_reads_as_lane_held(self):
        for legacy in (False, True):
            fake, client = self.socket_seat("wfe", {"one_client": True, "legacy_text": legacy}, name="h%d" % legacy)
            holder = mcp_client.McpClient("wireframeshape-meeting")
            holder.connect_socket(fake.path)
            try:
                r = client.read("design_status")
            finally:
                holder.close()
            self.assertEqual(r.code, "lane_held", legacy)
            self.assertEqual(seat_client.refused_turn("electronics", r.code, r.refusal[1])["status"], "absent")
            with self.assertRaises(SeatError) as cx:
                holder = mcp_client.McpClient("wireframeshape-meeting")
                holder.connect_socket(fake.path)
                try:
                    client.describe()
                finally:
                    holder.close()
            self.assertEqual(cx.exception.code, "lane_held")

    def test_the_fakes_carry_what_the_real_lanes_send(self):
        """Both fakes: seat_describe before the Allow, typed refusals in structuredContent.refusal, design_revision and statement_problems."""
        for app, binding in (("wfs", "process"), ("wfe", "socket")):
            script = {"pending": True, "no_meeting": True} if app == "wfs" else {"pending": True}
            d, client = self.process_seat("wfs", script, name="t" + app) if binding == "process" else self.socket_seat("wfe", script, name="t" + app)
            self.assertEqual((client.describe().app, client.describe().allow), (app, "pending"), app)    # answered before the Allow
            self.assertEqual(client.read("design_status").code, "needs_allow", app)
            self.assertFalse(client.read("design_status").refusal is None)
            open(os.path.join(d if binding == "process" else os.path.join(self.tmp, "fake-t" + app), "allow"), "w").close()
            self.assertEqual(client.read("design_status").structured["revision"], "7")
            if app == "wfs":
                self.assertEqual(client.start("t", MEETING).code, "meeting_not_open")
            self.assertEqual(client.stop(None).code, "stop_needs_job", app)
            self.assertEqual(client.poll(99, 0).code, "no_such_job", app)
            self.assertEqual(client.read("submit_bom").code, "not_offered", app)
        for app, binding in (("wfs", "process"), ("wfe", "socket")):
            script = {"problems": ["item B2 has no source"]}
            d, client = self.process_seat("wfs", script, name="u" + app) if binding == "process" else self.socket_seat("wfe", script, name="u" + app)
            r = self.finish(client, client.start("t", MEETING))
            self.assertEqual(r.structured["design_revision"], "rev-1" if app == "wfs" else "7", app)
            self.assertEqual(r.structured["statement_problems"], ["item B2 has no source"], app)
            t = seat_client.reply_to_turn("mechanics" if app == "wfs" else "electronics", r)
            self.assertIn("item B2 has no source", t["note"])

    def test_a_lane_that_is_not_there_is_unreachable(self):
        client = SeatClient("electronics", SocketLane(os.path.join(self.tmp, "none.sock")))
        self.assertEqual(client.busy().code, "unreachable")
        with self.assertRaises(SeatError) as cx:
            client.describe()
        self.assertEqual(cx.exception.code, "unreachable")
        self.assertEqual(SeatClient("mechanics", ProcessLane(["/nonexistent/cli", "seat"])).read("design_status").code, "unreachable")

    def test_a_connection_that_fails_its_handshake_is_released(self):
        path = os.path.join(self.tmp, "hangup.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(srv.close)
        srv.bind(path)
        srv.listen(1)

        def hang_up():
            c, _ = srv.accept()
            c.close()
        t = threading.Thread(target=hang_up)
        t.start()
        c = mcp_client.McpClient("t")
        with self.assertRaises(mcp_client.McpError):
            c.connect_socket(path, 5)
        t.join(5)
        self.assertIsNone(c.sock)           # the socket was closed by the failed connect, not left to the garbage collector
        c = mcp_client.McpClient("t")
        with self.assertRaises(mcp_client.McpError):
            c.start_process([sys.executable, "-c", "pass"], timeout=5)
        self.assertIsNone(c.proc)

    def test_a_closed_process_client_releases_its_pipes(self):
        d, client = self.process_seat("wfs")
        c = ProcessLane(client.lane.argv).open()
        proc = c.proc
        c.close()
        self.assertTrue(proc.stdin.closed and proc.stdout.closed)

    def test_closing_a_fake_seat_ends_all_its_threads(self):
        fake, client = self.socket_seat("wfe", {"hang": True})
        self.assertTrue(client.start("task", MEETING).ok)
        fake.close()
        self.assertFalse(fake._accepter.is_alive())
        self.assertFalse([t for t in fake.threads if t.is_alive()])

    def test_the_client_never_calls_a_tool_the_lane_does_not_have(self):
        fake, client = self.socket_seat("wfe")
        for tool in ("execute", "call_tool", "submit_bom", "drive_ui"):
            self.assertEqual(client.read(tool).code, "not_offered", tool)
        self.assertEqual(fake.requests(), [])


class DescribeTests(LaneCase):
    def test_an_old_lane_is_described_by_inference(self):
        fake, client = self.socket_seat("wfe", {"no_describe": True})
        d = client.describe()
        self.assertTrue(d.inferred)
        self.assertEqual((d.app, d.seat), ("wfe", "electronics"))
        self.assertNotIn("seat_describe", d.core)
        self.assertEqual([q["tool"] for q in fake.requests()], [])     # no counted call was spent on it

    def test_a_lane_that_describes_itself_is_not_inferred(self):
        fake, client = self.socket_seat("wfe")
        d = client.describe()
        self.assertFalse(d.inferred)
        self.assertEqual([q["tool"] for q in fake.requests()], ["seat_describe"])

    def test_a_describe_refused_before_the_allow_keeps_the_cached_one(self):
        fake, client = self.socket_seat("wfe", {"pending": True})
        d = client.describe()                                          # nothing cached: inferred from the tools
        self.assertEqual(d.allow, "pending")
        self.assertEqual(d.seat, "electronics")
        open(os.path.join(fake.seat.dir, "allow"), "w").close()
        self.assertEqual(client.describe().allow, "allowed")
        os.unlink(os.path.join(fake.seat.dir, "allow"))
        again = client.describe()
        self.assertEqual((again.allow, again.app_version), ("pending", "0.42.0"))

    def test_a_describe_that_breaks_the_protocol_is_incompatible(self):
        fake, client = self.socket_seat("wfs", {"describe": {"seat": "chair"}})
        with self.assertRaises(SeatError) as cx:
            client.describe()
        self.assertEqual(cx.exception.code, "incompatible")

    def test_wfs_answers_its_describe_before_the_allow(self):
        d, client = self.process_seat("wfs", {"pending": True})
        self.assertEqual(client.describe().allow, "pending")
        self.assertEqual(client.start("t", MEETING).code, "needs_allow")


class AllowTests(LaneCase):
    def test_the_allow_wait_keeps_one_connection_until_the_click(self):
        fake, client = self.socket_seat("wfe", {"pending": True})
        first = client.start("task", MEETING)
        self.assertEqual(first.code, "needs_allow")
        out = []
        t = threading.Thread(target=lambda: out.append(client.wait_for_allow(timeout=20, interval=0.05)))
        t.start()
        deadline = time.time() + 5
        while not client.allow_waiting and time.time() < deadline:
            time.sleep(0.01)
        self.assertTrue(client.allow_waiting)
        time.sleep(0.3)
        total = fake.total
        for _ in range(3):                                             # other calls get needs_allow at once, with no connection
            self.assertEqual(client.poll(1, 0).code, "needs_allow")
            self.assertEqual(client.read("design_status").code, "needs_allow")
        self.assertEqual(fake.total, total)
        polls = [q for q in fake.requests() if q["tool"] == "seat_describe"]
        self.assertGreaterEqual(len(polls), 3)
        self.assertEqual(len({q["conn"] for q in polls}), 1)           # all on one connection
        open(os.path.join(fake.seat.dir, "allow"), "w").close()        # the person's click
        t.join(10)
        self.assertEqual(out, ["allowed"])
        self.assertFalse(client.allow_waiting)
        self.assertEqual(fake.max_open, 1)
        self.assertTrue(client.start("task", MEETING).ok)

    def test_the_wait_on_a_lane_without_describe_asks_is_busy(self):
        fake, client = self.socket_seat("wfe", {"pending": True, "no_describe": True})
        threading.Timer(0.3, lambda: open(os.path.join(fake.seat.dir, "allow"), "w").close()).start()
        self.assertEqual(client.wait_for_allow(timeout=10, interval=0.05), "allowed")
        self.assertIn("is_busy", [q["tool"] for q in fake.requests()])

    def test_declined_and_timeout(self):
        fake, client = self.socket_seat("wfs", {"declined": True}, name="d")
        self.assertEqual(client.wait_for_allow(timeout=2, interval=0.01), "declined")
        fake, client = self.socket_seat("wfe", {"pending": True}, name="t")
        self.assertEqual(client.wait_for_allow(timeout=0.2, interval=0.05), "timeout")
        self.assertFalse(client.allow_waiting)
        self.assertTrue(client.lock.acquire(False))
        client.lock.release()


class ReplyTests(common.TempCase):
    def res(self, sc=None, text="ITEM A1 ... Changed: nothing.", **kw):
        r = {"content": [{"type": "text", "text": text}]}
        if sc is not None:
            r["structuredContent"] = sc
        r.update(kw)
        return r

    def test_reply_to_turn_takes_the_apps_statement_and_calls(self):
        st = {"schema_version": "1.4", "seat": "electronics", "items": []}
        t = seat_client.reply_to_turn("electronics", self.res({"job": 4, "status": "done", "statement": st, "changed": "nothing", "design_revision": "r9",
                                                                "statement_problems": ["a", "b", "c", "d"], "usage": {
            "models": ["m", ""], "tokens": {"in": 5, "out": 2}, "tool_calls": [{"tool": "ipc_calc", "id": "c1", "failed": True}, {"tool": ""}, {"tool": 5}],
            "quota": {"exhausted": True}}}))
        self.assertEqual(t["statement"], st)
        self.assertEqual((t["job"], t["design_revision"], t["status"], t["note"]), (4, "r9", "done", "a; b; c"))
        self.assertEqual(t["models"], ["m"])
        self.assertEqual(t["tokens"], {"in": 5, "cache_read": 0, "cache_write": 0, "out": 2})
        self.assertEqual(t["tool_calls"], [{"tool": "ipc_calc", "failed": True, "id": "c1"}])
        self.assertTrue(t["quota_spent"])

    def test_each_status_maps_to_a_turn_status(self):
        for status, want in (("done", "done"), ("stopped", "cancelled"), ("failed", "failed"), ("refused", "refused"), ("weird", "failed")):
            t = seat_client.reply_to_turn("mechanics", self.res({"job": 1, "status": status, "error": "why"}, isError=status in ("failed", "refused")))
            self.assertEqual(t["status"], want, status)
        self.assertEqual(seat_client.reply_to_turn("mechanics", self.res({"job": 1, "status": "failed", "error": "why"}, isError=True))["note"], "why")

    def test_a_changed_turn_is_refused_and_escalated(self):
        t = seat_client.reply_to_turn("mechanics", self.res({"job": 1, "status": "done", "changed": "a body was added"}))
        self.assertEqual((t["status"], t["escalate"]), ("refused", True))
        self.assertIn("a body was added", t["note"])
        self.assertNotIn("escalate", seat_client.reply_to_turn("mechanics", self.res({"job": 1, "status": "done", "changed": "nothing"})))

    def test_a_quota_text_on_a_failed_turn_spends_the_quota(self):
        t = seat_client.reply_to_turn("electronics", self.res({"job": 1, "status": "failed"}, text="RESOURCE_EXHAUSTED", isError=True))
        self.assertTrue(t["quota_spent"])

    def test_hostile_replies_never_raise(self):
        for bad in ({}, {"content": 3}, {"structuredContent": []}, None, "x", {"structuredContent": {"usage": {"tool_calls": [None], "tokens": 3, "models": 1}}},
                    {"structuredContent": {"usage": {"quota": 3}, "statement_problems": [1, None], "job": True}}, {"content": [{"type": "text", "text": 5}]}):
            seat_client.reply_to_turn("mechanics", bad)

    def test_legacy_and_typed_refusals_give_the_same_turn(self):
        d = os.path.join(self.tmp, "x")
        turns = {}
        for legacy in (False, True):
            path = os.path.join(self.tmp, "l%d.sock" % legacy)
            fake = fake_seat.FakeSeat(path, "wfe", os.path.join(d, str(legacy)), {"declined": True, "legacy_text": legacy})
            self.addCleanup(fake.close)
            r = SeatClient("electronics", SocketLane(path)).start("t", MEETING)
            self.assertEqual(r.code, "declined", legacy)
            turns[legacy] = seat_client.refused_turn("electronics", r.code, "m")
        self.assertEqual(turns[False], turns[True])
        self.assertEqual(turns[True]["status"], "absent")

    def test_refused_turns_follow_the_table(self):
        for code, status, esc in (("needs_allow", "absent", True), ("declined", "absent", True), ("lane_held", "absent", True),
                                  ("seat_busy", "failed", True), ("seat_unavailable", "absent", True), ("quota", "failed", False),
                                  ("unreachable", "absent", True), ("incompatible", "absent", True), ("refused", "failed", False)):
            t = seat_client.refused_turn("mechanics", code, "why")
            self.assertEqual((t["status"], bool(t.get("escalate"))), (status, esc), code)
            self.assertIn("why", t["note"])
        self.assertTrue(seat_client.refused_turn("mechanics", "needs_allow", "")["needs_allow"])
        self.assertTrue(seat_client.refused_turn("mechanics", "quota", "")["quota_spent"])


class LaneToolsTests(unittest.TestCase):
    def test_the_lane_allows_only_the_protocols_tools(self):
        self.assertEqual(set(seat_client.LANE_TOOLS), {"seat_describe", "ask_penalty", "stop", "is_busy", "design_status", "read_design", "read_guide",
                                                       "wfe_wfs_link_status", "pipeline_status", "command_classes"})
        c = mcp_client.McpClient("x", allowed_tools=seat_client.LANE_TOOLS)
        for bad in ("call_tool", "submit_bom", "import_board_brief", "wfe_import_board_brief", "execute", "drive_ui"):
            with self.assertRaises(mcp_client.McpError):
                c.call(bad, {})


class ErrorCodeTests(common.TempCase):
    def test_mcp_error_carries_the_refusal_code(self):
        e = mcp_client.McpError("x")
        self.assertEqual((e.code, e.rpc_code), (None, None))
        e = mcp_client.McpError("x", "lane_held", -32000)
        self.assertEqual((e.code, e.rpc_code), ("lane_held", -32000))


if __name__ == "__main__":
    unittest.main()
