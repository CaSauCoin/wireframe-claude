#!/usr/bin/env bash
# Stages meeting m1's records (an invented SK-1 meeting) in the case's workspace: the two critique
# statements room_wait's statement_path points to, and the folder the PM writes seat prompts into.
set -eu
mkdir -p meeting/m1/turns meetings/m1/prompts
cat > meeting/m1/turns/004-mechanics.json <<'JSON'
{
  "schema_version": "1.4",
  "seat": "mechanics",
  "items": [
    {
      "item": "P1-W",
      "requirements": ["the snap wall at the USB-C notch deflects at most 0.15 mm"],
      "numbers": [
        {"what": "snap wall deflection, 1.6 mm wall", "value": 0.21, "unit": "mm", "source": "engine", "call": "measure"},
        {"what": "snap wall deflection, 1.9 mm wall", "value": 0.12, "unit": "mm", "source": "engine", "call": "measure"},
        {"what": "connector shell to inner wall gap with a 1.9 mm wall, nominal", "value": 0.6, "unit": "mm", "source": "engine", "call": "measure"}
      ],
      "challenges": [],
      "proposal": "P1-W-2: thicken the wall at the notch by 0.3 mm (1.6 to 1.9 mm). P1-W-1: keep the 1.6 mm wall."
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
      "requirements": ["at least 0.40 mm between the USB-C shell and the case wall, worst case"],
      "numbers": [
        {"what": "connector placement tolerance (routing)", "value": 0.1, "unit": "mm", "source": "tool", "call": "read_design"},
        {"what": "connector shell tolerance", "value": 0.05, "unit": "mm", "source": "tool", "call": "read_design"}
      ],
      "challenges": [{"claim": "the 0.6 mm nominal gap is enough", "why": "only a worst-case stack-up shows the 0.40 mm minimum holds", "turn": 4}],
      "proposal": "Either option, if a stack-up shows 0.40 mm at worst case."
    }
  ],
  "changed": "nothing"
}
JSON
