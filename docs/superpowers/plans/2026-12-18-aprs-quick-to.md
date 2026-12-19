# APRS Quick "To" Switching Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the user change the APRS Messages "To" address by double-clicking a message line, pressing Alt-R, or picking from a persisted list of recent stations (Alt-T), and recognize more group addressees.

**Architecture:** All changes live in `AprsScreen` in `paracon/paracon.py`, plus one small line widget (`AprsLine`) and one dialog (`RecentStationsDialog`) in the same file. Every route to a new "To" goes through a single `AprsScreen._set_to()` that writes the existing `[AprsMessages] to` setting. The recent list is a space-separated `[AprsMessages] recent` setting maintained by a pure helper `recent_add()`.

**Tech Stack:** Python 3.9+, urwid 4.x, pytest (stubbed urwid, see `tests/test_aprs_messages.py`), flake8 + pep8-naming via `tox`.

**Spec:** `docs/superpowers/specs/2026-12-18-aprs-quick-to-design.md`

**Branch:** `aprs-quick-to` (already created; holds the spec commit).

## Global Constraints

- Python 3.9+: no walrus operator, no `match`.
- `tox` (flake8, ignore E221/W503, pep8-naming) must pass.
- `python3 -m pytest -q` must pass (48 tests pass before this work).
- Recent list cap: **15** entries, most recent first, no duplicates (case-insensitive), stored upper-case.
- Config key: `[AprsMessages] recent = CALL1 CALL2 ...` (space separated).
- Group addressees: `CQ`, `QST`, `ALL` (exact), and prefixes `BLN`, `NWS-`, `NWS_`, `SKY`, `CWA`, `BOM`. Group addresses are never added to the recent list.
- Keys: **Alt-T** opens the recent list (menu item `To`), **Alt-R** replies to the last received message. Alt-D (Dest/Src) is unchanged.
- Double-click events arrive as event string `'double mouse press'`, button `1` (from `urwidx.mouse_double_press_filter`, which inserts `double` before `mouse press`).
- Tests import `paracon.py` with `urwid`/`urwidx`/`config` stubbed: `urwid.WidgetWrap` and `urwid.ListBox` are `object`, everything else is a `MagicMock`. New module-level classes must subclass only `urwid.WidgetWrap`, `urwid.ListBox`, or `urwidx.*` so the import keeps working.

## Review Focus

1. **Config file without `recent`** (every existing user's file): `config.get` returns `None` or `''` → empty list, no crash. Test in Task 2.
2. **Same station in different case / with SSID** (`w6abc-9` then `W6ABC-9`): one entry, `W6ABC-9`; `W6ABC` and `W6ABC-9` stay separate. Test in Task 2.
3. **Alt-R before anything has been received**: nothing changes, key is consumed, no crash. Test in Task 3.
4. **Third-party message** (`}EMAIL>...::K6XYZ    :hi`): reply goes to the originator from the header, not the relaying station. Test in Task 3.
5. **Callsign merely containing a group word** (`W6SKY`, `KALL`, `N0BLN`): not a group addressee — prefixes match only at the start, `ALL` only exactly. Test in Task 1.

---

### Task 1: Wider group-address recognition

**Files:**
- Modify: `paracon/paracon.py` (`AprsScreen._is_group_call`)
- Modify: `docs/userguide.rst` ("Receiving messages and acknowledgements" paragraph listing group addressees)
- Test: `tests/test_aprs_messages.py`

**Interfaces:**
- Produces: `AprsScreen._is_group_call(call: str) -> bool` (static, unchanged signature) — used by Task 2.

- [ ] **Step 1: Write the failing tests**

Extend the existing parametrize of `test_group_message_shown_but_never_acked` with `'ALL', 'NWS-WARN', 'NWS_ADVIS', 'SKYCSL', 'CWAOKC', 'BOMVIC'`, and add:

```python
@pytest.mark.parametrize('call', ['W6SKY', 'KALL', 'N0BLN', 'ALLEN', 'NWS'])
def test_callsign_containing_group_word_is_not_group(call):
    assert _mod.AprsScreen._is_group_call(call) is False
```

- [ ] **Step 2: Run to verify they fail**

Run: `python3 -m pytest -q tests/test_aprs_messages.py`
Expected: the new group parametrizations FAIL (message not shown); `NWS`, `W6SKY` etc. already PASS.

- [ ] **Step 3: Implement** — `call.upper()` in `('CQ', 'QST', 'ALL')` or `startswith(('BLN', 'NWS-', 'NWS_', 'SKY', 'CWA', 'BOM'))`. Update the docstring. Update the user guide paragraph to list `ALL` and the NWS/SKY/CWA/BOM weather alert addressees.

- [ ] **Step 4: Run tests** — `python3 -m pytest -q` → all PASS; `tox -e py314` → no flake8 errors.

- [ ] **Step 5: Commit**

```bash
git add paracon/paracon.py tests/test_aprs_messages.py docs/userguide.rst
git commit -m "Recognize ALL and weather alert addressees as APRS group messages"
```

---

### Task 2: Recent stations list (model + persistence)

**Files:**
- Modify: `paracon/paracon.py` (new module function `recent_add`, new `AprsScreen` methods, hooks in `_add_inbound` and `_send`)
- Modify: `paracon/paracon.def` (add `recent = ` under `[AprsMessages]`, after `via`)
- Test: `tests/test_aprs_messages.py`

**Interfaces:**
- Consumes: `AprsScreen._is_group_call` (Task 1).
- Produces:
  - `RECENT_LIMIT = 15` (module constant)
  - `recent_add(recent: list, call: str, limit: int = RECENT_LIMIT) -> list` — pure; returns a new list with `call.upper()` first, any case-insensitive duplicate removed, truncated to `limit`.
  - `AprsScreen._recent_calls(self) -> list` — reads `config.get('AprsMessages', 'recent')`; `None`/`''` → `[]`.
  - `AprsScreen._remember(self, call: str) -> None` — ignores empty and group calls; otherwise `config.set('AprsMessages', 'recent', ' '.join(recent_add(...)))` then `config.save_config()`.
  - `AprsScreen._last_sender` — attribute, `''` initially (set in `__init__`), updated to the sender of every displayed inbound message (direct and group). Used by Task 3.

- [ ] **Step 1: Write the failing tests**

Update the `screen` fixture so config writes are visible: `cfg.set.side_effect = lambda s, k, v: values.__setitem__((s, k), v)`, and set `scr._last_sender = ''`. Then:

```python
def test_recent_add_puts_newest_first_and_dedupes():
    assert _mod.recent_add(['W6ABC', 'N0CALL'], 'n0call') == ['N0CALL', 'W6ABC']

def test_recent_add_keeps_ssids_distinct():
    assert _mod.recent_add(['W6ABC'], 'w6abc-9') == ['W6ABC-9', 'W6ABC']

def test_recent_add_caps_at_limit():
    calls = ['K{}AAA'.format(i) for i in range(15)]
    assert _mod.recent_add(calls, 'W6NEW') == ['W6NEW'] + calls[:14]

@pytest.mark.parametrize('stored', [None, ''])
def test_recent_calls_empty_when_unset(screen, stored):
    _mod.config.set('AprsMessages', 'recent', stored)
    assert screen._recent_calls() == []

def test_received_direct_message_remembers_sender(screen):
    screen.receive_unproto_text('W6ABC', _msg(MY_CALL, 'hi{12'))
    assert screen._recent_calls() == ['W6ABC']
    assert screen._last_sender == 'W6ABC'

def test_received_group_message_remembers_sender_not_group(screen):
    screen.receive_unproto_text('W6ABC', _msg('CQ', 'hello'))
    assert screen._recent_calls() == ['W6ABC']

def test_message_to_someone_else_not_remembered(screen):
    screen.receive_unproto_text('W6ABC', _msg('N0CALL', 'hi'))
    assert screen._recent_calls() == []

def test_remember_ignores_group_address(screen):
    screen._remember('QST')
    assert screen._recent_calls() == []
```

Outbound: add `test_sent_message_remembers_to` — set `values[('AprsMessages','to')] = 'N0CALL'`, a valid `src`, stub `_mod.ax25.Address.valid_call` to return True (monkeypatch), set `screen._aprs_msg_counter = 0`, call `screen._send(None, 'hello')`, assert `screen._recent_calls() == ['N0CALL']`.

- [ ] **Step 2: Run to verify they fail** — `python3 -m pytest -q tests/test_aprs_messages.py` → new tests FAIL (`recent_add` not defined / attribute errors).

- [ ] **Step 3: Implement** the Interfaces above. Call `self._remember(call_from)` and set `self._last_sender = call_from` inside `_add_inbound` only for `aprs_inbound` and `aprs_group` lines (i.e. in `_add_inbound` itself, which is only used for those). Call `self._remember(to)` in `_send` after a successful `send_unproto`. Add `recent = ` to `paracon.def`.

- [ ] **Step 4: Run tests** — `python3 -m pytest -q` → all PASS; `tox -e py314` clean.

- [ ] **Step 5: Commit**

```bash
git add paracon/paracon.py paracon/paracon.def tests/test_aprs_messages.py
git commit -m "Keep a persisted list of recent APRS message stations"
```

---

### Task 3: Switch "To" by double-click and Alt-R

**Files:**
- Modify: `paracon/paracon.py` (new `AprsLine` class just above `AprsScreen`; `AprsScreen.add_line`, `_add_inbound`, `_send`, `keypress`, new `_set_to`, `_reply_last`)
- Modify: `docs/userguide.rst` (APRS Messages section: new "**Replying and switching stations**" paragraph)
- Test: `tests/test_aprs_messages.py`

**Interfaces:**
- Consumes: `_last_sender` (Task 2).
- Produces:
  - `class AprsLine(urwid.WidgetWrap)`: `__init__(self, markup, reply_to=None, on_reply=None)` wraps `urwid.AttrMap(urwid.Text(markup), 'monitor_text')`; attributes `reply_to`, `on_reply`. `mouse_event(self, size, event, button, col, row, focus)` → if `event == 'double mouse press'` and `button == 1` and `reply_to` and `on_reply`: call `on_reply(reply_to)`, return `True`; otherwise return `False`.
  - `AprsScreen.add_line(self, line, reply_to=None)` — builds an `AprsLine(line, reply_to, self._set_to)` instead of the bare `AttrMap`.
  - `AprsScreen._set_to(self, call: str) -> None` — `config.set('AprsMessages', 'to', call.upper())`, `config.save_config()`, `self._set_info()`, then focus the entry line (`self._pile.focus_position = 2`). Used by Task 4.
  - `AprsScreen._reply_last(self) -> None` — `_set_to(self._last_sender)` if non-empty, else nothing.
  - `keypress`: `'meta r'` → `self._reply_last()`, return `None`. Handle it after the menubar and before passing to `super().keypress`.

Reply targets: `_add_inbound` passes `reply_to=call_from` (which is already the third-party originator); `_send` passes `reply_to=to`; ACK and error lines pass nothing.

- [ ] **Step 1: Write the failing tests**

Change the fixture's `add_line` to record replies: `scr.replies = []` and `scr.add_line = lambda line, reply_to=None: (scr.lines.append(line), scr.replies.append(reply_to))`; add `scr._set_info = MagicMock()` and `scr._pile = MagicMock()`. Then:

```python
def test_inbound_line_replies_to_sender(screen):
    screen.receive_unproto_text('W6ABC', _msg(MY_CALL, 'hi{12'))
    assert screen.replies == ['W6ABC']

def test_group_line_replies_to_sender(screen):
    screen.receive_unproto_text('W6ABC', _msg('CQ', 'hello'))
    assert screen.replies == ['W6ABC']

def test_third_party_line_replies_to_originator(screen):
    screen.receive_unproto_text(
        'KC6SSM-5', '}EMAIL>APJIE4,TCPIP,KC6SSM-5*::K6XYZ    :hi')
    assert screen.replies == ['EMAIL']

def test_set_to_updates_config_and_focuses_entry(screen):
    screen._set_to('w6abc-9')
    assert _mod.config.get('AprsMessages', 'to') == 'W6ABC-9'
    _mod.config.save_config.assert_called()
    screen._set_info.assert_called()
    assert screen._pile.focus_position == 2

def test_alt_r_replies_to_last_sender(screen):
    screen.receive_unproto_text('W6ABC', _msg(MY_CALL, 'hi'))
    screen.receive_unproto_text('N0CALL', _msg('QST', 'net tonight'))
    screen._reply_last()
    assert _mod.config.get('AprsMessages', 'to') == 'N0CALL'

def test_alt_r_with_nothing_received_does_nothing(screen):
    screen._reply_last()
    assert _mod.config.get('AprsMessages', 'to') is None

def test_line_double_click_calls_reply():
    calls = []
    line = _mod.AprsLine.__new__(_mod.AprsLine)
    line.reply_to, line.on_reply = 'W6ABC', calls.append
    assert line.mouse_event((80,), 'double mouse press', 1, 0, 0, True) is True
    assert line.mouse_event((80,), 'mouse press', 1, 0, 0, True) is False
    assert calls == ['W6ABC']

def test_line_without_reply_ignores_double_click():
    line = _mod.AprsLine.__new__(_mod.AprsLine)
    line.reply_to, line.on_reply = None, MagicMock()
    assert line.mouse_event((80,), 'double mouse press', 1, 0, 0, True) is False
    line.on_reply.assert_not_called()
```

(`AprsLine` is built with `__new__` because `urwid.WidgetWrap` is `object` in the test stubs.)

- [ ] **Step 2: Run to verify they fail** — `python3 -m pytest -q tests/test_aprs_messages.py` → new tests FAIL.

- [ ] **Step 3: Implement** the Interfaces above. Write the user-guide paragraph: double-click a received message to reply to its sender (also for CQ/QST/bulletins), double-click your own sent message to go back to that station, Alt-R replies to the last message received.

- [ ] **Step 4: Run tests** — `python3 -m pytest -q` → all PASS; `tox -e py314` clean.

- [ ] **Step 5: Commit**

```bash
git add paracon/paracon.py tests/test_aprs_messages.py docs/userguide.rst
git commit -m "Switch APRS To by double-clicking a message or Alt-R"
```

---

### Task 4: "To" menu with recent stations dialog

**Files:**
- Modify: `paracon/paracon.py` (`AprsScreen.MenuCommand`, `_handle_menu_command`; new `RecentStationsDialog(urwidx.Dialog)` placed after `AprsDialog`)
- Modify: `docs/userguide.rst` (same APRS paragraph: the To command / Alt-T)

**Interfaces:**
- Consumes: `_recent_calls()` (Task 2), `_set_to()` (Task 3).
- Produces:
  - `AprsScreen.MenuCommand.RECENT = 'To'` (after `CONFIGURE`; gives Alt-T).
  - `class RecentStationsDialog(urwidx.Dialog)`: `signals = ['dialog_button', 'station_selected']`; `__init__(self, calls: list)` → title `"Recent Stations"`, buttons `['Cancel']`, escape `0`. `get_body()` → `urwid.Pile` of one `urwid.Button` per call (each wrapped `urwid.AttrMap(btn, 'button_select', 'button_focus')`, as `urwidx.ButtonSet` does), or a centered `urwid.Text("No recent stations")` when `calls` is empty. Clicking/Enter on a call remembers it and calls `self._callback(0)`; the `dialog_button` handler returns `True` (close) and, if a call was chosen, emits `station_selected` with that call.
  - `AprsScreen._choose_recent(self)` — opens `RecentStationsDialog(self._recent_calls())`, connects `station_selected` to `lambda call: self._set_to(call)`, shows it with `dlg.show(app._loop)`.

- [ ] **Step 1: Implement** the Interfaces above. (Dialog behaviour is urwid layout; it is checked by hand in Step 3 rather than unit-tested.)

- [ ] **Step 2: Run the automated checks** — `python3 -m pytest -q` → all PASS; `tox -e py314` clean.

- [ ] **Step 3: Manual check** — run `python3 -m paracon.paracon` against a Direwolf/AGWPE server (or ask the user to). In the Messages window confirm:
  - menu shows `Dest/Src  To`, status line still fits;
  - Alt-T and clicking `To` open the list, newest first; arrows + Enter and mouse click select; Esc/Cancel closes without change;
  - after selecting, the status line shows the new To and typing goes to the entry line;
  - empty list shows "No recent stations";
  - double-click on a received line and on a sent line switches To; ACK lines do nothing;
  - quit and restart: list and To are kept; Alt-D shows the same To.

- [ ] **Step 4: Commit**

```bash
git add paracon/paracon.py docs/userguide.rst
git commit -m "Add To menu listing recent APRS stations"
```

---

### Final check

- [ ] `python3 -m pytest -q` → all PASS; `tox` → all envs clean (at minimum `tox -e py314` if other interpreters aren't installed — say which ran).
- [ ] `git log --oneline main..aprs-quick-to` shows spec, plan and four task commits. Do not push or open a PR unless the user asks.
