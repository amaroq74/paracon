# =============================================================================
# Tests for APRS Messages lines with the real urwid and urwidx, run in a
# separate process because other test modules replace urwid with stubs.
# =============================================================================

import pathlib
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip('urwid')

_PARACON_DIR = pathlib.Path(__file__).parent.parent / 'paracon'

_SCRIPT = textwrap.dedent('''
    import importlib.util
    import sys
    from unittest.mock import MagicMock

    sys.path.insert(0, {paracon_dir!r})
    for name in ('ax25', 'ax25.netrom', 'config', 'pserver'):
        sys.modules[name] = MagicMock()
    import urwidx

    spec = importlib.util.spec_from_file_location(
        '_paracon_real', {paracon_file!r})
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    walker = urwidx.LoggingDequeListWalker([])
    walker.set_logfile({logfile!r})
    walker.append(mod.AprsLine(
        ('aprs_inbound', '[12:00:00] From W6ABC To K6XYZ: hi'), 'W6ABC'))
    walker.append(mod.AprsLine(('aprs_ack', '[12:00:01] ACK [1] sent')))
''')


def test_aprs_lines_are_written_to_log(tmp_path):
    logfile = tmp_path / 'aprs_messages.log'
    script = _SCRIPT.format(
        paracon_dir=str(_PARACON_DIR),
        paracon_file=str(_PARACON_DIR / 'paracon.py'),
        logfile=str(logfile))
    result = subprocess.run(
        [sys.executable, '-c', script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert logfile.read_text() == (
        '[12:00:00] From W6ABC To K6XYZ: hi\n'
        '[12:00:01] ACK [1] sent\n')
