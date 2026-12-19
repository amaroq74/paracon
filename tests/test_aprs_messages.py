# =============================================================================
# Tests for AprsScreen inbound message filtering and display.
# =============================================================================

import importlib.util
import pathlib
import sys
import types
from unittest.mock import MagicMock

import pytest


def _urwid_stub():
    mod = types.ModuleType('urwid')
    mod.ListBox = object
    mod.WidgetWrap = object
    mod.AttrMap = object
    mod.__getattr__ = lambda name: MagicMock()
    return mod


_STUBS = {
    'urwid': _urwid_stub(),
    'ax25': MagicMock(),
    'ax25.netrom': MagicMock(),
    'config': MagicMock(),
    'pserver': MagicMock(),
    'urwidx': MagicMock(),
}

for _name, _stub in _STUBS.items():
    sys.modules.pop(_name, None)
    sys.modules[_name] = _stub

_PARACON_FILE = pathlib.Path(__file__).parent.parent / 'paracon' / 'paracon.py'
_spec = importlib.util.spec_from_file_location('_paracon_aprs', _PARACON_FILE)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

MY_CALL = 'K6XYZ'


@pytest.fixture
def screen(monkeypatch):
    values = {('AprsMessages', 'source'): MY_CALL}
    cfg = MagicMock()
    cfg.get.side_effect = lambda s, k: values.get((s, k))
    cfg.set.side_effect = lambda s, k, v: values.__setitem__((s, k), v)
    monkeypatch.setattr(_mod, 'config', cfg)
    monkeypatch.setattr(_mod, 'app', MagicMock(), raising=False)
    scr = _mod.AprsScreen.__new__(_mod.AprsScreen)
    scr._seen_msg_ids = set()
    scr._seen_acks = set()
    scr._seen_group_msgs = set()
    scr._last_sender = ''
    scr._list = MagicMock(size=(80, 20))
    scr.lines = []
    scr.acks = []
    scr.replies = []
    scr.add_line = lambda line, reply_to=None: (
        scr.lines.append(line), scr.replies.append(reply_to))
    scr._set_info = MagicMock()
    scr._pile = MagicMock()
    scr._send_ack = lambda to, num: scr.acks.append((to, num))
    return scr


def _msg(to, body):
    return ':{:<9}:{}'.format(to, body)


def _shown(scr):
    """Displayed (attribute, text) pairs, without the timestamps."""
    return [(attr, text.split('] ', 1)[1]) for attr, text in scr.lines]


def test_direct_message_shown_and_acked(screen):
    screen.receive_unproto_text('W6ABC', _msg(MY_CALL, 'hi{12'))
    assert _shown(screen) == [
        ('aprs_inbound', 'From W6ABC To K6XYZ [12]: hi')]
    assert screen.acks == [('W6ABC', '12')]


@pytest.mark.parametrize('to', [
    'CQ', 'QST', 'BLN', 'BLN1', 'BLNA', 'BLN1WX', 'ALL', 'NWS-WARN',
    'NWS_ADVIS', 'SKYCSL', 'CWAOKC', 'BOMVIC'])
def test_group_message_shown_but_never_acked(screen, to):
    screen.receive_unproto_text('W6ABC', _msg(to, 'hello{3'))
    assert _shown(screen) == [
        ('aprs_group', 'From W6ABC To {} [3]: hello'.format(to))]
    assert screen.acks == []


def test_number_omitted_when_absent(screen):
    screen.receive_unproto_text('W6ABC', _msg('BLN1', 'Net tonight'))
    assert _shown(screen) == [
        ('aprs_group', 'From W6ABC To BLN1: Net tonight')]


@pytest.mark.parametrize('to', ['N6DEF', 'CQDX', 'QSTX', 'K6XYZ-1'])
def test_other_addressees_ignored(screen, to):
    screen.receive_unproto_text('W6ABC', _msg(to, 'hello{3'))
    assert screen.lines == []
    assert screen.acks == []


@pytest.mark.parametrize('call', ['W6SKY', 'KALL', 'N0BLN', 'ALLEN', 'NWS'])
def test_callsign_containing_group_word_is_not_group(call):
    assert _mod.AprsScreen._is_group_call(call) is False


def test_repeated_group_message_shown_once(screen):
    for call, to, body in [
            ('W6ABC', 'BLN1', 'one'), ('W6ABC', 'BLN1', 'one'),
            ('W6ABC', 'BLN1', 'two'), ('W6ABC', 'BLN2', 'one'),
            ('N6DEF', 'BLN1', 'one')]:
        screen.receive_unproto_text(call, _msg(to, body))
    assert len(screen.lines) == 4


def test_group_number_does_not_hide_direct_message(screen):
    screen.receive_unproto_text('W6ABC', _msg('CQ', 'hello{3'))
    screen.receive_unproto_text('W6ABC', _msg(MY_CALL, 'hi{3'))
    assert len(screen.lines) == 2
    assert screen.acks == [('W6ABC', '3')]


def test_third_party_bulletin_shows_originator(screen):
    screen.receive_unproto_text(
        'IGATE', '}W6ABC>APRS,TCPIP,IGATE*:' + _msg('BLN1', 'Net'))
    assert _shown(screen) == [('aprs_group', 'From W6ABC To BLN1: Net')]


def test_malformed_third_party_header_ignored(screen):
    screen.receive_unproto_text('IGATE', '}junk:' + _msg('BLN1', 'Net'))
    assert screen.lines == []


def test_echo_of_own_group_message_ignored(screen):
    screen.receive_unproto_text(MY_CALL, _msg('CQ', 'hello{3'))
    assert screen.lines == []


def test_bulletin_missed_before_window_opened_is_shown_on_repeat(screen):
    screen._list.size = None
    screen.receive_unproto_text('W6ABC', _msg('BLN1', 'Net'))
    screen.lines.clear()
    screen._list.size = (80, 20)
    screen.receive_unproto_text('W6ABC', _msg('BLN1', 'Net'))
    assert len(screen.lines) == 1


def test_recent_add_puts_newest_first_and_dedupes():
    assert _mod.recent_add(['W6ABC', 'N0CALL'], 'n0call') == [
        'N0CALL', 'W6ABC']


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


def test_recent_list_is_saved(screen):
    screen._remember('W6ABC')
    _mod.config.save_config.assert_called()


def test_sent_message_remembers_to(screen, monkeypatch):
    monkeypatch.setattr(
        _mod.ax25.Address, 'valid_call', lambda c: True, raising=False)
    _mod.config.set('AprsMessages', 'to', 'N0CALL')
    screen._aprs_msg_counter = 0
    screen._send(None, 'hello')
    assert screen._recent_calls() == ['N0CALL']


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


def test_sent_line_replies_to_destination(screen, monkeypatch):
    monkeypatch.setattr(
        _mod.ax25.Address, 'valid_call', lambda c: True, raising=False)
    _mod.config.set('AprsMessages', 'to', 'N0CALL')
    screen._aprs_msg_counter = 0
    screen._send(None, 'hello')
    assert screen.replies == ['N0CALL']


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
    assert line.mouse_event(
        (80,), 'double mouse press', 1, 0, 0, True) is True
    assert line.mouse_event((80,), 'mouse press', 1, 0, 0, True) is False
    assert calls == ['W6ABC']


def test_line_without_reply_ignores_double_click():
    line = _mod.AprsLine.__new__(_mod.AprsLine)
    line.reply_to, line.on_reply = None, MagicMock()
    assert line.mouse_event(
        (80,), 'double mouse press', 1, 0, 0, True) is False
    line.on_reply.assert_not_called()


def test_to_menu_opens_recent_stations(screen):
    screen._choose_recent = MagicMock()
    screen._handle_menu_command(_mod.AprsScreen.MenuCommand.RECENT)
    screen._choose_recent.assert_called_once_with()


def test_recent_list_not_saved_when_unchanged(screen):
    screen._remember('W6ABC')
    _mod.config.save_config.reset_mock()
    screen.receive_unproto_text('W6ABC', _msg(MY_CALL, 'again'))
    _mod.config.save_config.assert_not_called()
