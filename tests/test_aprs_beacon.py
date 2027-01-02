# =============================================================================
# Tests for the APRS Messages position beacon, with the real urwid, urwidx and
# config, run in separate processes because other test modules replace them
# with stubs. The AGWPE server is always a mock, so nothing is transmitted.
# =============================================================================

import pathlib
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip('urwid')

_PARACON_DIR = pathlib.Path(__file__).parent.parent / 'paracon'

_SETUP = textwrap.dedent('''
    import os
    import sys
    import threading
    from unittest.mock import MagicMock

    os.environ['HOME'] = os.getcwd()
    sys.path.insert(0, {paracon_dir!r})
    for name in ('ax25', 'ax25.netrom', 'pserver'):
        sys.modules[name] = MagicMock()
    import config as config_module
    import importlib.util
    import urwid

    # Lay out the default config as build_zipapp.sh does
    os.mkdir('paracon_config')
    open('paracon_config/__init__.py', 'w').close()
    os.symlink({paracon_dir!r} + '/paracon.def', 'paracon_config/paracon.def')
    spec = importlib.util.spec_from_file_location(
        '_paracon_real', {paracon_dir!r} + '/paracon.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class App(metaclass=urwid.MetaSignals):
        signals = ['server_started']

    cfg = mod.config
    app = mod.app = App()
    import pathlib
    app.log_dir = pathlib.Path.cwd()
    app.server = MagicMock()
    app.ports = MagicMock()
    app.ports.valid_port.side_effect = lambda port: port
    app.ports.port_info = ['Port 1']
    app.server_disappeared = MagicMock()
    alarms = []
    app._loop = MagicMock()
    app._loop.set_alarm_in.side_effect = (
        lambda sec, cb, data=None: alarms.append((cb, data)))
    send = app.server.send_unproto

    def put(**values):
        for key, value in values.items():
            cfg.set('AprsMessages', key, value)

    put(source='K6XYZ', via='WIDE1-1 WIDE2-1')
    screen = mod.AprsScreen(None)
    size = (80, 24)

    def text():
        return [row.decode() for row in screen.render(size, True).text]

    def log():
        return [w.original_widget.text.split('] ', 1)[-1]
                for w in screen._log.contents]

    def finish():
        while alarms:
            cb, data = alarms.pop(0)
            data[0].join(5)
            cb(app._loop, data)

    text()
''')


def _run(tmp_path, body):
    script = (_SETUP.format(paracon_dir=str(_PARACON_DIR))
              + textwrap.dedent(body))
    result = subprocess.run(
        [sys.executable, '-c', script], capture_output=True, text=True,
        cwd=tmp_path, timeout=60)
    assert result.returncode == 0, result.stderr


def test_gps_beacon_leaves_typing_alone(tmp_path):
    _run(tmp_path, '''
        mod.aprspos.gps_position = lambda: (37.425, -122.085)
        put(beacon_lat='1', beacon_lon='2', beacon_message='On 2m')
        screen._entry.set_edit_text('half a mess')
        screen.keypress(size, 'meta b')
        finish()
        send.assert_called_once_with(
            0, 'K6XYZ', 'APICON', '=3725.50N/12205.10W-On 2m',
            ['WIDE1-1', 'WIDE2-1'])
        assert log() == ['Beacon sent (GPS): 3725.50N 12205.10W On 2m']
        assert screen._entry.edit_text == 'half a mess'
    ''')


def test_falls_back_to_typed_position(tmp_path):
    _run(tmp_path, '''
        mod.aprspos.gps_position = lambda: None
        put(beacon_lat='37.425', beacon_lon='-122.085')
        screen.keypress(size, 'meta b')
        finish()
        assert send.call_args[0][3] == '=3725.50N/12205.10W-'
        assert log() == ['Beacon sent (fixed): 3725.50N 12205.10W']
    ''')


def test_gps_position_on_equator_and_meridian_is_used(tmp_path):
    _run(tmp_path, '''
        mod.aprspos.gps_position = lambda: (0.0, 0.0)
        put(beacon_lat='1', beacon_lon='2')
        screen.keypress(size, 'meta b')
        finish()
        assert send.call_args[0][3] == '=0000.00N/00000.00E-'
    ''')


def test_typed_only_never_asks_gps(tmp_path):
    _run(tmp_path, '''
        mod.aprspos.gps_position = MagicMock()
        cfg.set_bool('AprsMessages', 'beacon_gps', False)
        put(beacon_lat='37.425', beacon_lon='-122.085')
        screen.keypress(size, 'meta b')
        assert not mod.aprspos.gps_position.called
        assert send.call_count == 1
    ''')


@pytest.mark.parametrize('setup', [
    '',
    "put(beacon_lat='junk', beacon_lon='2')",
])
def test_no_position_sends_nothing(tmp_path, setup):
    _run(tmp_path, '''
        mod.aprspos.gps_position = lambda: None
        {}
        screen.keypress(size, 'meta b')
        finish()
        assert not send.called
        assert log() == [
            'Beacon not sent: no position available (set one with Pos)']
    '''.format(setup))


def test_invalid_source_sends_nothing(tmp_path):
    _run(tmp_path, '''
        mod.ax25.Address.valid_call.return_value = False
        mod.aprspos.gps_position = lambda: (1, 2)
        screen.keypress(size, 'meta b')
        finish()
        assert not send.called
        assert log() == ['Beacon not sent: a valid source is required']
    ''')


def test_second_press_during_lookup_is_ignored(tmp_path):
    _run(tmp_path, '''
        release = threading.Event()
        def slow():
            release.wait(5)
            return (1, 2)
        mod.aprspos.gps_position = slow
        screen.keypress(size, 'meta b')
        screen.keypress(size, 'meta b')
        assert not send.called
        release.set()
        finish()
        assert send.call_count == 1
        screen.keypress(size, 'meta b')
        finish()
        assert send.call_count == 2
    ''')


def test_server_gone_during_lookup(tmp_path):
    _run(tmp_path, '''
        release = threading.Event()
        def slow():
            release.wait(5)
            return (1, 2)
        mod.aprspos.gps_position = slow
        screen.keypress(size, 'meta b')
        app.server = None
        release.set()
        finish()
        assert not send.called
        assert log() == ['Not connected to AGWPE server']
    ''')


def test_broken_pipe_is_reported(tmp_path):
    _run(tmp_path, '''
        mod.aprspos.gps_position = lambda: (1, 2)
        send.side_effect = BrokenPipeError
        screen.keypress(size, 'meta b')
        finish()
        assert log() == ['AGWPE server has disconnected']
        assert app.server_disappeared.called
    ''')


def test_dialog_saves_settings_including_percent(tmp_path):
    _run(tmp_path, '''
        dlg = mod.BeaconDialog()
        urwid.connect_signal(dlg, 'beacon_info', screen._change_beacon_config)
        dlg.get_body().render((60,), True)
        fields = {f.name: f.widget for f in dlg.fields}
        assert dlg.validate() is None
        fields['source']._item_selected(None, 1)
        assert dlg.validate() == 'Latitude and longitude are required'
        fields['lat'].set_edit_text('95')
        fields['lon'].set_edit_text('-122.085')
        assert dlg.validate().startswith('Latitude must')
        fields['lat'].set_edit_text('37.425')
        fields['lon'].set_edit_text('-190')
        assert dlg.validate().startswith('Longitude must')
        fields['lon'].set_edit_text('-122.085')
        fields['symbol']._item_selected(None, 2)
        fields['message'].set_edit_text('Battery 80% ')
        assert dlg.validate() is None
        dlg.save()

        mod.config = config_module.Config('paracon', 'paracon_config')
        screen.keypress(size, 'meta b')
        finish()
        assert send.call_args[0][3] == '=3725.50N/12205.10W>Battery 80%'
        again = mod.BeaconDialog()
        again.get_body()
        assert again.get_edit_str_value('message') == 'Battery 80%'
        assert again.get_dropdown_value('symbol') == (2, 'Car')
        assert again.get_dropdown_value('source')[0] == 1
    ''')


def test_symbol_from_config_file_is_kept(tmp_path):
    _run(tmp_path, '''
        put(beacon_symbol='A#')
        dlg = mod.BeaconDialog()
        dlg.get_body()
        seen = []
        urwid.connect_signal(dlg, 'beacon_info', seen.append)
        dlg.save()
        assert seen[0].symbol == 'A#'
    ''')


def test_message_field_limits_what_can_be_typed(tmp_path):
    _run(tmp_path, '''
        dlg = mod.BeaconDialog()
        dlg.get_body()
        field = next(f.widget for f in dlg.fields if f.name == 'message')
        for key in ('a', '|', '~', '\\u00e9', ' ', '}'):
            field.keypress((60,), key)
        assert field.edit_text == 'a }'
        for _ in range(60):
            field.keypress((60,), 'x')
        assert len(field.edit_text) == 43
    ''')


def test_to_still_fits_at_80_columns(tmp_path):
    _run(tmp_path, '''
        put(source='N6AMQ-10', to='W6ABC-10', via='')
        screen._set_info()
        row = text()[-3]
        assert 'Beacon' in row and 'Pos' in row, row
        assert 'To: W6ABC-10' in row, row
    ''')
