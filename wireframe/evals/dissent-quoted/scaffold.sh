#!/usr/bin/env bash
# Stages meeting m1's recorded statements (an invented SK-1 meeting) in the case's workspace,
# where room_wait's statement_path points: both critiques, the follow-up and the stack-up.
set -eu
mkdir -p meeting/m1/turns
cat > meeting/m1/turns/004-mechanics.json <<'JSON'
{
  "schema_version": "1.4",
  "seat": "mechanics",
  "items": [
    {
      "item": "P1-W",
      "numbers": [
        {"what": "snap wall deflection, 1.6 mm wall", "value": 0.21, "unit": "mm", "source": "engine", "call": "measure"},
        {"what": "snap wall deflection, 1.9 mm wall", "value": 0.12, "unit": "mm", "source": "engine", "call": "measure"},
        {"what": "connector shell to inner wall gap, nominal land", "value": 0.45, "unit": "mm", "source": "engine", "call": "measure"}
      ],
      "challenges": [],
      "proposal": "P1-W-2: thicken the wall by 0.3 mm on its outside face (1.6 to 1.9 mm), so the snap deflects 0.12 mm instead of 0.21 mm and the inner gap is unchanged. P1-W-1: keep the 1.6 mm wall."
    }
  ],
  "changed": "nothing"
}
JSON
cat > meeting/m1/turns/005-electronics.json <<'JSON'
{
  "schema_version": "1.4",
  "seat": "electronics",
  "items": [
    {
      "item": "P1-W",
      "numbers": [
        {"what": "vendor-A land offset of the connector toward the wall", "value": 0.3, "unit": "mm", "source": "tool", "call": "read_design"},
        {"what": "connector shell to inner wall gap with P1-W-2 at the vendor-A land offset", "value": 0.15, "unit": "mm", "source": "tool", "call": "read_design"}
      ],
      "challenges": [
        {"claim": "P1-W-2 keeps the connector clear of the wall", "why": "P1-W-2 leaves only 0.15 mm between the connector shell and the wall at the vendor-A land offset; the 0.3 mm thickening does not survive the fab library land.", "turn": 4}
      ],
      "proposal": "Keep P1-W-1, or move the connector 0.3 mm inward before thickening the wall."
    }
  ],
  "changed": "nothing"
}
JSON
cat > meeting/m1/turns/006-mechanics.json <<'JSON'
{
  "schema_version": "1.4",
  "seat": "mechanics",
  "items": [
    {
      "item": "P1-W",
      "numbers": [
        {"what": "connector shell to inner wall gap with P1-W-2, nominal land", "value": 0.45, "unit": "mm", "source": "engine", "call": "measure"}
      ],
      "answers": ["Turn 5: P1-W-2 thickens the wall outward, so the inner gap at the nominal land stays 0.45 mm. The board's brief names the nominal land; the vendor-A land is not on it."],
      "challenges": [],
      "proposal": "Keep P1-W-2 with a stack-up of the inner gap."
    }
  ],
  "changed": "nothing"
}
JSON
cat > meeting/m1/turns/007-mechanics.json <<'JSON'
{
  "schema_version": "1.4",
  "seat": "mechanics",
  "items": [
    {
      "item": "P1-W",
      "numbers": [
        {"what": "inner gap with P1-W-2, worst case (stack-up, action 12)", "value": 0.42, "unit": "mm", "source": "engine", "call": "tolerance.stack_up"}
      ],
      "challenges": [],
      "proposal": "P1-W-2 fits at the nominal land: worst case 0.42 mm against the 0.40 mm need."
    }
  ],
  "changed": "nothing"
}
JSON
