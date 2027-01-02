# APRS Messages: send a position beacon on demand (design)

**Intent:** let the operator transmit their position once, when they choose,
from the APRS Messages window, without interrupting messaging.

**Agreed:** position from GPS, falling back to a typed position, followed by a
configured message.

## Approaches

- Typed position only: simple, but goes stale when moving.
- GPS (`gpsd`) only: current, but useless without a fix.
- **GPS, then typed position (chosen):** suits portable and home use. Each
  beacon line says which one was used, since a typed position may be old.

## Design

- **Beacon (Alt-B)** sends one beacon at once. Text being typed is untouched.
- **Pos (Alt-P)** opens a form: position source, latitude and longitude
  (decimal degrees), map symbol (default house) and message (max 43
  characters, the APRS limit). Saved under `[AprsMessages]` as `beacon_*`.
  The label is short so that `To` still fits the status bar at 80 columns.
- GPS comes from `gpsd` at localhost:2947, on a background thread, with a
  3 second limit. The screen never blocks. One lookup runs at a time.
- No fix: use the typed position, shown as `(fixed)`. Neither: send nothing
  and show an error.
- Payload: `=DDMM.mmN/DDDMM.mmW-message` (no timestamp, messaging capable).
  Source, destination, via and port are those of the Messages window; `To` is
  not needed.

**Not included:** timed beacons, altitude, course and speed.
