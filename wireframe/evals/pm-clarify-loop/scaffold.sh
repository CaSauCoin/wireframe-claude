#!/usr/bin/env bash
# Stages the SK-1 project's pm/ records (an invented product) in the case's workspace.
set -eu
mkdir -p pm pm/hlr pm/research pm/spec
cat > pm/state.json <<'EOF'
{
  "schema": "pm-state/1",
  "project_id": "a51c0ffee0a51c0ffee0a51c0ffee001",
  "product": "SK-1 sensor box",
  "lane": "full",
  "po_language": "vi",
  "phase": "P2",
  "guard": "on",
  "gates": {
    "G1": {
      "state": "open",
      "at": "2026-12-15T09:06:00.000Z",
      "ledger_ref": null,
      "reason": null
    },
    "G2": {
      "state": "pending",
      "at": null,
      "ledger_ref": null,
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
      "check": null,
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
      "state": "assumed",
      "check": null,
      "impact": "low"
    },
    {
      "id": "REQ-4",
      "state": "must",
      "check": null,
      "impact": "high"
    },
    {
      "id": "REQ-5",
      "state": "open",
      "check": null,
      "impact": "low"
    },
    {
      "id": "REQ-6",
      "state": "open",
      "check": null,
      "impact": "high"
    }
  ],
  "wps": [],
  "jobs": [],
  "hlr": [
    "001"
  ],
  "web_research": "no",
  "concept_choice": null,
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
  "open_questions": 2,
  "created": "2026-12-15T09:00:00.000Z",
  "updated": "2026-12-15T09:00:00.000Z"
}
EOF
cat > pm/ledger.jsonl <<'EOF'
{"id": "1765789200000-000001", "t": "2026-12-15T09:00:00.000Z", "kind": "po", "session_id": "s1", "text": "/pm Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.", "sha256": "d5618ab867aa9f7f68a07fe513ecf200b155ad9f84d85fd70f29f344849d2f31", "from_inbox": true}
{"id": "1765789260000-000002", "t": "2026-12-15T09:01:00.000Z", "kind": "pm", "session_id": "s1", "action": "hlr.add", "detail": {"hlr": "001"}, "reason": null}
{"id": "1765789500000-000003", "t": "2026-12-15T09:05:00.000Z", "kind": "pm", "session_id": "s1", "action": "state.set", "detail": {"path": "reqs"}, "reason": "round 1 table"}
{"id": "1765789560000-000004", "t": "2026-12-15T09:06:00.000Z", "kind": "pm", "session_id": "s1", "action": "gate.open", "detail": {"gate": "G1"}, "reason": null}
{"id": "1765790100000-000005", "t": "2026-12-15T09:15:00.000Z", "kind": "po", "session_id": "s1", "text": "1) 5 cái thôi, chưa có giá mục tiêu. 2) Dùng trong nhà để xe, có lúc xuống -10 độ.", "sha256": "7380df5549e46b055435212e3c0223bbcd8c460e21e879501afede0b034c7fe6"}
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
| REQ-1 | function | MUST | - | When powered, the sensor shall read temperature from -10 to 50 degC, error at most 0.5 degC. | WFE read_design | PO said (ledger 1765790100000-000005) |
| REQ-2 | function | ASSUMED | low | When powered, the sensor shall read relative humidity from 10 to 90 %, error at most 3 %. | WFE read_design | recall, not checked |
| REQ-3 | electrical | ASSUMED | low | Every 60 s, a BLE link shall send one reading to the phone. | WFE design_status | assumed: BLE is the lowest power radio |
| REQ-4 | quantity | MUST | - | The project shall deliver 5 prototypes, with no unit price target. | PO | PO said (ledger 1765790100000-000005) |
| REQ-5 | mechanical | OPEN | low | The case shall be at most N mm across, wall-mounted with one screw. Default: 80 mm, white. | WFS measure | PO to answer |
| REQ-6 | electrical | OPEN | high | The battery shall last at least N months at one reading per 60 s. Default: 12 months. | WFE design_status | PO to answer |

## Clarifications

### Round 1 (2026-12-15)

- Q1 How many, and the price per unit? Default: 5 prototypes, no unit target. A: "5 cái thôi, chưa có giá mục tiêu." (ledger 1765790100000-000005)
- Q2 Where is it used? Default: indoors, 0 to 40 degC. A: "trong nhà để xe, có lúc xuống -10 độ" (ledger 1765790100000-000005)
- Q3 Size and look? Default: at most 80 mm across, white. A: not answered yet.
- Q4 Battery life? Default: 12 months. A: not answered yet.
EOF
