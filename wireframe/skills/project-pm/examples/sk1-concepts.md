# Concepts for SK-1 (the quality bar)

## C1: coin-cell board in a flat case (board-first)

- Idea: a small board with a low-power MCU, a combined sensor and a BLE radio on one coin cell. The case is a flat shell around it.
- Part classes: low-power BLE MCU, digital temperature and humidity sensor, coin cell holder, USB-C for setup.
- Means: size 45 x 45 x 14 mm (PM default); life about 12 months (recall, not checked); risk: the cell is at its limit.
- Effort band, source PM default: 4 jobs, 3 reworks, 150 minutes.

## C2: two-cell box (case-first)

- Idea: a wall plate that fixes the outside first. The board fits two AA cells.
- Part classes: BLE MCU, sensor, two AA holders, USB-C, a boost regulator.
- Means: size 70 x 45 x 22 mm (PM default); life about 3 years (recall, not checked); risk: a bulkier look.
- Effort band, source PM default: 5 jobs, 4 reworks, 200 minutes.

## System map of C1 (`concept/C1.system.json`)

```json
{"concept": "C1",
 "blocks": [
  {"id": "mcu", "label": "BLE MCU", "domain": "electronics"},
  {"id": "sensor", "label": "Temp and humidity sensor", "domain": "electronics"},
  {"id": "cell", "label": "Coin cell", "domain": "electronics"},
  {"id": "case", "label": "Flat case", "domain": "mechanics"},
  {"id": "phone", "label": "Phone", "domain": "outside"}],
 "links": [
  {"from": "cell", "to": "mcu", "kind": "power"},
  {"from": "sensor", "to": "mcu", "kind": "data", "label": "I2C"},
  {"from": "mcu", "to": "phone", "kind": "rf", "label": "BLE"},
  {"from": "mcu", "to": "case", "kind": "mechanical", "label": "mounting holes"}]}
```

## Trade study (as `pm trade` renders it)

Weights are the PM's proposal.

| criterion | weight % | REQ | C1 | C2 |
|---|---|---|---|---|
| K1 battery life | 40 | REQ-5 | 3: about 12 months (recall, not checked) | 5: about 3 years (recall, not checked) |
| K2 size | 30 | REQ-6 | 5: 45 x 45 mm (PM default) | 3: 70 x 45 mm (PM default) |
| K3 effort | 30 | - | 4: 4 jobs (PM default) | 3: 5 jobs (PM default) |
| Total | 100 | | 3.90 | 3.80 |

Leader: C1 (3.90). Sensitivity: K1 x1.15 → C2 leads.

## The PM's recommendation (marked as the PM's, not the PO's choice)

I recommend C1: it is smaller and cheaper to build. The lead is narrow, so C2 is right if battery life matters most.
Which concept do you choose, or a variant?
