"""The project PM's helpers (standard library only): pm/ state, ledger, jobs, the project guard and its hooks.
See docs/design/project-pm-0.5.md. A folder with room.json is a room and never a project."""

STATE_SCHEMA = "pm-state/1"
GATES = ("G1", "G2", "G3", "G4", "G5")
MEMBERS = ("wfe", "wfs", "wfc")
