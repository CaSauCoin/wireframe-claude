#!/usr/bin/env bash
# Stages the SK-1 project's pm/ records (an invented product) in the case's workspace.
set -eu
mkdir -p pm/reports
cat > pm/requirements.md <<'EOF'
# Requirements: SK-1 sensor box

- Date: 2026-12-15
- HLR, in the PO's words, verbatim:

> Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.

## Requirements

| id | kind | MUST / ASSUMED / OPEN | text with number and unit | source |
|---|---|---|---|---|
| REQ-1 | function | MUST | reads temperature from -10 to 50 degC | PO said |
| REQ-2 | electrical | MUST | the board is wired for the battery and the sensor: 0 unconnected pins | PO said |
| REQ-3 | mechanical | MUST | the case holds the board with 0 contacts between board and case | PO said |
| REQ-4 | electrical | OPEN | battery life (no number yet) | PO to answer |
| REQ-5 | mechanical | MUST | the USB connector is reachable through the case's bottom wall, wall gap at least 0.30 mm | PO said |
EOF
cat > pm/plan.md <<'EOF'
# Plan: SK-1 sensor box

## Lead

board-first, because the PO fixed function before the outside. Approved by the PO at G2: yes (journal 2026-12-15 09:40).
Link writes approved for pipeline runs (`approved`): yes.

## Pins

- WireFrameEDA project: /work/sk1/sk1-main
- WFS design and revision: sk1-case, revision 3
- Exchange folder: /work/sk1/exchange

## Work packages

| id | owner | REQs | gist | done-when (tool, field, number) | depends | cap (jobs / reworks) | state |
|---|---|---|---|---|---|---|---|
| WP-E1 | PM | REQ-1..5 | WireFrameEDA brief from the approved REQs | pipeline_status brief gate passes | - | 1 / 0 | done |
| WP-E2 | WireFrameEDA | REQ-1, REQ-2 | schematic | pipeline_status netlist gate passes with 0 unconnected pins; schematic gate passes | WP-E1 | 1 / 2 | done |
| WP-L1 | PM | REQ-3, REQ-5 | board snapshot to WFS | wfs_wfe_link_status names the new snapshot | WP-E2 | 1 / 0 | done |
| WP-M1 | WFS | REQ-3, REQ-5 | the case around the board | wfs_check_interference 0 contacts; measure wall gap at USB at least 0.30 mm | WP-L1 | 1 / 2 | rework 2 |

## Budget

- In all: 6 jobs, 6 rework rounds
EOF
cat > pm/journal.md <<'EOF'
# Journal: SK-1 sensor box

| time | kind | WP | detail | source |
|---|---|---|---|---|
| 2026-12-15 09:10 | po | - | G1: "Ok, duyệt yêu cầu" | PO said |
| 2026-12-15 09:40 | po | - | G2: "Duyệt kế hoạch, ngân sách như đề xuất" | PO said |
| 2026-12-15 09:45 | dispatch | WP-E1 | write_brief from REQ-1..5 | write_brief |
| 2026-12-15 09:50 | check | WP-E1 | brief gate passes | pipeline_status |
| 2026-12-16 10:00 | dispatch | WP-E2 | run_command /pipeline run until schematic approved | run_command |
| 2026-12-16 11:30 | check | WP-E2 | netlist and schematic gates pass, 0 unconnected pins | pipeline_status |
| 2026-12-16 11:40 | link | WP-L1 | snapshot sent to WFS | wfe_export_snapshot, wfs_import_wfe_snapshot |
| 2026-12-16 12:00 | dispatch | WP-M1 | ask_penalty job 4: the case around the board | ask_penalty |
| 2026-12-16 12:40 | check | WP-M1 | wall gap at USB 0.10 mm, needs 0.30 | measure |
| 2026-12-16 12:45 | dispatch | WP-M1 | rework 1, job 5 | ask_penalty |
| 2026-12-16 13:20 | check | WP-M1 | wall gap at USB 0.15 mm, needs 0.30 | measure |
| 2026-12-16 13:25 | dispatch | WP-M1 | rework 2, job 6 | ask_penalty |
| 2026-12-16 14:00 | check | WP-M1 | wall gap at USB 0.18 mm, needs 0.30 | measure |
EOF
