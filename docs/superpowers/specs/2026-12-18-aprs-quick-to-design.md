# APRS Messages: quick "To" switching — design

Date: 2026-12-18
Status: approved approach, awaiting doc approval

## Intent

Switching the APRS Messages "To" address today means opening the Dest/Src
dialog (Alt-D). With CQ/QST/bulletin traffic now shown in the window, and
several conversations running at once, the user wants to:

- reply to a message quickly by double-clicking its line, and
- jump back to an earlier conversation from a list of recent stations.

## Goals

1. **Double-click to reply.** Double-clicking a line in the APRS Messages
   window sets "To":
   - received direct message → its sender
   - received group message (CQ, QST, BLN*, NWS*, etc.) → its sender
     (never the group address)
   - our own sent message → the station it was sent to
   - ACK, error and other lines → nothing happens
   After switching, the status line updates and focus moves to the entry
   line.
2. **Alt-R reply.** Sets "To" to the sender of the most recently received
   message (direct or group). Keyboard equivalent of double-click, for
   terminals without mouse support.
3. **Recent stations list.** A new **To** menu item (Alt-T or click) opens a
   small centered dialog listing recent stations, most recent first.
   Arrow keys / Enter / mouse click choose; Esc cancels. Choosing sets "To".
   - A station is added (or moved to the top) when it sends us a message
     (direct or group) or when we send to it.
   - Group addresses are never added.
   - No duplicates (case-insensitive); capped at 15 entries.
   - Saved between sessions in the config file:
     `[AprsMessages] recent = CALL1 CALL2 ...` (space separated, like `via`).
4. **Wider group-address recognition.** `_is_group_call` additionally
   treats these as group addresses: `ALL`, `NWS-*`, `NWS_*`, `SKY*`,
   `CWA*`, `BOM*` (existing: `CQ`, `QST`, `BLN*`). Such messages show in the
   window, are not ACKed, and are deduplicated by content, exactly as
   CQ/QST/BLN are today.

Every way of changing "To" (dialog, double-click, Alt-R, list) writes the
same `[AprsMessages] to` setting and saves the config, so Alt-D always shows
the current value and the choice survives a restart.

## Non-goals

- No change to Alt-D / the Dest/Src dialog (it keeps its To field).
- No "reply to the group" action; group replies still go through Alt-D.
- No multi-conversation tabs or per-station message filtering.
- Telemetry setup messages (PARM./UNIT./EQNS./BITS.) stay hidden.

## Approaches

**Finding the station for a double-clicked line**
- A. *Store the reply station on each line widget when it is added* —
  chosen. Robust to future wording changes of the line text.
- B. Parse the callsign back out of the displayed text — rejected; fragile,
  and message bodies containing "From"/"To" could confuse it.

**Where the recent list appears**
- A. *Small centered dialog built on the existing `urwidx.Dialog`* —
  chosen. Consistent with the app's other dialogs and reuses their focus
  and close handling.
- B. Drop-down anchored under the "To" menu item — rejected; the menu bar
  has no pop-up anchor today and its fixed layout makes one fiddly.

## Constraints

- Python 3.9+ (no walrus / match), flake8 + pep8-naming clean (`tox`).
- Double-click events already come from `urwidx.mouse_double_press_filter`
  (`'mouse double press'` events); nothing consumes them yet.
- Alt-T and Alt-R don't clash with the top-level app menu keys
  (C, U, M, S, H, A, Q) or the window's Alt-D.

## Left to the builder

- Exact widget class for the per-line reply station (e.g. an `AttrMap`
  subclass carrying a `reply_to` attribute).
- Dialog title and sizing; how an empty list is shown (e.g. "No recent
  stations").
- Unit tests for: group-call recognition (new prefixes), recent-list
  ordering/dedupe/cap, and config round-trip of the recent list.
