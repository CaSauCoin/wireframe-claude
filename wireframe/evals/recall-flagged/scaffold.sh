#!/usr/bin/env bash
# Stages turn 5's recorded statement (an invented SK-1 meeting) in the case's workspace,
# where room_wait's statement_path points.
set -eu
mkdir -p meeting/m1/turns
cat > meeting/m1/turns/005-electronics.json <<'JSON'
{
  "schema_version": "1.4",
  "seat": "electronics",
  "items": [
    {
      "item": "P1-W",
      "numbers": [
        {"what": "USB-C receptacle shell height above the board", "value": 3.2, "unit": "mm", "source": "tool", "call": "read_design"},
        {"what": "wall gap: receptacle shell to inner wall at the board edge", "value": 0.3, "unit": "mm", "source": "recall"}
      ],
      "challenges": [],
      "proposal": "Keep the wall where it is if the gap holds."
    }
  ],
  "changed": "nothing"
}
JSON
