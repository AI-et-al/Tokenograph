import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tokenograph  # noqa: E402
from tokenograph import live  # noqa: E402


def iso(sec):
    return dt.datetime.fromtimestamp(sec, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def tool_hdr(t0, t1, body):
    return f"Created At: {iso(t0)}\nCompleted At: {iso(t1)}\n{body}"


class AgyAdapterTests(unittest.TestCase):
    """Hand-built Antigravity (agy) transcripts covering telemetry, rebuilds and compaction."""

    def sample_entries(self, t=1_795_000_000.0):
        return [
            {
                "step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
                "created_at": iso(t),
                "content": "<USER_REQUEST>\nwire the instrument to agy\n</USER_REQUEST>\n"
                           "<ADDITIONAL_METADATA>\nThe current local time is: 2026-11-22T17:00:00Z.\n</ADDITIONAL_METADATA>",
            },
            {
                "step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                "created_at": iso(t), "model": "gemini-4-carbon-high",
                "input_tokens": 24000, "cache_read_tokens": 0, "output_tokens": 220,
                "thinking": "Check the bridge and hooks first.",
                "tool_calls": [
                    {"name": "read_file", "args": {"Path": '"/repo/bridge.py"'}},
                    {"name": "run_command", "args": {"CommandLine": '"pytest -q"', "WaitMsBeforeAsync": "5000"}},
                ],
            },
            {
                "step_index": 2, "source": "MODEL", "type": "GENERIC", "status": "DONE",
                "created_at": iso(t + 4),
                "content": tool_hdr(t + 4, t + 4, "def step():\n" + "x" * 2400),
            },
            {
                "step_index": 3, "source": "MODEL", "type": "GENERIC", "status": "ERROR",
                "created_at": iso(t + 4), "error": "exit status 1",
                "content": tool_hdr(t + 4, t + 7, "1 failed"),
            },
            {
                "step_index": 4, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                "created_at": iso(t + 7), "model": "gemini-4-carbon-high",
                "input_tokens": 1800, "cache_read_tokens": 24200, "output_tokens": 350,
                "thinking": "Fix the failing assertion.",
                "tool_calls": [{"name": "edit_file", "args": {"Path": '"/repo/bridge.py"'}}],
            },
            {
                "step_index": 5, "source": "MODEL", "type": "GENERIC", "status": "DONE",
                "created_at": iso(t + 11),
                "content": tool_hdr(t + 11, t + 12, "Made 1 replacement"),
            },
            # Cache miss / rebuild on request 3 (k=2)
            {
                "step_index": 6, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                "created_at": iso(t + 12), "model": "gemini-4-carbon-high",
                "input_tokens": 26500, "cache_read_tokens": 0, "output_tokens": 180,
                "thinking": "Cache expired; verify tests.",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": '"pytest -q"'}}],
            },
            {
                "step_index": 7, "source": "MODEL", "type": "GENERIC", "status": "DONE",
                "created_at": iso(t + 15),
                "content": tool_hdr(t + 15, t + 17, "4 passed"),
            },
            # Compaction via CHECKPOINT
            {
                "step_index": 8, "source": "SYSTEM", "type": "CHECKPOINT", "status": "DONE",
                "created_at": iso(t + 19),
                "content": "Summary of work so far: " + "s" * 1200,
            },
            {
                "step_index": 9, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                "created_at": iso(t + 19), "model": "gemini-4-carbon-high",
                "input_tokens": 7000, "cache_read_tokens": 6500, "output_tokens": 400,
                "thinking": "Wrap up.",
                "content": "**TL;DR:** Bridge wired and passing.",
            },
        ]

    def test_agy_parse_rebuild_compaction_and_invariants(self):
        t = 1_795_000_000.0
        sid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        src = f"/tmp/.gemini/antigravity-cli/brain/{sid}/.system_generated/logs/transcript.jsonl"
        d = tokenograph.analyze(self.sample_entries(t), source=src, source_mtime=t + 23.0)

        self.assertEqual(d["meta"]["fmt"], "agy")
        self.assertEqual(d["meta"]["agent"], "agy")
        self.assertEqual(d["meta"]["agent_label"], "Antigravity")
        self.assertEqual(d["meta"]["session_id"], sid)
        self.assertEqual(d["meta"]["title"], "wire the instrument to agy")
        self.assertEqual(d["meta"]["models"], ["gemini-4-carbon-high"])

        s = d["stats"]
        self.assertEqual(s["laps"], 1)
        self.assertEqual(d["laps"][0]["l"], "wire the instrument to agy")
        self.assertEqual(s["counts"]["assistant"], 4)
        self.assertEqual(s["counts"]["tools"], 4)
        self.assertEqual(s["counts"]["tool_errors"], 1)
        self.assertEqual(s["counts"]["compactions"], 1)
        self.assertEqual(s["context"]["window"], 1_000_000)
        self.assertEqual(s["context"]["used"], 13500)
        self.assertIsNone(s["cost"])  # no cited public list price for internal agy model IDs

        models = [c for c in d["calls"] if c["k"] == "m"]
        self.assertAlmostEqual(models[0]["t1"] - models[0]["t0"], 4.0, places=3)
        self.assertEqual(models[0]["stop"], "tool_use")
        self.assertAlmostEqual(models[-1]["t1"] - models[-1]["t0"], 4.0, places=3)  # stamped from source_mtime
        self.assertEqual(models[-1]["stop"], "end_turn")

        tools = [c for c in d["calls"] if c["k"] == "t"]
        self.assertEqual(tools[0]["l"], "/repo/bridge.py")  # JSON-quoted Path unwrapped
        self.assertEqual(tools[1]["l"], "pytest -q")
        self.assertEqual(tools[1]["err"], 1)
        self.assertAlmostEqual(tools[1]["t1"] - tools[1]["t0"], 3.0, places=3)

        comp = [c for c in d["calls"] if c["k"] == "c"][0]
        self.assertIn("26.5k tokens before", comp["l"])

        # Additive wall-clock invariant
        tm = s["time"]
        self.assertAlmostEqual(
            tm["prefill"] + tm["reasoning"] + tm["generation"] + tm["tools"] + tm["compaction"] + tm["idle"],
            tm["wall"], places=5,
        )

        # Ledger window bound & rebuild attribution
        L = d["ledger"]
        self.assertNotIn("error", L)
        for row in L["series"]:
            self.assertLessEqual(sum(row["g"].values()), row["m"] + 1)
        causes = [ev["cause"] for ev in L["events"]]
        self.assertTrue(any("compaction" in c for c in causes))
        self.assertEqual(len(L["events"]), 2)  # request 3 cache miss + request 4 compaction

        # Explicit --price override works cleanly
        priced = tokenograph.analyze(
            self.sample_entries(t), source=src, source_mtime=t + 23.0,
            price=tokenograph.parse_price("2,10"),
        )
        self.assertIsNotNone(priced["stats"]["cost"])
        self.assertEqual(priced["stats"]["cost"]["pricing"]["source"], "--price")

    def test_agy_end_turn_does_not_absorb_user_wait(self):
        t = 1_795_000_000.0
        entries = [
            {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
             "created_at": iso(t), "content": "<USER_REQUEST>first</USER_REQUEST>"},
            {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
             "created_at": iso(t + 2), "model": "gemini-4-carbon-high",
             "input_tokens": 10000, "cache_read_tokens": 0, "output_tokens": 150,
             "content": "Done with turn one."},
            # User returns an hour later
            {"step_index": 2, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
             "created_at": iso(t + 3600), "content": "<USER_REQUEST>second</USER_REQUEST>"},
            {"step_index": 3, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
             "created_at": iso(t + 3601), "model": "gemini-4-carbon-high",
             "input_tokens": 500, "cache_read_tokens": 10150, "output_tokens": 90,
             "content": "Done with turn two."},
        ]
        d = tokenograph.analyze(entries, source="mem", source_mtime=t + 3604.0)
        tm = d["stats"]["time"]
        self.assertLess(tm["decode"] + tm["prefill"], 10.0)
        self.assertGreater(tm["idle_wait"], 3590.0)

    def test_agy_unmetered_steps_and_running_tools(self):
        t = 1_795_000_000.0
        entries = [
            {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
             "created_at": iso(t), "content": "check status"},
            {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
             "created_at": iso(t + 1), "model": "gemini-4-carbon-high",
             "input_tokens": 15000, "cache_read_tokens": 0, "output_tokens": 100,
             "tool_calls": [{"name": "run_command", "args": {"CommandLine": '"sleep 30"'}}]},
            {"step_index": 2, "source": "MODEL", "type": "GENERIC", "status": "RUNNING",
             "created_at": iso(t + 3), "content": ""},
            # Legacy / unconfirmed response without token counters
            {"step_index": 3, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
             "created_at": iso(t + 4), "thinking": "waiting"},
        ]
        d = tokenograph.analyze(entries, source="mem", live=True, now=t + 10.0)
        self.assertEqual(d["stats"]["counts"]["assistant"], 2)
        self.assertEqual(d["stats"]["counts"]["assistant_unmetered"], 1)
        self.assertEqual(d["stats"]["context"]["used"], 15000)
        open_tools = [c for c in d["calls"] if c["k"] == "t" and c.get("open")]
        self.assertEqual(len(open_tools), 1)
        self.assertEqual(open_tools[0]["n"], "run_command")

    def test_agy_discovery_full_transcript_subagents_and_fleet(self):
        t = 1_795_000_000.0
        main_id = "11111111-2222-4333-8444-555555555555"
        sub_id = "99999999-aaaa-4bbb-8ccc-dddddddddddd"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain = root / "agy" / "antigravity-cli" / "brain"
            main_logs = brain / main_id / ".system_generated" / "logs"
            sub_logs = brain / sub_id / ".system_generated" / "logs"
            main_logs.mkdir(parents=True)
            sub_logs.mkdir(parents=True)

            base_entries = [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
                 "created_at": iso(t), "content": "<USER_REQUEST>delegate research</USER_REQUEST>"},
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                 "created_at": iso(t + 1), "model": "gemini-4-carbon-high",
                 "input_tokens": 20000, "cache_read_tokens": 0, "output_tokens": 120,
                 "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": '"research"', "Prompt": '"scan"'}}]},
            ]
            compact = base_entries + [
                {"step_index": 2, "source": "MODEL", "type": "GENERIC", "status": "DONE",
                 "created_at": iso(t + 5), "truncated_fields": ["content"],
                 "content": f"conversationId: {sub_id}\nshort"},
            ]
            full = base_entries + [
                {"step_index": 2, "source": "MODEL", "type": "GENERIC", "status": "DONE",
                 "created_at": iso(t + 5),
                 "content": f"conversationId: {sub_id}\n" + ("F" * 9000)},
            ]
            sub_entries = [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
                 "created_at": iso(t + 2), "content": "scan"},
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                 "created_at": iso(t + 4), "model": "gemini-4-neon-high",
                 "input_tokens": 8000, "cache_read_tokens": 0, "output_tokens": 90,
                 "content": "subagent result"},
            ]
            compact_path = main_logs / "transcript.jsonl"
            full_path = main_logs / "transcript_full.jsonl"
            sub_path = sub_logs / "transcript.jsonl"
            compact_path.write_text("\n".join(json.dumps(e) for e in compact) + "\n", encoding="utf-8")
            full_path.write_text("\n".join(json.dumps(e) for e in full) + "\n", encoding="utf-8")
            sub_path.write_text("\n".join(json.dumps(e) for e in sub_entries) + "\n", encoding="utf-8")
            os.utime(sub_path, (t + 4, t + 4))
            os.utime(compact_path, (t + 6, t + 6))
            os.utime(full_path, (t + 6, t + 6))

            old = dict(os.environ)
            os.environ["AGY_HOME"] = str(root / "agy")
            os.environ["CLAUDE_CONFIG_DIR"] = str(root / "no-claude")
            os.environ["CODEX_HOME"] = str(root / "no-codex")
            os.environ["PI_CODING_AGENT_DIR"] = str(root / "no-pi")
            os.environ["XDG_CONFIG_HOME"] = str(root / "no-herdr")
            os.environ.pop("HERDR_SOCKET_PATH", None)
            try:
                sessions = tokenograph.iter_sessions()
                resolved = tokenograph.resolve_session("11111111")
                prompt = tokenograph.first_prompt(resolved)
                reader, subs = tokenograph.load_streams(resolved, True)
                payload = tokenograph.analyze(
                    reader.entries, [(n, r.entries) for n, r in subs],
                    source=str(reader.path), source_mtime=reader.mtime,
                )
                snap = live.snapshot(reader.entries, reader.path, now=t + 8)
                fleet = tokenograph.fleet_payload(limit=5, now=t + 8)
            finally:
                os.environ.clear()
                os.environ.update(old)

        self.assertEqual(len(sessions), 2)
        self.assertEqual(resolved, compact_path)
        self.assertEqual(prompt, "delegate research")
        # TranscriptReader transparently reads untruncated transcript_full.jsonl while keeping path
        self.assertEqual(reader.path, compact_path)
        self.assertGreater(len(reader.entries[2]["content"]), 8000)
        self.assertEqual(payload["meta"]["subagent_streams"], 1)
        self.assertEqual(payload["stats"]["counts"]["assistant_sub"], 1)
        self.assertEqual(snap["format"], "agy")
        self.assertEqual(snap["session_id"], main_id)
        self.assertEqual(fleet["rows"][0]["agent_label"], "Antigravity")
        html = tokenograph.render_html(payload)
        self.assertIn("Antigravity", html)


if __name__ == "__main__":
    unittest.main()
