# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Paracon is a packet radio terminal TUI (Text User Interface) application for Linux, Mac, and Windows. It communicates with AGWPE-compatible packet engine servers (Direwolf, ldsped, AGWPE) using the AX.25 protocol.

## Commands

**Lint:**
```bash
tox
```
Runs `flake8` across Python 3.9–3.14. Configured in `tox.ini` to ignore E221 and W503. Excludes `.tox`, `docs`, and `_zipapp` directories.

**Build distributable:**
```bash
./build_zipapp.sh
```
Creates a self-contained `paracon_<version>.pyz` zipapp with all dependencies bundled.

**Run directly:**
```bash
python3 -m paracon.paracon
```

## Architecture

The codebase has four layers:

1. **`paracon/paracon.py`** — Main application. Contains the `Application` class (the top-level controller), all UI windows (`MonitorWindow`, `ConnectionWindow`, `UnprotoWindow`, `AprsMessagesWindow`), their panels, dialogs, and the `run()` entry point. This is where all user interaction, menu handling, and event dispatch lives.

2. **`paracon/urwidx.py`** — Custom Urwid widget extensions. Provides reusable TUI components and utilities not in the urwid library itself. Referenced throughout `paracon.py`.

3. **`paracon/pserver.py`** — Server abstraction over `pyham_pe` (the AGWPE protocol library). Exposes `Server`, `_Monitor` (event-queue-based monitor), and `_Connection` (event-queue-based AX.25 connection). All radio I/O goes through this layer.

4. **`paracon/config.py`** — INI-based configuration with user overrides layered on top of defaults from `paracon/paracon.def`.

**Key dependencies:**
- `urwid` ≥ 3.x — TUI framework
- `pyham_ax25` — AX.25 protocol implementation
- `pyham_pe` — Packet Engine (AGWPE) protocol wrapper

Entry point: `paracon:run` (defined in `paracon/paracon.py`).

## Key Conventions

- Python 3.9+ required; no walrus operator or 3.10+ match statements.
- Linting is flake8 with pep8-naming (`N8xx` rules apply).
- The `Application` class uses `urwid.MetaSignals` for event signaling.
- All radio events flow through async event queues in `pserver.py`; UI updates are driven by urwid's main loop alarm callbacks.
- Configuration changes are tracked via a "changed" flag in `Config`; the app writes config back on clean exit.
