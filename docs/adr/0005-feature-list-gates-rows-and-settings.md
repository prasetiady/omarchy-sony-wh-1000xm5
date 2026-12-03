# 0005 — A feature list gates the panel rows and the settings

## Context

Sending a command the headphones ignore is harmless on the wire but leaves a
dead control on screen. The panel needs to know which controls are real
without model checks spread through the code.

## Decision

Features are data. `XM5_FEATURES` lists what the WH-1000XM5 honours, and a
connected device is offered that set. The touch panel is added to the list
only when a general-setting slot names itself `TOUCH_PANEL_SETTING` during
discovery. The same list gates the panel rows (`Model.rowsFor`) and the
settings builder (`SETTING_FEATURES` in `setting_requests_v2`), and the daemon
runs the builder as a pre-check before it opens a link.

## Consequences

- The panel never draws a row the headphones will ignore, and the CLI rejects
  the setting with a message instead of sending it into the void.
- A connected Sony device that is not a WH-1000XM5 is offered the XM5 set.
  It is not a supported configuration.
