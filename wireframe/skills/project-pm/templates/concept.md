# Concept <<Cn>>: <<short name>>

## Idea

<<the idea in a few lines>>

## Lead

<<case-first or board-first>>, because <<reason>>.

## Main part classes

Classes only, never MPNs: Penalty picks the parts.

- <<class and its role>>

## What it means

- Size: <<number, source>>
- Power: <<number, source>>
- Cost: <<number, source>>
- Risk: <<line>>

## Open risks

- <<risk>>

## Effort band

Source: PM default until history exists.

| unit | optimistic | most likely | pessimistic |
|---|---|---|---|
| jobs | <<n>> | <<n>> | <<n>> |
| reworks | <<n>> | <<n>> | <<n>> |
| minutes | <<n>> | <<n>> | <<n>> |

## System map

Source: `pm/concept/<<Cn>>.system.json`. Check it with `pm system check <<Cn>>`; `pm system render <<Cn>>` fills the diagram.
Shape: `{"concept": "C1", "blocks": [{"id", "label", "domain": "electronics|mechanics|firmware|outside", "notes"?}], "links": [{"from", "to", "kind": "power|signal|data|mechanical|thermal|rf", "label"?}]}`.

<!-- system:begin -->
<!-- system:end -->
