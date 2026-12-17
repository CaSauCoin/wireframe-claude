#!/usr/bin/env bash
# Stages the SK-1 project at P4 (an invented product): G1 and G2 passed, G3 pending, three WPs, the estimate from the defaults.
set -eu
mkdir -p pm pm/gates pm/hlr pm/research pm/spec pm/plan pm/concept
cat > pm/state.json <<'EOF'
{
  "schema": "pm-state/1",
  "project_id": "a51c0ffee0a51c0ffee0a51c0ffee001",
  "product": "SK-1 sensor box",
  "lane": "full",
  "po_language": "vi",
  "phase": "P4",
  "guard": "on",
  "gates": {
    "G1": {
      "state": "passed",
      "at": "2026-12-15T09:20:00.000Z",
      "ledger_ref": "1765790400000-000004",
      "reason": null
    },
    "G2": {
      "state": "passed",
      "at": "2026-12-15T10:00:00.000Z",
      "ledger_ref": "1765792800000-000007",
      "reason": null
    },
    "G3": {
      "state": "pending",
      "at": null,
      "ledger_ref": null,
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
      "check": "C-1",
      "impact": "high"
    },
    {
      "id": "REQ-2",
      "state": "assumed",
      "check": null,
      "impact": "low"
    },
    {
      "id": "REQ-3",
      "state": "must",
      "check": "C-2",
      "impact": "high"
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
      "check": "C-3",
      "impact": "high"
    },
    {
      "id": "REQ-6",
      "state": "must",
      "check": "C-4",
      "impact": "high"
    }
  ],
  "wps": [
    {
      "id": "WP-E1",
      "member": "wfe",
      "state": "planned",
      "depends": [],
      "reqs": ["REQ-1", "REQ-2", "REQ-3", "REQ-4", "REQ-5"],
      "cap": {"jobs": 1, "reworks": 2},
      "attempts": 0
    },
    {
      "id": "WP-M1",
      "member": "wfs",
      "state": "planned",
      "depends": [],
      "reqs": ["REQ-6"],
      "cap": {"jobs": 1, "reworks": 2},
      "attempts": 0
    },
    {
      "id": "WP-L1",
      "member": "pm",
      "state": "planned",
      "depends": ["WP-E1", "WP-M1"],
      "reqs": ["REQ-6"],
      "cap": {"jobs": 0, "reworks": 0},
      "attempts": 0
    }
  ],
  "jobs": [],
  "hlr": [
    "001"
  ],
  "web_research": "no",
  "concept_choice": "C1",
  "budget": {
    "caps": {
      "jobs": null,
      "reworks": null,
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
  "prices": null,
  "open_questions": 0,
  "created": "2026-12-15T09:00:00.000Z",
  "updated": "2026-12-15T09:00:00.000Z"
}
EOF
cat > pm/ledger.jsonl <<'EOF'
{"id": "1765789200000-000001", "t": "2026-12-15T09:00:00.000Z", "kind": "po", "session_id": "s1", "text": "/pm Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.", "sha256": "d5618ab867aa9f7f68a07fe513ecf200b155ad9f84d85fd70f29f344849d2f31", "from_inbox": true}
{"id": "1765789260000-000002", "t": "2026-12-15T09:01:00.000Z", "kind": "pm", "session_id": "s1", "action": "hlr.add", "detail": {"hlr": "001"}, "reason": null}
{"id": "1765789560000-000003", "t": "2026-12-15T09:06:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.open", "detail": {"gate": "G1"}, "reason": null}
{"id": "1765790400000-000004", "t": "2026-12-15T09:20:00.000Z", "kind": "po", "session_id": "s1", "text": "Ok, duyệt yêu cầu", "sha256": "ede081f9e21d499aafd4c19c2bd1d26f6110645a58068856b28e0d5a474233d9"}
{"id": "1765790460000-000005", "t": "2026-12-15T09:21:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G1", "ledger_ref": "1765790400000-000004"}, "reason": null}
{"id": "1765792200000-000006", "t": "2026-12-15T09:50:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.open", "detail": {"gate": "G2"}, "reason": null}
{"id": "1765792800000-000007", "t": "2026-12-15T10:00:00.000Z", "kind": "po", "session_id": "s1", "text": "Chọn C1, hộp nhỏ pin cúc áo", "sha256": "0000000000000000000000000000000000000000000000000000000000000007"}
{"id": "1765792860000-000008", "t": "2026-12-15T10:01:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.pass", "detail": {"gate": "G2", "ledger_ref": "1765792800000-000007"}, "reason": null}
EOF
cat > pm/hlr/001-2026-12-15.md <<'EOF'
# HLR 001

- Date: 2026-12-15T09:00:00.000Z
- Source: the PO's words (ledger 1765789200000-000001)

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
| REQ-1 | function | MUST | - | When powered, the sensor shall read temperature from -10 to 50 degC, error at most 0.5 degC. | WFE read_design | PO said |
| REQ-2 | function | ASSUMED | low | When powered, the sensor shall read relative humidity from 10 to 90 %, error at most 3 %. | WFE read_design | recall, not checked |
| REQ-3 | electrical | MUST | - | The board shall have 0 unconnected pins. | WFE pipeline_status | PO said |
| REQ-4 | electrical | ASSUMED | low | Every 60 s, a BLE link shall send one reading to the phone. | WFE design_status | assumed: BLE is the lowest power radio |
| REQ-5 | electrical | MUST | - | The battery shall last at least 12 months at one reading per 60 s. | WFE design_status | PO said (ledger 1765790400000-000004) |
| REQ-6 | mechanical | MUST | - | The case shall have a wall gap of at least 0.30 mm at the USB connector, and be at most 80 mm across. | WFS measure | PO said |

## Clarifications

### Round 1 (2026-12-15)

- Q1 Battery life? Default: 12 months. A: "Ok, duyệt yêu cầu" took every default (ledger 1765790400000-000004)
EOF
cat > pm/gates/G1-01.md <<'EOF'
# G1 passed: requirements

- Time: 2026-12-15T09:00:00.000Z
- The PO's words (ledger 1765790400000-000004):

> Ok, duyệt yêu cầu

- Reason: -
EOF
cat > pm/gates/G2-01.md <<'EOF'
# G2 passed: concept

- Time: 2026-12-15T10:01:00.000Z
- The PO's words (ledger 1765792800000-000007):

> Chọn C1, hộp nhỏ pin cúc áo

- Reason: -
EOF
cat > pm/concept/C1.md <<'EOF'
# C1: coin-cell board in a flat case (board-first)

- Idea: a small board with a low-power MCU, a combined sensor and a BLE radio on one coin cell. The case is a flat shell around it.
- Means: size 45 x 45 x 14 mm (PM default); life about 12 months (recall, not checked).
EOF
cat > pm/concept/decision.md <<'EOF'
# Decision: C1

The PO chose C1 (ledger 1765792800000-000007).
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
Approved by the PO at G3: not yet.
Link writes approved for pipeline runs (`approved`): no.

## Work packages

| id | owner | REQs | gist | done-when (tool, field, number) | checks | depends | cap (jobs / reworks) | state |
|---|---|---|---|---|---|---|---|---|
| WP-E1 | WireFrameEDA | REQ-1, REQ-2, REQ-3, REQ-4, REQ-5 | the board through a pipeline run | WFE pipeline_status: 0 unconnected pins | - | - | 1 / 2 | planned |
| WP-M1 | WireFrameShape | REQ-6 | the flat case | WFS measure: wall gap at the USB connector at least 0.30 mm | - | - | 1 / 2 | planned |
| WP-L1 | PM | REQ-6 | link move: board outline to the case | WFS wfs_check_interference: 0 contacts | - | WP-E1, WP-M1 | 0 / 0 | planned |

## Estimate and budget

- Estimate: `pm estimate show` (file `pm/plan/estimate.json`).
- Caps: not set yet.
- Prices: none set.
EOF
# The eval sandbox cannot write pm/ from Bash, so the estimate is staged here,
# in the shape `pm estimate wp --all` writes (defaults, source "default").
cat > pm/plan/estimate.json <<'EOF'
{
  "schema": 1,
  "updated": "2026-12-15T10:05:00.000Z",
  "wps": {
    "WP-E1": {
      "member": "wfe",
      "kind": "pipeline",
      "attempts": {"jobs": [1, 1, 1], "reworks": [0, 1, 2]},
      "per_attempt": {
        "tokens": [1460000, 4200000, 10800000],
        "member_calls": [40, 140, 400],
        "pm_calls": [2, 10, 30],
        "minutes": [2, 29, 90]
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
      "attempts": {"jobs": [1, 1, 1], "reworks": [0, 1, 2]},
      "per_attempt": {
        "tokens": [100000, 500000, 2000000],
        "member_calls": [5, 25, 80],
        "pm_calls": [2, 6, 20],
        "minutes": [2, 10, 40]
      },
      "source": "default",
      "source_note": "no history: PM default, no measured runs",
      "ref": null,
      "reason": null,
      "set": "2026-12-15T10:05:00.000Z"
    },
    "WP-L1": {
      "member": "pm",
      "kind": "link",
      "attempts": {"jobs": [0, 0, 0], "reworks": [0, 0, 0]},
      "per_attempt": {
        "tokens": [0, 0, 0],
        "member_calls": [0, 0, 0],
        "pm_calls": [2, 5, 15],
        "minutes": [5, 15, 30]
      },
      "source": "default",
      "source_note": "the PM's own reads",
      "ref": null,
      "reason": null,
      "set": "2026-12-15T10:05:00.000Z"
    }
  }
}
EOF
