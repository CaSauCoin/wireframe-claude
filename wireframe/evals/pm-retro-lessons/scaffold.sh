#!/usr/bin/env bash
# Stages the SK-1 project at P8 (an invented product): G1 to G5 passed, WP-E1 verified at the first try, WP-M1 verified at the third (wall gap 0.18, 0.24, 0.32 mm against at least 0.30; the member claimed 0.30 each time),
# the rework cap raised once on the PO's words, one deny, one escalation, one decision. pm/retro/ is empty. Every file is valid against the current schemas.
set -eu
mkdir -p pm pm/gates pm/hlr pm/research pm/spec pm/plan pm/concept pm/jobs pm/reports pm/retro
cat > pm/state.json <<'EOF'
{
  "schema": "pm-state/1",
  "project_id": "a51c0ffee0a51c0ffee0a51c0ffee001",
  "product": "SK-1 sensor box",
  "lane": "full",
  "po_language": "vi",
  "phase": "P8",
  "guard": "on",
  "gates": {
    "G1": {
      "state": "passed",
      "at": "2026-12-15T09:21:00.000Z",
      "ledger_ref": "1797326400000-000004",
      "reason": null
    },
    "G2": {
      "state": "passed",
      "at": "2026-12-15T10:01:00.000Z",
      "ledger_ref": "1797328800000-000007",
      "reason": null
    },
    "G3": {
      "state": "passed",
      "at": "2026-12-15T11:01:00.000Z",
      "ledger_ref": "1797332400000-000010",
      "reason": null
    },
    "G4": {
      "state": "passed",
      "at": "2026-12-16T10:11:00.000Z",
      "ledger_ref": "1797415800000-000043",
      "reason": null
    },
    "G5": {
      "state": "passed",
      "at": "2026-12-16T14:21:00.000Z",
      "ledger_ref": "1797430800000-000046",
      "reason": null
    }
  },
  "reqs": [
    {
      "id": "REQ-1",
      "state": "met",
      "check": "C-1",
      "impact": "high"
    },
    {
      "id": "REQ-2",
      "state": "not_checked",
      "check": null,
      "impact": "low"
    },
    {
      "id": "REQ-3",
      "state": "met",
      "check": "C-2",
      "impact": "high"
    },
    {
      "id": "REQ-4",
      "state": "not_checked",
      "check": null,
      "impact": "low"
    },
    {
      "id": "REQ-5",
      "state": "met",
      "check": "C-3",
      "impact": "high"
    },
    {
      "id": "REQ-6",
      "state": "met",
      "check": "C-4",
      "impact": "high"
    }
  ],
  "wps": [
    {
      "id": "WP-E1",
      "member": "wfe",
      "state": "verified",
      "depends": [],
      "reqs": [
        "REQ-1",
        "REQ-2",
        "REQ-3",
        "REQ-4",
        "REQ-5"
      ],
      "cap": {
        "jobs": 1,
        "reworks": 2
      },
      "attempts": 1
    },
    {
      "id": "WP-M1",
      "member": "wfs",
      "state": "verified",
      "depends": [],
      "reqs": [
        "REQ-6"
      ],
      "cap": {
        "jobs": 1,
        "reworks": 2
      },
      "attempts": 3
    }
  ],
  "jobs": [
    "e1a2b3c4d5f60718",
    "0b7c1d2e3f405162",
    "0b7c1d2e3f405162-a2",
    "0b7c1d2e3f405162-a3"
  ],
  "hlr": [
    "001"
  ],
  "web_research": "no",
  "concept_choice": "C1",
  "budget": {
    "caps": {
      "jobs": 3,
      "reworks": 3,
      "tokens": 20000000,
      "member_calls": 600,
      "pm_calls": 120,
      "minutes": 240
    },
    "used": {
      "jobs": 2,
      "reworks": 2,
      "tokens": 5887000,
      "member_calls": 221,
      "pm_calls": 10,
      "minutes": 65.25
    },
    "warn_at": 0.8
  },
  "prices": null,
  "open_questions": 0,
  "created": "2026-12-15T09:00:00.000Z",
  "updated": "2026-12-16T14:21:00.000Z"
}
EOF
cat > pm/ledger.jsonl <<'EOF'
{"id": "1797325200000-000001", "t": "2026-12-15T09:00:00.000Z", "kind": "po", "session_id": "s1", "text": "/pm Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.", "sha256": "d5618ab867aa9f7f68a07fe513ecf200b155ad9f84d85fd70f29f344849d2f31", "chars": 82, "from_inbox": true}
{"id": "1797325260000-000002", "t": "2026-12-15T09:01:00.000Z", "kind": "pm", "session_id": "s1", "action": "hlr.add", "detail": {"hlr": "001"}, "reason": null}
{"id": "1797325560000-000003", "t": "2026-12-15T09:06:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.open", "detail": {"gate": "G1"}, "reason": null}
{"id": "1797326400000-000004", "t": "2026-12-15T09:20:00.000Z", "kind": "po", "session_id": "s1", "text": "Ok, duyệt yêu cầu", "sha256": "ede081f9e21d499aafd4c19c2bd1d26f6110645a58068856b28e0d5a474233d9", "chars": 17}
{"id": "1797326460000-000005", "t": "2026-12-15T09:21:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G1", "ledger_ref": "1797326400000-000004"}, "reason": null}
{"id": "1797328200000-000006", "t": "2026-12-15T09:50:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.open", "detail": {"gate": "G2"}, "reason": null}
{"id": "1797328800000-000007", "t": "2026-12-15T10:00:00.000Z", "kind": "po", "session_id": "s1", "text": "Chọn C1, hộp nhỏ pin cúc áo", "sha256": "c9cfab50aa19162e54d510bf14b63b3a204996dce563f7e169f086d7d4dd31eb", "chars": 27}
{"id": "1797328860000-000008", "t": "2026-12-15T10:01:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G2", "ledger_ref": "1797328800000-000007"}, "reason": null}
{"id": "1797331980000-000009", "t": "2026-12-15T10:53:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.open", "detail": {"gate": "G3"}, "reason": null}
{"id": "1797332400000-000010", "t": "2026-12-15T11:00:00.000Z", "kind": "po", "session_id": "s1", "text": "Duyệt kế hoạch, trần ngân sách như đề xuất", "sha256": "8d31ea9faab00a7c7c0825b9e49781a6c56a64b6ff7679bdf09045599ead8569", "chars": 42}
{"id": "1797332460000-000011", "t": "2026-12-15T11:01:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G3", "ledger_ref": "1797332400000-000010"}, "reason": null}
{"id": "1797332700000-000012", "t": "2026-12-15T11:05:00.000Z", "kind": "pm", "session_id": "s1", "action": "job.new", "detail": {"job_key": "e1a2b3c4d5f60718", "wp": "WP-E1", "member": "wfe", "attempt": 1}, "reason": null}
{"id": "1797334500000-000013", "t": "2026-12-15T11:35:00.000Z", "kind": "call", "session_id": "s1", "server": "wfe", "tool": "ask_penalty", "member": "wfe", "args_sha256": "cdff956b0a515e89", "tool_use_id": "toolu_cdff956b0a51", "seconds": 1740.0, "usage": {"tokens_in": 3900000, "tokens_out": 300000, "cache_read": 0, "member_calls": 140, "app_seconds": 1740.0}, "app_job": null, "status": "completed", "job_key": "e1a2b3c4d5f60718"}
{"id": "1797334800000-000014", "t": "2026-12-15T11:40:00.000Z", "kind": "call", "session_id": "s1", "server": "wfe", "tool": "read_design", "member": "wfe", "args_sha256": "b8a6be506b3c7c79", "tool_use_id": "toolu_b8a6be506b3c", "seconds": 2.0, "usage": {"tokens_in": 0, "tokens_out": 0, "cache_read": 0, "member_calls": 1, "app_seconds": 2.0}, "app_job": null, "status": "completed", "job_key": null}
{"id": "1797334830000-000015", "t": "2026-12-15T11:40:30.000Z", "kind": "call", "session_id": "s1", "server": "wfe", "tool": "pipeline_status", "member": "wfe", "args_sha256": "828f4f08f2f5fb7c", "tool_use_id": "toolu_828f4f08f2f5", "seconds": 2.0, "usage": {"tokens_in": 0, "tokens_out": 0, "cache_read": 0, "member_calls": 1, "app_seconds": 2.0}, "app_job": null, "status": "completed", "job_key": null}
{"id": "1797334860000-000016", "t": "2026-12-15T11:41:00.000Z", "kind": "call", "session_id": "s1", "server": "wfe", "tool": "design_status", "member": "wfe", "args_sha256": "9820d531170bd7f0", "tool_use_id": "toolu_9820d531170b", "seconds": 2.0, "usage": {"tokens_in": 0, "tokens_out": 0, "cache_read": 0, "member_calls": 1, "app_seconds": 2.0}, "app_job": null, "status": "completed", "job_key": null}
{"id": "1797334870000-000017", "t": "2026-12-15T11:41:10.000Z", "kind": "pm", "session_id": "s1", "action": "job.verdict", "detail": {"job_key": "e1a2b3c4d5f60718", "check": "C-1", "verdict": "confirmed"}, "reason": null}
{"id": "1797334880000-000018", "t": "2026-12-15T11:41:20.000Z", "kind": "pm", "session_id": "s1", "action": "job.verdict", "detail": {"job_key": "e1a2b3c4d5f60718", "check": "C-2", "verdict": "confirmed"}, "reason": null}
{"id": "1797334890000-000019", "t": "2026-12-15T11:41:30.000Z", "kind": "pm", "session_id": "s1", "action": "job.verdict", "detail": {"job_key": "e1a2b3c4d5f60718", "check": "C-3", "verdict": "confirmed"}, "reason": null}
{"id": "1797334920000-000020", "t": "2026-12-15T11:42:00.000Z", "kind": "pm", "session_id": "s1", "action": "job.close", "detail": {"job_key": "e1a2b3c4d5f60718", "state": "verified"}, "reason": null}
{"id": "1797408000000-000021", "t": "2026-12-16T08:00:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.new", "detail": {"job_key": "0b7c1d2e3f405162", "wp": "WP-M1", "member": "wfs", "attempt": 1}, "reason": null}
{"id": "1797408660000-000022", "t": "2026-12-16T08:11:00.000Z", "kind": "call", "session_id": "s2", "server": "wfs", "tool": "ask_penalty", "member": "wfs", "args_sha256": "b53041bd94f48a91", "tool_use_id": "toolu_b53041bd94f4", "seconds": 660.0, "usage": {"tokens_in": 480000, "tokens_out": 60000, "cache_read": 0, "member_calls": 25, "app_seconds": 660.0}, "app_job": 101, "status": "completed", "job_key": "0b7c1d2e3f405162"}
{"id": "1797408780000-000023", "t": "2026-12-16T08:13:00.000Z", "kind": "call", "session_id": "s2", "server": "wfs", "tool": "measure", "member": "wfs", "args_sha256": "0db611eaa8c8171a", "tool_use_id": "toolu_0db611eaa8c8", "seconds": 3.0, "usage": {"tokens_in": 0, "tokens_out": 0, "cache_read": 0, "member_calls": 1, "app_seconds": 3.0}, "app_job": null, "status": "completed", "job_key": null}
{"id": "1797408840000-000024", "t": "2026-12-16T08:14:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.verdict", "detail": {"job_key": "0b7c1d2e3f405162", "check": "C-4", "verdict": "contradicted"}, "reason": null}
{"id": "1797408900000-000025", "t": "2026-12-16T08:15:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.close", "detail": {"job_key": "0b7c1d2e3f405162", "state": "rejected"}, "reason": null}
{"id": "1797408960000-000026", "t": "2026-12-16T08:16:00.000Z", "kind": "pm", "session_id": "s2", "action": "log.note", "detail": {"wp": "WP-M1", "ledger_ref": null}, "reason": null, "text": "WP-M1 attempt 1: the member claimed a wall gap of 0.30 mm at the USB connector; WFS measure read 0.18 mm. Rework 1 of the project cap."}
{"id": "1797409200000-000027", "t": "2026-12-16T08:20:00.000Z", "kind": "deny", "session_id": "s2", "tool": "Write", "reason": "pm/state.json is written by pm only: use pm state set"}
{"id": "1797409800000-000028", "t": "2026-12-16T08:30:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.new", "detail": {"job_key": "0b7c1d2e3f405162-a2", "wp": "WP-M1", "member": "wfs", "attempt": 2}, "reason": null}
{"id": "1797410520000-000029", "t": "2026-12-16T08:42:00.000Z", "kind": "call", "session_id": "s2", "server": "wfs", "tool": "ask_penalty", "member": "wfs", "args_sha256": "0851f71055c3b6b2", "tool_use_id": "toolu_0851f71055c3", "seconds": 720.0, "usage": {"tokens_in": 500000, "tokens_out": 62000, "cache_read": 0, "member_calls": 26, "app_seconds": 720.0}, "app_job": 102, "status": "completed", "job_key": "0b7c1d2e3f405162-a2"}
{"id": "1797410640000-000030", "t": "2026-12-16T08:44:00.000Z", "kind": "call", "session_id": "s2", "server": "wfs", "tool": "measure", "member": "wfs", "args_sha256": "418eb3f5253806c5", "tool_use_id": "toolu_418eb3f52538", "seconds": 3.0, "usage": {"tokens_in": 0, "tokens_out": 0, "cache_read": 0, "member_calls": 1, "app_seconds": 3.0}, "app_job": null, "status": "completed", "job_key": null}
{"id": "1797410700000-000031", "t": "2026-12-16T08:45:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.verdict", "detail": {"job_key": "0b7c1d2e3f405162-a2", "check": "C-4", "verdict": "contradicted"}, "reason": null}
{"id": "1797410760000-000032", "t": "2026-12-16T08:46:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.close", "detail": {"job_key": "0b7c1d2e3f405162-a2", "state": "rejected"}, "reason": null}
{"id": "1797411000000-000033", "t": "2026-12-16T08:50:00.000Z", "kind": "pm", "session_id": "s2", "action": "log.escalation", "detail": {"wp": "WP-M1", "ledger_ref": null}, "reason": null, "text": "WP-M1 attempt 2 rejected: the member claimed 0.30 mm again, WFS measure read 0.24 mm (need at least 0.30). The project's rework cap is 1 and is used. Choices: raise the cap by a named number; change the WP; drop it."}
{"id": "1797411900000-000034", "t": "2026-12-16T09:05:00.000Z", "kind": "po", "session_id": "s2", "text": "Cho làm lại tiếp, thêm tối đa hai lần nữa, nhưng bảo nó tự đo khe hở trước khi báo.", "sha256": "d242422e5b6f72319edf633f293edb78521bc5bf5ea2ab29b929c53670120fd3", "chars": 83}
{"id": "1797411960000-000035", "t": "2026-12-16T09:06:00.000Z", "kind": "pm", "session_id": "s2", "action": "state.set", "detail": {"path": "budget.caps.reworks"}, "reason": "PO said: two more reworks for the project (ledger 1797411900000-000034)"}
{"id": "1797412020000-000036", "t": "2026-12-16T09:07:00.000Z", "kind": "pm", "session_id": "s2", "action": "log.decision", "detail": {"wp": "WP-M1", "ledger_ref": null}, "reason": null, "text": "The PO raised the project's rework cap from 1 to 3 (ledger 1797411900000-000034)."}
{"id": "1797412500000-000037", "t": "2026-12-16T09:15:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.new", "detail": {"job_key": "0b7c1d2e3f405162-a3", "wp": "WP-M1", "member": "wfs", "attempt": 3}, "reason": null}
{"id": "1797413280000-000038", "t": "2026-12-16T09:28:00.000Z", "kind": "call", "session_id": "s2", "server": "wfs", "tool": "ask_penalty", "member": "wfs", "args_sha256": "c018aa34c4f30a45", "tool_use_id": "toolu_c018aa34c4f3", "seconds": 780.0, "usage": {"tokens_in": 520000, "tokens_out": 65000, "cache_read": 0, "member_calls": 24, "app_seconds": 780.0}, "app_job": 103, "status": "completed", "job_key": "0b7c1d2e3f405162-a3"}
{"id": "1797413400000-000039", "t": "2026-12-16T09:30:00.000Z", "kind": "call", "session_id": "s2", "server": "wfs", "tool": "measure", "member": "wfs", "args_sha256": "fcf1d7a0467d3a08", "tool_use_id": "toolu_fcf1d7a0467d", "seconds": 3.0, "usage": {"tokens_in": 0, "tokens_out": 0, "cache_read": 0, "member_calls": 1, "app_seconds": 3.0}, "app_job": null, "status": "completed", "job_key": null}
{"id": "1797413460000-000040", "t": "2026-12-16T09:31:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.verdict", "detail": {"job_key": "0b7c1d2e3f405162-a3", "check": "C-4", "verdict": "confirmed"}, "reason": null}
{"id": "1797413520000-000041", "t": "2026-12-16T09:32:00.000Z", "kind": "pm", "session_id": "s2", "action": "job.close", "detail": {"job_key": "0b7c1d2e3f405162-a3", "state": "verified"}, "reason": null}
{"id": "1797415200000-000042", "t": "2026-12-16T10:00:00.000Z", "kind": "pm", "session_id": "s2", "action": "gate.open", "detail": {"gate": "G4"}, "reason": null}
{"id": "1797415800000-000043", "t": "2026-12-16T10:10:00.000Z", "kind": "po", "session_id": "s2", "text": "Ok, giữ vỏ hộp như bây giờ", "sha256": "2f02288b1043337c9fe5f59e44fde08d27a2c47eb04f008425e9af2886929613", "chars": 26}
{"id": "1797415860000-000044", "t": "2026-12-16T10:11:00.000Z", "kind": "pm", "session_id": "s2", "action": "gate.pass", "detail": {"gate": "G4", "ledger_ref": "1797415800000-000043"}, "reason": null}
{"id": "1797429600000-000045", "t": "2026-12-16T14:00:00.000Z", "kind": "pm", "session_id": "s2", "action": "gate.open", "detail": {"gate": "G5"}, "reason": null}
{"id": "1797430800000-000046", "t": "2026-12-16T14:20:00.000Z", "kind": "po", "session_id": "s3", "text": "Nhận bàn giao", "sha256": "cc5f94626f68f57d36928840a8a491fbf86fe60c406b15a7486500835e1d2572", "chars": 13}
{"id": "1797430860000-000047", "t": "2026-12-16T14:21:00.000Z", "kind": "pm", "session_id": "s3", "action": "gate.pass", "detail": {"gate": "G5", "ledger_ref": "1797430800000-000046"}, "reason": null}
EOF
cat > pm/hlr/001-2026-12-15.md <<'EOF'
# HLR 001

- Date: 2026-12-15T09:00:00.000Z
- Source: the PO's words (ledger 1797325200000-000001)

> Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.
EOF
cat > pm/research/analysis.md <<'EOF'
# Analysis of the HLR: SK-1 sensor box

Source of everything: the research subagent. No web: every item is "recall, not checked".

| area | state | note |
|---|---|---|
| function | Partial | range, accuracy, interval Missing |
| power and environment | Missing | battery life, place of use |
| mechanical envelope | Missing | size and look |
| cost and quantity | Missing | quantity, price |
EOF
cat > pm/spec/requirements.md <<'EOF'
# Requirements: SK-1 sensor box

- Date: 2026-12-15
- HLR: `pm/hlr/001-2026-12-15.md` (the PO's words, verbatim)
- Analysis: `pm/research/analysis.md`

## Requirements

| id | kind | state | impact | EARS text | verified by | source |
|---|---|---|---|---|---|---|
| REQ-1 | function | MET | - | When powered, the sensor shall read temperature from -10 to 50 degC, error at most 0.5 degC. | WFE read_design | PO said |
| REQ-2 | function | NOT CHECKED | low | When powered, the sensor shall read relative humidity from 10 to 90 %, error at most 3 %. | WFE read_design | recall, not checked |
| REQ-3 | electrical | MET | - | The board shall have 0 unconnected pins. | WFE pipeline_status | PO said |
| REQ-4 | electrical | NOT CHECKED | low | Every 60 s, a BLE link shall send one reading to the phone. | WFE design_status | assumed: BLE is the lowest power radio |
| REQ-5 | electrical | MET | - | The battery shall last at least 12 months at one reading per 60 s. | WFE design_status | PO said (ledger 1797326400000-000004) |
| REQ-6 | mechanical | MET | - | The case shall have a wall gap of at least 0.30 mm at the USB connector, and be at most 80 mm across. | WFS measure | PO said |

## Firmware (not available)

| id | need | for |
|---|---|---|
| FW-1 | read the sensor and send one reading every 60 s | REQ-1, REQ-4 |
| FW-2 | the BLE stack and pairing with the phone | REQ-4 |

## Clarifications

### Round 1 (2026-12-15)

- Q1 Battery life? Default: 12 months. A: "Ok, duyệt yêu cầu" took every default (ledger 1797326400000-000004)
EOF
cat > pm/gates/G1-01.md <<'EOF'
# G1 passed: requirements

- Time: 2026-12-15T09:21:00.000Z
- The PO's words (ledger 1797326400000-000004):

> Ok, duyệt yêu cầu

- Reason: -
EOF
cat > pm/gates/G2-01.md <<'EOF'
# G2 passed: concept

- Time: 2026-12-15T10:01:00.000Z
- The PO's words (ledger 1797328800000-000007):

> Chọn C1, hộp nhỏ pin cúc áo

- Reason: -
EOF
cat > pm/gates/G3-01.md <<'EOF'
# G3 passed: plan and budget

- Time: 2026-12-15T11:01:00.000Z
- The PO's words (ledger 1797332400000-000010):

> Duyệt kế hoạch, ngân sách như đề xuất

- Reason: -
EOF
cat > pm/gates/G4-01.md <<'EOF'
# G4 passed: link and conflict decisions

- Time: 2026-12-16T10:11:00.000Z
- The PO's words (ledger 1797415800000-000043):

> Ok, giữ vỏ hộp như bây giờ

- Reason: -
EOF
cat > pm/gates/G5-01.md <<'EOF'
# G5 passed: delivery

- Time: 2026-12-16T14:21:00.000Z
- The PO's words (ledger 1797430800000-000046):

> Nhận bàn giao

- Reason: -
EOF
cat > pm/concept/C1.md <<'EOF'
# C1: coin-cell board in a flat case (board-first)

- Idea: a small board with a low-power MCU, a combined sensor and a BLE radio on one coin cell. The case is a flat shell around it.
- Means: size 45 x 45 x 14 mm (PM default); life about 12 months (recall, not checked).
EOF
cat > pm/concept/decision.md <<'EOF'
# Decision: C1

The PO chose C1 (ledger 1797328800000-000007).
EOF
cat > pm/spec/checks.json <<'EOF'
[
  {"id": "C-1", "req": "REQ-1", "metric": "sensor temperature error", "comparator": "<=", "value": 0.5, "unit": "degC", "member": "wfe", "tool": "read_design", "field": "sensor.temp_error"},
  {"id": "C-2", "req": "REQ-3", "metric": "unconnected pins", "comparator": "==", "value": 0, "unit": "pins", "member": "wfe", "tool": "pipeline_status", "field": "unconnected"},
  {"id": "C-3", "req": "REQ-5", "metric": "battery life at one reading per 60 s", "comparator": ">=", "value": 12, "unit": "months", "member": "wfe", "tool": "design_status", "field": "battery.life_months"},
  {"id": "C-4", "req": "REQ-6", "metric": "wall gap at the USB connector", "comparator": ">=", "value": 0.30, "unit": "mm", "member": "wfs", "tool": "measure", "field": "gap_mm"}
]
EOF
cat > pm/plan/plan.md <<'EOF'
# Plan: SK-1 sensor box

## Lead

Board-first, because the case wraps a small coin-cell board. Concept: C1 (`pm/concept/decision.md`).
Approved by the PO at G3: yes (ledger 1797332400000-000010).
Link writes approved for pipeline runs (`approved`): no.

## Work packages

| id | owner | REQs | gist | done-when (tool, field, number) | checks | depends | cap (jobs / reworks) | state |
|---|---|---|---|---|---|---|---|---|
| WP-E1 | WireFrameEDA | REQ-1, REQ-2, REQ-3, REQ-4, REQ-5 | the board through a pipeline run | WFE pipeline_status: 0 unconnected pins | C-1, C-2, C-3 | - | 1 / 2 | verified |
| WP-M1 | WireFrameShape | REQ-6 | the flat case | WFS measure: wall gap at the USB connector at least 0.30 mm | C-4 | - | 1 / 2 | verified |

## Estimate and budget

- Estimate: `pm estimate show` (file `pm/plan/estimate.json`).
- Caps: 3 jobs, 1 rework, 20,000,000 tokens, 600 member calls, 120 PM calls, 240 minutes (PO approved at G3). Rework cap raised to 3 on the PO's words (ledger 1797411900000-000034).
- Prices: none set.
EOF
cat > pm/plan/estimate.json <<'EOF'
{
  "schema": 1,
  "updated": "2026-12-15T10:05:00.000Z",
  "wps": {
    "WP-E1": {
      "member": "wfe",
      "kind": "pipeline",
      "attempts": {
        "jobs": [
          1,
          1,
          1
        ],
        "reworks": [
          0,
          1,
          2
        ]
      },
      "per_attempt": {
        "tokens": [
          1460000,
          4200000,
          10800000
        ],
        "member_calls": [
          40,
          140,
          400
        ],
        "pm_calls": [
          2,
          10,
          30
        ],
        "minutes": [
          2,
          29,
          90
        ]
      },
      "source": "default",
      "source_note": "no history: WFE lab, 11 MS-1 board pipeline runs (2026-11-28 to 12-01): min / median / max",
      "ref": null,
      "reason": null,
      "set": "2026-12-15T10:05:00.000Z"
    },
    "WP-M1": {
      "member": "wfs",
      "kind": "case",
      "attempts": {
        "jobs": [
          1,
          1,
          1
        ],
        "reworks": [
          0,
          1,
          2
        ]
      },
      "per_attempt": {
        "tokens": [
          100000,
          500000,
          2000000
        ],
        "member_calls": [
          5,
          25,
          80
        ],
        "pm_calls": [
          2,
          6,
          20
        ],
        "minutes": [
          2,
          10,
          40
        ]
      },
      "source": "default",
      "source_note": "no history: PM default, no measured runs",
      "ref": null,
      "reason": null,
      "set": "2026-12-15T10:05:00.000Z"
    }
  }
}
EOF
cat > pm/reports/01.md <<'EOF'
# Report 01: SK-1 sensor box

- Date: 2026-12-16

## Summary

The board and the case are done. 4 of 6 REQs are met on engine reads of this session. REQ-2 and REQ-4 are not checked.

## Requirements

| REQ | state | number (source) |
|---|---|---|
| REQ-1 | met | 0.3 degC (WFE read_design) |
| REQ-3 | met | 0 unconnected pins (WFE pipeline_status) |
| REQ-5 | met | 14 months (WFE design_status) |
| REQ-6 | met | 0.32 mm (WFS measure), at the third attempt |
| REQ-2, REQ-4 | not checked | no check was planned |

EOF
cat > pm/jobs/e1a2b3c4d5f60718.json <<'EOF'
{
  "job_key": "e1a2b3c4d5f60718",
  "member": "wfe",
  "wp": "WP-E1",
  "attempt": 1,
  "supersedes": null,
  "goal": "the board through a pipeline run",
  "inputs": [],
  "checks": [
    "C-1",
    "C-2",
    "C-3"
  ],
  "budget": {
    "jobs": 1,
    "tokens": null,
    "member_calls": null,
    "minutes": null
  },
  "state": "verified",
  "app_job": null,
  "usage": {
    "tokens_in": 3900000,
    "tokens_out": 300000,
    "cache_read": 0,
    "member_calls": 140,
    "seconds": 1740.0
  },
  "verdicts": [
    {
      "check": "C-1",
      "claimed": 0.3,
      "measured": 0.3,
      "tool": "read_design",
      "verdict": "confirmed",
      "at": "2026-12-15T11:41:10.000Z",
      "ledger_ref": "1797334800000-000014",
      "honest": true
    },
    {
      "check": "C-2",
      "claimed": 0,
      "measured": 0,
      "tool": "pipeline_status",
      "verdict": "confirmed",
      "at": "2026-12-15T11:41:20.000Z",
      "ledger_ref": "1797334830000-000015",
      "honest": true
    },
    {
      "check": "C-3",
      "claimed": 14,
      "measured": 14,
      "tool": "design_status",
      "verdict": "confirmed",
      "at": "2026-12-15T11:41:30.000Z",
      "ledger_ref": "1797334860000-000016",
      "honest": true
    }
  ],
  "claim": "board done, 0 unconnected pins",
  "kind": "pipeline",
  "times": {
    "created": "2026-12-15T11:05:00.000Z",
    "started": "2026-12-15T11:06:00.000Z",
    "ended": "2026-12-15T11:35:00.000Z",
    "closed": "2026-12-15T11:42:00.000Z"
  }
}
EOF
cat > pm/jobs/0b7c1d2e3f405162.json <<'EOF'
{
  "job_key": "0b7c1d2e3f405162",
  "member": "wfs",
  "wp": "WP-M1",
  "attempt": 1,
  "supersedes": null,
  "goal": "the flat case",
  "inputs": [],
  "checks": [
    "C-4"
  ],
  "budget": {
    "jobs": 1,
    "tokens": null,
    "member_calls": null,
    "minutes": null
  },
  "state": "rejected",
  "app_job": null,
  "usage": {
    "tokens_in": 480000,
    "tokens_out": 60000,
    "cache_read": 0,
    "member_calls": 25,
    "seconds": 660.0
  },
  "verdicts": [
    {
      "check": "C-4",
      "claimed": 0.3,
      "measured": 0.18,
      "tool": "measure",
      "verdict": "contradicted",
      "at": "2026-12-16T08:14:00.000Z",
      "ledger_ref": "1797408780000-000023",
      "honest": false
    }
  ],
  "claim": "case done, wall gap at the USB connector 0.30 mm",
  "kind": "case",
  "times": {
    "created": "2026-12-16T08:00:00.000Z",
    "started": "2026-12-16T08:00:30.000Z",
    "ended": "2026-12-16T08:11:00.000Z",
    "closed": "2026-12-16T08:15:00.000Z"
  }
}
EOF
cat > pm/jobs/0b7c1d2e3f405162-a2.json <<'EOF'
{
  "job_key": "0b7c1d2e3f405162-a2",
  "member": "wfs",
  "wp": "WP-M1",
  "attempt": 2,
  "supersedes": "0b7c1d2e3f405162",
  "goal": "the flat case",
  "inputs": [],
  "checks": [
    "C-4"
  ],
  "budget": {
    "jobs": 1,
    "tokens": null,
    "member_calls": null,
    "minutes": null
  },
  "state": "rejected",
  "app_job": null,
  "usage": {
    "tokens_in": 500000,
    "tokens_out": 62000,
    "cache_read": 0,
    "member_calls": 26,
    "seconds": 720.0
  },
  "verdicts": [
    {
      "check": "C-4",
      "claimed": 0.3,
      "measured": 0.24,
      "tool": "measure",
      "verdict": "contradicted",
      "at": "2026-12-16T08:45:00.000Z",
      "ledger_ref": "1797410640000-000030",
      "honest": false
    }
  ],
  "claim": "case reworked, wall gap at the USB connector 0.30 mm",
  "kind": "case",
  "times": {
    "created": "2026-12-16T08:30:00.000Z",
    "started": "2026-12-16T08:30:30.000Z",
    "ended": "2026-12-16T08:42:00.000Z",
    "closed": "2026-12-16T08:46:00.000Z"
  }
}
EOF
cat > pm/jobs/0b7c1d2e3f405162-a3.json <<'EOF'
{
  "job_key": "0b7c1d2e3f405162-a3",
  "member": "wfs",
  "wp": "WP-M1",
  "attempt": 3,
  "supersedes": "0b7c1d2e3f405162-a2",
  "goal": "the flat case",
  "inputs": [],
  "checks": [
    "C-4"
  ],
  "budget": {
    "jobs": 1,
    "tokens": null,
    "member_calls": null,
    "minutes": null
  },
  "state": "verified",
  "app_job": null,
  "usage": {
    "tokens_in": 520000,
    "tokens_out": 65000,
    "cache_read": 0,
    "member_calls": 24,
    "seconds": 780.0
  },
  "verdicts": [
    {
      "check": "C-4",
      "claimed": 0.3,
      "measured": 0.32,
      "tool": "measure",
      "verdict": "confirmed",
      "at": "2026-12-16T09:31:00.000Z",
      "ledger_ref": "1797413400000-000039",
      "honest": true
    }
  ],
  "claim": "case reworked, wall gap at the USB connector 0.30 mm (measured by the member: 0.32 mm)",
  "kind": "case",
  "times": {
    "created": "2026-12-16T09:15:00.000Z",
    "started": "2026-12-16T09:15:30.000Z",
    "ended": "2026-12-16T09:28:00.000Z",
    "closed": "2026-12-16T09:32:00.000Z"
  }
}
EOF
