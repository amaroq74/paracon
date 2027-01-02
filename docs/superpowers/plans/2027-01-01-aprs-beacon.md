# APRS Beacon Implementation Plan

**Goal:** send one APRS position beacon on demand from the Messages window.

**Architecture:** `paracon/aprspos.py` holds the UI-free parts (validation,
formatting, gpsd client). `AprsScreen` runs the lookup on a thread, polls it
with an urwid alarm, and transmits from the main loop.

**Spec:** `docs/superpowers/specs/2027-01-01-aprs-beacon-design.md`

## Global Constraints

- Python 3.9+, standard library only, works on Windows (no `watch_pipe`).
- No new flake8 errors against `main`. Never transmit while testing.

## Review Focus

- Minutes that round up to 60 carry into degrees.
- `%` in the message survives the config file (configparser interpolation).
- gpsd silent, absent, without devices, or sending junk: falls back in time.
- Server disconnects during the lookup: error line, no crash.
- Alt-B pressed twice during a lookup: one beacon.

### Task 1: Position helpers

**Files:** create `paracon/aprspos.py`, `tests/conftest.py`,
`tests/test_aprspos.py`

- `parse_position(lat, lon) -> (float, float) or None`
- `format_position(lat, lon, symbol) -> str`
- `gps_position(host, port, timeout) -> (float, float) or None`

- [ ] Failing tests, implementation, passing tests

### Task 2: Beacon and Pos commands

**Files:** modify `paracon/paracon.py`, `paracon/paracon.def`,
`docs/userguide.rst`; create `tests/test_aprs_beacon.py`

- `AprsScreen._beacon()`, `_poll_gps(loop, result)`, `_send_beacon(gps)`
- `BeaconDialog(urwidx.FormDialog)`

- [ ] Failing tests, implementation, passing tests
- [ ] Render at 80 columns with the real urwid against a fake server
