# =============================================================================
# Tests for APRS position formatting and the gpsd client.
# =============================================================================

import contextlib
import json
import socket
import threading
import time

import pytest

import aprspos


@pytest.mark.parametrize('position,expected', [
    ((37.425, -122.085), '=3725.50N/12205.10W-'),
    ((-33.8568, 151.2153), '=3351.41S/15112.92E-'),
    ((0, 0), '=0000.00N/00000.00E-'),
    ((9.99999, -99.99999), '=1000.00N/10000.00W-'),
    ((90, -180), '=9000.00N/18000.00W-'),
])
def test_format_position(position, expected):
    assert aprspos.format_position(position, '/-') == expected


def test_format_position_symbol_and_comment():
    assert aprspos.format_position((37.425, -122.085), '\\>', 'On 2m') == (
        '=3725.50N\\12205.10W>On 2m')


@pytest.mark.parametrize('lat,lon', [
    ('', ''), (None, None), ('37.4', ''), ('abc', '1'), ('nan', '1'),
    ('inf', '1'), ('90.1', '0'), ('0', '-180.1')])
def test_parse_position_rejects(lat, lon):
    assert aprspos.parse_position(lat, lon) is None


def test_parse_position_accepts_strings():
    assert aprspos.parse_position('37.5', '-122') == (37.5, -122.0)


@pytest.mark.parametrize('symbol,valid', [
    ('/-', True), ('\\>', True), ('A#', True), ('', False), (None, False),
    ('/', False), ('a-', False), ('/--', False)])
def test_valid_symbol(symbol, valid):
    assert aprspos.valid_symbol(symbol) is valid


def test_offered_symbols_are_valid():
    assert all(aprspos.valid_symbol(code) for _, code in aprspos.SYMBOLS)


@contextlib.contextmanager
def _gpsd(*chunks, close=False):
    """A fake gpsd that sends chunks to one client."""
    done = threading.Event()
    with socket.create_server(('127.0.0.1', 0)) as server:
        def serve():
            conn, _ = server.accept()
            with conn:
                conn.recv(1024)
                for chunk in chunks:
                    conn.sendall(chunk)
                if not close:
                    done.wait(10)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        try:
            yield server.getsockname()[1]
        finally:
            done.set()
            thread.join(10)


def _line(**report):
    return json.dumps(report).encode() + b'\n'


_DEVICES = _line(**{'class': 'DEVICES', 'devices': [{'path': '/dev/gps'}]})
_NO_FIX = _line(**{'class': 'TPV', 'mode': 1})
_FIX = _line(**{'class': 'TPV', 'mode': 3, 'lat': 37.425, 'lon': -122.085})


def test_gps_position_waits_for_fix_past_junk_and_split_lines():
    with _gpsd(_DEVICES, b'junk\n[1]\n', _NO_FIX + _FIX[:20],
               _FIX[20:]) as port:
        assert aprspos.gps_position('127.0.0.1', port, 5) == (37.425, -122.085)


def test_gps_position_without_devices_does_not_wait():
    started = time.monotonic()
    with _gpsd(_line(**{'class': 'DEVICES', 'devices': []})) as port:
        assert aprspos.gps_position('127.0.0.1', port, 5) is None
    assert time.monotonic() - started < 3


@pytest.mark.parametrize('chunks', [(), (_DEVICES, _NO_FIX)])
def test_gps_position_times_out(chunks):
    with _gpsd(*chunks) as port:
        assert aprspos.gps_position('127.0.0.1', port, 0.3) is None


def test_gps_position_connection_closed():
    with _gpsd(_DEVICES, close=True) as port:
        assert aprspos.gps_position('127.0.0.1', port, 5) is None


def test_gps_position_no_server():
    with socket.create_server(('127.0.0.1', 0)) as server:
        port = server.getsockname()[1]
    assert aprspos.gps_position('127.0.0.1', port, 1) is None
