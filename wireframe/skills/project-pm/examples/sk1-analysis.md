# Analysis of the HLR: SK-1 sensor box (the quality bar)

HLR: "I need a battery-powered temperature and humidity box, wall-mounted, that sends the numbers to my phone."
Source of everything: the research subagent. No web: every item is "recall, not checked".

## Taxonomy scan

| area | state | note |
|---|---|---|
| function | Partial | Reads temperature and humidity. Range, accuracy and interval are Missing |
| interfaces | Partial | "To my phone": radio type (BLE, Wi-Fi) and whether an app exists are Missing |
| power and environment | Missing | "Battery": cell type, life and indoor or outdoor are Missing |
| mechanical envelope | Missing | Wall mount is clear. Size, look and fixing are Missing |
| cost and quantity | Missing | No quantity, no unit price |
| compliance | Missing | Markets are not named |
| test and acceptance | Missing | Nothing says how the PO will accept it |
| vague words | Partial | "Box" (size?), "numbers" (units, history?), "phone" (which, how near?) |

## EARS drafts

- When powered, the sensor shall read temperature from -10 to 50 degC with an error of at most 0.5 degC. Read by: WireFrameEDA `pipeline_status`. Recall, not checked.
- When powered, the sensor shall read relative humidity from 10 to 90 % with an error of at most 3 %. Recall, not checked.
- Every 60 s, the radio shall send one reading to the phone. Recall, not checked.
- The case shall mount on a wall with one screw and hold the board with 0 contacts. Read by: WFS `wfs_check_interference`.
- The battery shall last at least 12 months at one reading per 60 s. Recall, not checked.

## Standards and markets (to confirm)

- Radio certificate for the target market (for example CE or FCC): to confirm.
- Battery transport and cell safety rules: to confirm.
- RoHS: to confirm.

## Prior art

- None: no web.

## Feasibility flags

- Firmware is not available: the reading loop and the radio stack are firmware. They become FW-1 and FW-2 in the requirements, never promised.
- Humidity sensors drift near condensation: a risk for a wall box in a bathroom.
- A 12-month life on a coin cell needs a low-power radio: risky with Wi-Fi.
