"""Check a saved time span without invoking systemd."""

import os
import sys

MAXIMUM = 18446744073709551615
UNITS = {
    'usec': 1, 'us': 1, chr(0x03BC) + 's': 1,
    'msec': 1000, 'ms': 1000,
    'seconds': 1000000, 'second': 1000000, 'sec': 1000000, 's': 1000000,
    'minutes': 60000000, 'minute': 60000000, 'min': 60000000, 'm': 60000000,
    'hours': 3600000000, 'hour': 3600000000, 'hr': 3600000000, 'h': 3600000000,
    'days': 86400000000, 'day': 86400000000, 'd': 86400000000,
    'weeks': 604800000000, 'week': 604800000000, 'w': 604800000000,
    'months': 2629800000000, 'month': 2629800000000, 'M': 2629800000000,
    'years': 31557600000000, 'year': 31557600000000, 'y': 31557600000000,
}
SPELLINGS = sorted(UNITS, key=len, reverse=True)
ALLOWED = '0123456789 acdehikmnorstuwyM' + chr(0x03BC)


def read_saved(path):
    """Read at most 257 bytes from a regular, non-symlink file."""
    info = os.lstat(path)
    if (info.st_mode & 0o170000) != 0o100000:
        return 'unreadable'
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(path, flags)
    try:
        if (os.fstat(fd).st_mode & 0o170000) != 0o100000:
            return 'unreadable'
        data = b''
        while len(data) < 257:
            chunk = os.read(fd, 257 - len(data))
            if not chunk:
                break
            data += chunk
        return data
    finally:
        os.close(fd)


def parse(data):
    if len(data) > 256:
        return 'too-big'
    if b'\x00' in data:
        return 'unreadable'
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return 'unreadable'
    if text.endswith('\n'):
        text = text[:-1]
    if not text:
        return 'empty'
    if any(char not in ALLOWED for char in text):
        return 'bad-char'

    def number(token):
        if len(token) > 20 or (len(token) > 1 and token[0] == '0'):
            return None
        return int(token)

    if all('0' <= char <= '9' for char in text):
        value = number(text)
        if value is None:
            return 'bad-number'
        total = value * 1000000
        return total if total <= MAXIMUM else 'overflow'

    pos = 0
    total = 0
    while pos < len(text):
        start = pos
        while pos < len(text) and '0' <= text[pos] <= '9':
            pos += 1
        if pos == start:
            return 'bad-shape'
        value = number(text[start:pos])
        if value is None:
            return 'bad-number'
        # A trailing space is a shape error even if the preceding unit is bad.
        if text[-1] == ' ':
            return 'bad-shape'
        while pos < len(text) and text[pos] == ' ':
            pos += 1
        if pos == len(text) or '0' <= text[pos] <= '9':
            return 'bad-shape'
        unit = next ( (spelling for spelling in SPELLINGS if text.startswith(spelling, pos)), None)
        if unit is None:
            return 'bad-unit'
        pos += len(unit)
        if pos < len(text) and text[pos] != ' ' and not ('0' <= text[pos] <= '9'):
            return 'bad-shape'
        total += value * UNITS[unit]
        if total > MAXIMUM:
            return 'overflow'
        while pos < len(text) and text[pos] == ' ':
            pos += 1
    return total


def main(argv=None, read_saved=read_saved):
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) != 1 or argv[0].startswith('-') or '\n' in argv[0]:
        print('usage: systemd-time-span-check FILE', file=sys.stderr)
        return 2
    try:
        data = read_saved(argv[0])
    except OSError:
        data = 'unreadable'
    result = data if data == 'unreadable' else parse(data)
    if isinstance(result, int):
        print('usec ' + str(result))
        return 0
    print('error ' + result)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
