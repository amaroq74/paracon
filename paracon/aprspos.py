# =============================================================================
# Copyright (c) 2021-2025 Martin F N Cooper
#
# Author: Martin F N Cooper
# License: MIT License
# =============================================================================

"""
APRS Position

Support for APRS position beacons: checking and formatting positions, and
reading the current position from a gpsd server. There is no UI code here.
Positions are (latitude, longitude) tuples in decimal degrees, with north and
east positive.
"""

import json
import math
import re
import socket
import time

GPSD_HOST = 'localhost'
GPSD_PORT = 2947
GPSD_TIMEOUT = 3.0

# Longest comment the APRS spec allows after a position without a timestamp
MAX_COMMENT = 43

DEFAULT_SYMBOL = '/-'

# Commonly used APRS symbols: symbol table identifier plus symbol code
SYMBOLS = [
    ('House', '/-'),
    ('Portable', '/;'),
    ('Car', '/>'),
    ('Truck', '/k'),
    ('Van', '/v'),
    ('RV', '/R'),
    ('Motorcycle', '/<'),
    ('Bicycle', '/b'),
    ('Person', '/['),
    ('Boat', '/s'),
    ('Laptop', '/l'),
]

_SYMBOL_PATTERN = re.compile(r'[/\\0-9A-Z][!-~]')


def valid_symbol(symbol):
    return bool(symbol and _SYMBOL_PATTERN.fullmatch(symbol))


def parse_position(lat, lon):
    """
    Return a position from a latitude and longitude given as numbers or
    strings, or None if they do not make up a valid position.
    """
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    if abs(lat) > 90 or abs(lon) > 180:
        return None
    return (lat, lon)


def _degrees_minutes(value, width):
    # Work in hundredths of a minute so that rounding carries into degrees
    degrees, rest = divmod(round(abs(value) * 6000), 6000)
    return '{:0{}d}{:02d}.{:02d}'.format(
        degrees, width, rest // 100, rest % 100)


def format_latitude(lat):
    return _degrees_minutes(lat, 2) + ('S' if lat < 0 else 'N')


def format_longitude(lon):
    return _degrees_minutes(lon, 3) + ('W' if lon < 0 else 'E')


def format_position(position, symbol, comment=''):
    """
    Return the APRS payload reporting a position, without a timestamp, from
    a station that is able to receive messages.
    """
    lat, lon = position
    return '={}{}{}{}{}'.format(
        format_latitude(lat), symbol[0], format_longitude(lon), symbol[1],
        comment)


def _position_from_report(line):
    """
    Return (position, finished) for one line from gpsd. finished is True if
    the line shows that there is no point in waiting for a position.
    """
    try:
        report = json.loads(line.decode('utf-8', 'replace'))
    except ValueError:
        return (None, False)
    if not isinstance(report, dict):
        return (None, False)
    kind = report.get('class')
    if kind == 'DEVICES' and not report.get('devices'):
        return (None, True)
    # A mode of 2 or 3 means a 2D or 3D fix
    if kind == 'TPV' and report.get('mode') in (2, 3):
        return (parse_position(report.get('lat'), report.get('lon')), False)
    return (None, False)


def gps_position(host=GPSD_HOST, port=GPSD_PORT, timeout=GPSD_TIMEOUT):
    """
    Return the current position from gpsd, or None if there is no gpsd, it has
    no GPS device, or it does not report a fix within timeout seconds.
    """
    deadline = time.monotonic() + timeout
    try:
        with socket.create_connection((host, port), timeout) as sock:
            sock.sendall(b'?WATCH={"enable":true,"json":true};\n')
            pending = b''
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                sock.settimeout(remaining)
                data = sock.recv(4096)
                if not data:
                    return None
                *lines, pending = (pending + data).split(b'\n')
                for line in lines:
                    position, finished = _position_from_report(line)
                    if position or finished:
                        return position
    except OSError:
        return None
