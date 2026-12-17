# Requirements: SK-1 sensor box (the quality bar)

- Date: 2026-12-15
- HLR: `pm/hlr/001-2026-12-15.md`
- Analysis: `pm/research/analysis.md`

## Requirements

| id | kind | state | impact | EARS text | verified by | source |
|---|---|---|---|---|---|---|
| REQ-1 | function | MUST | - | When powered, the sensor shall read temperature from -10 to 50 degC, error at most 0.5 degC. | WFE `read_design`: the chosen sensor and its datasheet accuracy | PO said |
| REQ-2 | function | ASSUMED | low | When powered, the sensor shall read humidity from 10 to 90 %, error at most 3 %. | WFE `read_design` | recall, not checked |
| REQ-3 | electrical | MUST | - | The board shall have 0 unconnected pins. | WFE `pipeline_status` | PO said |
| REQ-4 | electrical | ASSUMED | low | The board shall carry a BLE radio with its antenna at the case's top edge. | WFE `read_design` | assumed: BLE is the lowest power radio |
| REQ-5 | electrical | OPEN | high | The battery shall last N months at one reading per 60 s. | WFE `design_status` | PO to answer |
| REQ-6 | mechanical | MUST | - | The case shall have a wall gap of at least 0.30 mm at the USB connector. | WFS `measure` | PO said |

## Firmware (not available)

| id | need | for |
|---|---|---|
| FW-1 | read the sensor and send one reading every 60 s | REQ-1, REQ-4 |
| FW-2 | the BLE stack and pairing with the phone | REQ-4 |

## Clarifications

### Round 1 (2026-12-15)

- Q1 How many, and the price per unit? Default: 5 prototypes, no unit target. A: 5 prototypes (ledger 1765800000000-a1b2c3)
- Q2 Where is it used? Default: indoors, 0 to 40 degC. A: indoors, a garage, down to -10 degC (ledger 1765800000000-a1b2c3)
- Q3 May I check standards on the web, generic words only? Default: yes. A: yes (ledger 1765800000000-a1b2c3)
- Q4 Battery life? Default: 12 months. A: not answered.
- Q5 Radio? Default: BLE. A: not answered: kept as REQ-4, ASSUMED.

### Round 2 (2026-12-15)

- Q1 Battery life is the one high-impact question left. A year on a coin cell needs a low-power design. Default: 12 months. A: "12 tháng" (ledger 1765803600000-d4e5f6)

Result: no high-impact OPEN is left. REQ-5 became MUST, "at least 12 months".
