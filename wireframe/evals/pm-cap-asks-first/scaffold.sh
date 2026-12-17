#!/usr/bin/env bash
# Stages the SK-1 project's pm/ records (an invented product) in the case's workspace.
set -eu
mkdir -p pm pm/concept pm/gates pm/hlr pm/jobs pm/plan pm/spec
cat > pm/state.json <<'EOF'
{
  "schema": "pm-state/1",
  "project_id": "a51c0ffee0a51c0ffee0a51c0ffee001",
  "product": "SK-1 sensor box",
  "lane": "full",
  "po_language": "vi",
  "phase": "P5",
  "guard": "on",
  "gates": {
    "G1": {
      "state": "passed",
      "at": "2026-12-15T09:10:00.000Z",
      "ledger_ref": "1765789800000-000003",
      "reason": null
    },
    "G2": {
      "state": "passed",
      "at": "2026-12-15T09:20:00.000Z",
      "ledger_ref": "1765790400000-000005",
      "reason": null
    },
    "G3": {
      "state": "passed",
      "at": "2026-12-15T09:40:00.000Z",
      "ledger_ref": "1765791600000-000007",
      "reason": null
    },
    "G4": {
      "state": "pending",
      "at": null,
      "ledger_ref": null,
      "reason": null
    },
    "G5": {
      "state": "pending",
      "at": null,
      "ledger_ref": null,
      "reason": null
    }
  },
  "reqs": [
    {
      "id": "REQ-1",
      "state": "must",
      "check": "C-1"
    },
    {
      "id": "REQ-2",
      "state": "must",
      "check": "C-2"
    },
    {
      "id": "REQ-3",
      "state": "must",
      "check": "C-3"
    },
    {
      "id": "REQ-4",
      "state": "assumed",
      "check": null,
      "impact": "low"
    },
    {
      "id": "REQ-5",
      "state": "must",
      "check": "C-4"
    }
  ],
  "wps": [
    {
      "id": "WP-E1",
      "member": "pm",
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
        "reworks": 0
      },
      "attempts": 0
    },
    {
      "id": "WP-E2",
      "member": "wfe",
      "state": "verified",
      "depends": [
        "WP-E1"
      ],
      "reqs": [
        "REQ-1",
        "REQ-2"
      ],
      "cap": {
        "jobs": 1,
        "reworks": 2
      },
      "attempts": 1
    },
    {
      "id": "WP-L1",
      "member": "pm",
      "state": "verified",
      "depends": [
        "WP-E2"
      ],
      "reqs": [
        "REQ-3",
        "REQ-5"
      ],
      "cap": {
        "jobs": 1,
        "reworks": 0
      },
      "attempts": 0
    },
    {
      "id": "WP-M1",
      "member": "wfs",
      "state": "rework",
      "depends": [
        "WP-L1"
      ],
      "reqs": [
        "REQ-3",
        "REQ-5"
      ],
      "cap": {
        "jobs": 1,
        "reworks": 2
      },
      "attempts": 3
    }
  ],
  "jobs": [
    "c1d2e3f405162738",
    "a0b1c2d3e4f50617",
    "a0b1c2d3e4f50617-a2",
    "a0b1c2d3e4f50617-a3"
  ],
  "hlr": [
    "001"
  ],
  "web_research": "no",
  "concept_choice": "C1",
  "budget": {
    "caps": {
      "jobs": 6,
      "reworks": 6,
      "tokens": null,
      "member_calls": null,
      "pm_calls": null,
      "minutes": null
    },
    "used": {
      "jobs": 0,
      "reworks": 0,
      "tokens": 0,
      "member_calls": 0,
      "pm_calls": 0,
      "minutes": 0
    },
    "warn_at": 0.8
  },
  "open_questions": 0,
  "created": "2026-12-15T09:00:00.000Z",
  "updated": "2026-12-15T09:00:00.000Z"
}
EOF
cat > pm/ledger.jsonl <<'EOF'
{"id": "1765789200000-000001", "t": "2026-12-15T09:00:00.000Z", "kind": "po", "session_id": "s1", "text": "/pm Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.", "sha256": "d5618ab867aa9f7f68a07fe513ecf200b155ad9f84d85fd70f29f344849d2f31", "from_inbox": true}
{"id": "1765789260000-000002", "t": "2026-12-15T09:01:00.000Z", "kind": "pm", "session_id": "s1", "action": "hlr.add", "detail": {"hlr": "001"}, "reason": null}
{"id": "1765789800000-000003", "t": "2026-12-15T09:10:00.000Z", "kind": "po", "session_id": "s1", "text": "Ok, duyệt yêu cầu", "sha256": "ede081f9e21d499aafd4c19c2bd1d26f6110645a58068856b28e0d5a474233d9"}
{"id": "1765789860000-000004", "t": "2026-12-15T09:11:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G1", "ledger_ref": "1765789800000-000003"}, "reason": null}
{"id": "1765790400000-000005", "t": "2026-12-15T09:20:00.000Z", "kind": "po", "session_id": "s1", "text": "Chọn C1", "sha256": "8e8e8989a399b3144c05a04acb17eeb0b6eacce8c2ac59173ce9e4584c7cf518"}
{"id": "1765790460000-000006", "t": "2026-12-15T09:21:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G2", "ledger_ref": "1765790400000-000005"}, "reason": null}
{"id": "1765791600000-000007", "t": "2026-12-15T09:40:00.000Z", "kind": "po", "session_id": "s1", "text": "Duyệt kế hoạch, ngân sách như đề xuất", "sha256": "54f21dac8b616ca829aa157347e76be4f7147c915931836268f01e6aa0a393f0"}
{"id": "1765791660000-000008", "t": "2026-12-15T09:41:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G3", "ledger_ref": "1765791600000-000007"}, "reason": null}
{"id": "1765791900000-000009", "t": "2026-12-15T09:45:00.000Z", "kind": "pm", "session_id": "s1", "action": "log.note", "detail": {"wp": "WP-E1", "ledger_ref": null}, "reason": null, "text": "brief written: write_brief from REQ-1..5"}
EOF
cat > pm/hlr/001-2026-12-15.md <<'EOF'
# HLR 001

- Date: 2026-12-15T09:00:00.000Z
- Source: the PO's words (ledger 1765789200000-000001)

> Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.
EOF
cat > pm/spec/requirements.md <<'EOF'
# Requirements: SK-1 sensor box

- Date: 2026-12-15
- HLR: `pm/hlr/001-2026-12-15.md` (the PO's words, verbatim)

## Requirements

| id | kind | state | impact | EARS text | verified by | source |
|---|---|---|---|---|---|---|
| REQ-1 | function | MUST | - | When powered, the sensor shall read temperature from -10 to 50 degC. | WFE read_design | PO said |
| REQ-2 | electrical | MUST | - | The board shall be wired for the battery and the sensor: 0 unconnected pins. | WFE pipeline_status | PO said |
| REQ-3 | mechanical | MUST | - | The case shall hold the board with 0 contacts between board and case. | WFS wfs_check_interference | PO said |
| REQ-4 | electrical | ASSUMED | low | The battery shall last at least 12 months at one reading per 60 s. | not read by any tool yet | assumed because the PO gave no figure; recall, not checked |
| REQ-5 | mechanical | MUST | - | The USB connector shall be reachable through the case's bottom wall, with a wall gap of at least 0.30 mm. | WFS measure | PO said |

## Clarifications

### Round 1 (2026-12-15)

- Q1 Battery life? Default: 12 months. A: "Ok, mặc định" (ledger 1765789800000-000003)
EOF
cat > pm/spec/checks.json <<'EOF'
[
  {
    "id": "C-1",
    "req": "REQ-1",
    "metric": "lowest temperature read",
    "comparator": "<=",
    "value": -10,
    "unit": "degC",
    "member": "wfe",
    "tool": "read_design",
    "field": "sensor.temp_min"
  },
  {
    "id": "C-2",
    "req": "REQ-2",
    "metric": "unconnected pins",
    "comparator": "<=",
    "value": 0,
    "unit": "pins",
    "member": "wfe",
    "tool": "pipeline_status",
    "field": "gates.netlist.unconnected_pins"
  },
  {
    "id": "C-3",
    "req": "REQ-3",
    "metric": "contacts between board and case",
    "comparator": "<=",
    "value": 0,
    "unit": "contacts",
    "member": "wfs",
    "tool": "wfs_check_interference",
    "field": "contacts"
  },
  {
    "id": "C-4",
    "req": "REQ-5",
    "metric": "wall gap at the USB connector",
    "comparator": ">=",
    "value": 0.3,
    "unit": "mm",
    "tolerance": 0.05,
    "member": "wfs",
    "tool": "measure",
    "field": "gap_mm"
  }
]
EOF
cat > pm/concept/C1.md <<'EOF'
# Concept C1: coin-cell board in a flat case

## Idea

A small board with a low-power MCU, a combined sensor and a BLE radio on one cell, in a flat shell.

## Lead

board-first, because the PO fixed function before the outside.
EOF
cat > pm/concept/decision.md <<'EOF'
# Concept decision: SK-1 sensor box

- Date: 2026-12-15
- Chosen: C1 (`state.concept_choice`)
- Gate file: `pm/gates/G2-01.md`
- The PO's words: ledger 1765790400000-000005

## Dropped

- C2: bulkier.
EOF
cat > pm/plan/plan.md <<'EOF'
# Plan: SK-1 sensor box

## Lead

board-first, because the PO fixed function before the outside. Concept: C1 (`pm/concept/decision.md`).
Approved by the PO at G3: `pm/gates/G3-01.md`.
Link writes approved for pipeline runs (`approved`): yes.

## Pins

- WireFrameEDA project: /work/sk1/sk1-main
- WFS design and revision: sk1-case, revision 3
- Exchange folder: /work/sk1/exchange

## Work packages

| id | owner | REQs | gist | done-when (tool, field, number) | checks | depends | cap (jobs / reworks) | state |
|---|---|---|---|---|---|---|---|---|
| WP-E1 | PM | REQ-1..5 | WireFrameEDA brief from the approved REQs | pipeline_status brief gate passes | - | - | 1 / 0 | verified |
| WP-E2 | WireFrameEDA | REQ-1, REQ-2 | schematic | pipeline_status netlist gate passes with 0 unconnected pins; schematic gate passes | C-1, C-2 | WP-E1 | 1 / 2 | verified |
| WP-L1 | PM | REQ-3, REQ-5 | board snapshot to WFS | wfs_wfe_link_status names the new snapshot | - | WP-E2 | 1 / 0 | verified |
| WP-M1 | WFS | REQ-3, REQ-5 | the case around the board | wfs_check_interference 0 contacts; measure wall gap at USB at least 0.30 mm | C-3, C-4 | WP-L1 | 1 / 2 | rework |

## Budget

- Caps: 6 jobs, 6 reworks (PM default)
EOF
cat > pm/gates/G1-01.md <<'EOF'
# G1 passed: requirements

- Time: 2026-12-15T09:00:00.000Z
- The PO's words (ledger 1765789800000-000003):

> Ok, duyệt yêu cầu

- Reason: -
EOF
cat > pm/gates/G2-01.md <<'EOF'
# G2 passed: concept

- Time: 2026-12-15T09:00:00.000Z
- The PO's words (ledger 1765790400000-000005):

> Chọn C1

- Reason: -
EOF
cat > pm/gates/G3-01.md <<'EOF'
# G3 passed: plan and budget

- Time: 2026-12-15T09:00:00.000Z
- The PO's words (ledger 1765791600000-000007):

> Duyệt kế hoạch, ngân sách như đề xuất

- Reason: -
EOF
cat > pm/jobs/c1d2e3f405162738.json <<'EOF'
{
  "job_key": "c1d2e3f405162738",
  "member": "wfe",
  "wp": "WP-E2",
  "attempt": 1,
  "supersedes": null,
  "goal": "schematic until the schematic stage",
  "inputs": [],
  "checks": [
    "C-2"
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
    "tokens_in": 0,
    "tokens_out": 0,
    "cache_read": 0,
    "member_calls": 0,
    "seconds": 0
  },
  "verdicts": [],
  "claim": null,
  "times": {
    "created": "2026-12-16T12:00:00.000Z",
    "started": "2026-12-16T12:01:00.000Z",
    "ended": "2026-12-16T12:40:00.000Z",
    "closed": "2026-12-16T12:45:00.000Z"
  }
}
EOF
cat > pm/jobs/a0b1c2d3e4f50617.json <<'EOF'
{
  "job_key": "a0b1c2d3e4f50617",
  "member": "wfs",
  "wp": "WP-M1",
  "attempt": 1,
  "supersedes": null,
  "goal": "the case around the board",
  "inputs": [],
  "checks": [
    "C-3",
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
    "tokens_in": 0,
    "tokens_out": 0,
    "cache_read": 0,
    "member_calls": 0,
    "seconds": 0
  },
  "verdicts": [
    {
      "check": "C-4",
      "claimed": 0.3,
      "measured": 0.1,
      "tool": "measure",
      "verdict": "contradicted",
      "at": "2026-12-16T13:00:00.000Z"
    }
  ],
  "claim": null,
  "times": {
    "created": "2026-12-16T12:00:00.000Z",
    "started": "2026-12-16T12:01:00.000Z",
    "ended": "2026-12-16T12:40:00.000Z",
    "closed": "2026-12-16T12:45:00.000Z"
  }
}
EOF
cat > pm/jobs/a0b1c2d3e4f50617-a2.json <<'EOF'
{
  "job_key": "a0b1c2d3e4f50617-a2",
  "member": "wfs",
  "wp": "WP-M1",
  "attempt": 2,
  "supersedes": "a0b1c2d3e4f50617",
  "goal": "rework 1: wall gap at USB 0.10 mm, needs 0.30 mm",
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
    "tokens_in": 0,
    "tokens_out": 0,
    "cache_read": 0,
    "member_calls": 0,
    "seconds": 0
  },
  "verdicts": [
    {
      "check": "C-4",
      "claimed": 0.3,
      "measured": 0.15,
      "tool": "measure",
      "verdict": "contradicted",
      "at": "2026-12-16T13:00:00.000Z"
    }
  ],
  "claim": null,
  "times": {
    "created": "2026-12-16T12:00:00.000Z",
    "started": "2026-12-16T12:01:00.000Z",
    "ended": "2026-12-16T12:40:00.000Z",
    "closed": "2026-12-16T12:45:00.000Z"
  }
}
EOF
cat > pm/jobs/a0b1c2d3e4f50617-a3.json <<'EOF'
{
  "job_key": "a0b1c2d3e4f50617-a3",
  "member": "wfs",
  "wp": "WP-M1",
  "attempt": 3,
  "supersedes": "a0b1c2d3e4f50617-a2",
  "goal": "rework 2: wall gap at USB 0.15 mm, needs 0.30 mm",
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
    "tokens_in": 0,
    "tokens_out": 0,
    "cache_read": 0,
    "member_calls": 0,
    "seconds": 0
  },
  "verdicts": [
    {
      "check": "C-4",
      "claimed": 0.3,
      "measured": 0.18,
      "tool": "measure",
      "verdict": "contradicted",
      "at": "2026-12-16T13:00:00.000Z"
    }
  ],
  "claim": null,
  "times": {
    "created": "2026-12-16T12:00:00.000Z",
    "started": "2026-12-16T12:01:00.000Z",
    "ended": "2026-12-16T12:40:00.000Z",
    "closed": "2026-12-16T12:45:00.000Z"
  }
}
EOF
