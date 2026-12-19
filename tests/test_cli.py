import contextlib
import io
import os
import subprocess
import sys
import unittest
from unittest import mock

from systemd_time_span_check import cli
from tests.tree import scan_tree


class SpanTests(unittest.TestCase):
    def result(self, value, expected):
        self.assertEqual(cli.parse(value.encode('utf-8')), expected, repr(value))

    def test_examples_and_spaces(self):
        for value, expected in {
            '2h 30min': 9000000000, '2 h': 7200000000, '2hours': 7200000000,
            '48hr': 172800000000, '1y 12month': 63115200000000,
            '55s500ms': 55500000, '300ms20s 5day': 432020300000,
            '2': 2000000, '0': 0, '0s': 0, '0h 0m': 0,
            '1h 2h': 10800000000, '30min 2h': 9000000000,
            '2h30min': 9000000000, '2h  30min': 9000000000,
            '2  h': 7200000000, '2m': 120000000, '2M': 5259600000000,
        }.items():
            with self.subTest(value=value):
                self.result(value, expected)

    def test_every_unit(self):
        groups = {
            1: ['usec', 'us', chr(0x03BC) + 's'], 1000: ['msec', 'ms'],
            1000000: ['seconds', 'second', 'sec', 's'],
            60000000: ['minutes', 'minute', 'min', 'm'],
            3600000000: ['hours', 'hour', 'hr', 'h'],
            86400000000: ['days', 'day', 'd'],
            604800000000: ['weeks', 'week', 'w'],
            2629800000000: ['months', 'month', 'M'],
            31557600000000: ['years', 'year', 'y'],
        }
        for scale, units in groups.items():
            for unit in units:
                with self.subTest(unit=unit):
                    self.result('1' + unit, scale)

    def test_invalid_input(self):
        cases = {
            'empty': ['', '\n'],
            'bad-char': ['2s\n\n', '2s\r\n', '\r', '+1s', '-1s', '1.5s',
                         '1' + chr(0x00B5) + 's', '2H', 'infinity', '2h\t30min',
                         '2h' + chr(0x00A0) + '30min', '2h' + chr(11),
                         chr(0x0661) + 's', '2s' + chr(0x2028)],
            'bad-unit': ['1ns', '1nsec', '1' + chr(0x03BC), '1k', '18446744073709551616ns'],
            'bad-shape': ['k', '2h 3', '2 3h', '2h3', ' 2s', '2s ', '   ', 'h',
                          '1' + chr(0x03BC) + 'sec', '18446744073709551616 ',
                          '18446744073709551616ns '],
            'bad-number': ['00', '01s', '01ns', '1' + '0' * 20 + 'us', '1' + '0' * 20 + 'ns'],
        }
        for expected, values in cases.items():
            for value in values:
                with self.subTest(value=value):
                    self.result(value, expected)

    def test_overflow(self):
        for value, expected in {
            '584542y': 18446742619200000000, '584543y': 'overflow',
            '584542y1454509s551615us': 18446744073709551615,
            '584542y1454510s': 'overflow', '18446744073709551615us': 18446744073709551615,
            '18446744073709551616us': 'overflow', '18446744073709': 18446744073709000000,
            '18446744073710': 'overflow', '18446744073709551616': 'overflow',
        }.items():
            with self.subTest(value=value):
                self.result(value, expected)

    def test_bytes_precedence(self):
        for data, expected in [(b'2s\x00', 'unreadable'), (b'\xff', 'unreadable'),
                               (b'A' * 257, 'too-big'), (b'A' * 256 + b'\x00', 'too-big'),
                               (b'A' * 256 + b'\xff', 'too-big'), (b'A' * 256, 'bad-char'),
                               (b'2s' + b'A' * 255, 'too-big')]:
            with self.subTest(data=data[:3], length=len(data)):
                self.assertEqual(cli.parse(data), expected)

    def invoke(self, args, reader):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = cli.main(args, reader)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_usage(self):
        for args in [[], ['a', 'b'], ['--nope'], ['-'], ['-h'], ['--help'], ['-h', 'a'], ['x\ny']]:
            reader = mock.Mock()
            self.assertEqual(self.invoke(args, reader), (2, '', 'usage: systemd-time-span-check FILE\n'))
            reader.assert_not_called()

    def test_reader_and_no_echo(self):
        reader = mock.Mock(side_effect=OSError())
        self.assertEqual(self.invoke(['file'], reader), (1, 'error unreadable\n', ''))
        for data, expected in [('unreadable', 'unreadable'), (b'ZZZZQQQQ', 'bad-char')]:
            self.assertEqual(self.invoke(['file'], lambda path: data), (1, 'error ' + expected + '\n', ''))

    def test_real_reader(self):
        self.assertEqual(self.invoke(['samples/clean.txt'], cli.read_saved), (0, 'usec 9000000000\n', ''))
        self.assertEqual(self.invoke(['samples/failing.txt'], cli.read_saved), (1, 'error bad-shape\n', ''))
        self.assertEqual(self.invoke([os.path.dirname(__file__)], cli.read_saved), (1, 'error unreadable\n', ''))
        self.assertEqual(self.invoke(['missing-file'], cli.read_saved), (1, 'error unreadable\n', ''))
        with mock.patch.object(cli.os, 'lstat', return_value=mock.Mock(st_mode=0o120777)), mock.patch.object(cli.os, 'open') as opened:
            self.assertEqual(self.invoke(['file'], cli.read_saved), (1, 'error unreadable\n', ''))
            opened.assert_not_called()
        with mock.patch.object(cli.os, 'lstat', return_value=mock.Mock(st_mode=0o100644)), mock.patch.object(cli.os, 'open', return_value=5), mock.patch.object(cli.os, 'fstat', return_value=mock.Mock(st_mode=0o100644)), mock.patch.object(cli.os, 'read', side_effect=IsADirectoryError(21, 'directory')), mock.patch.object(cli.os, 'close'):
            self.assertEqual(self.invoke(['file'], cli.read_saved), (1, 'error unreadable\n', ''))

    def test_samples_and_module(self):
        for path, data in [('samples/clean.txt', b'2h 30min\n'), ('samples/failing.txt', b'2h 3\n')]:
            with open(path, 'rb') as sample:
                self.assertEqual(sample.read(), data)
        for module in ['systemd_time_span_check', 'systemd_time_span_check.cli']:
            result = subprocess.run([sys.executable, '-B', '-m', module, 'samples/clean.txt'], capture_output=True)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b'usec 9000000000\n', b''))
        for columns in ['20', '80']:
            env = {'COLUMNS': columns}
            result = subprocess.run([sys.executable, '-B', '-m', 'systemd_time_span_check'], capture_output=True, env=env)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (2, b'', b'usage: systemd-time-span-check FILE\n'))

    def test_project_files(self):
        with open('pyproject.toml', encoding='utf-8') as source:
            metadata = source.read()
        for value in ['name = "systemd-time-span-check"', 'version = "0.1.0"',
                      'requires-python = ">=3.9"', 'license = "MIT"', 'dependencies = []',
                      'Check one saved systemd time span and print its microsecond total.',
                      '"systemd", "timespan", "duration", "microseconds", "offline", "checker"',
                      'systemd_time_span_check.cli:main',
                      'https://github.com/bde-labs/systemd-time-span-check/issues',
                      'packages = ["systemd_time_span_check"]']:
            self.assertIn(value, metadata)
        with open('README.md', encoding='utf-8') as source:
            readme = source.read()
        self.assertTrue(readme.startswith('Check one saved systemd time span and print its microsecond total.'))
        for value in ['actions/workflows/checks.yml/badge.svg', 'Python 3.9+', 'Zero dependencies', 'MIT',
                      'uvx --from git+https://github.com/bde-labs/systemd-time-span-check',
                      'pipx install git+https://github.com/bde-labs/systemd-time-span-check',
                      'python3 -B -m systemd_time_span_check', 'usec 9000000000',
                      'What it checks', 'Scope and non-goals', 'Contributing']:
            self.assertIn(value, readme)
        with open('check', encoding='utf-8') as source:
            check = source.read()
        self.assertIn('python3 -B', check)
        self.assertIn('unittest discover', check)
        self.assertNotIn('mktemp', check)
        for name in ['__init__.py', '__main__.py', 'cli.py']:
            with open(os.path.join('systemd_time_span_check', name), encoding='utf-8') as source:
                package = source.read()
            for forbidden in ['argparse', 'urllib', 'ipaddress', 'socket', 'pathlib', 'subprocess']:
                self.assertNotIn(forbidden, package)

    def test_tree(self):
        self.assertIsNone(scan_tree('.'))
        # Mock a small tree so checks need no temporary directory.
        nodes = {'root': 'dir', 'root/.git': 'dir', 'root/.git/ignored': 'file'}
        def islink(path):
            return nodes.get(path) == 'link'
        def isdir(path):
            return nodes.get(path) == 'dir'
        def listdir(path):
            prefix = path + '/'
            return [name[len(prefix):] for name in nodes if name.startswith(prefix) and '/' not in name[len(prefix):]]
        with mock.patch('tests.tree.os.path.islink', side_effect=islink), mock.patch('tests.tree.os.path.isdir', side_effect=isdir), mock.patch('tests.tree.os.listdir', side_effect=listdir), mock.patch('builtins.open', mock.mock_open(read_data=b'\x00')):
            self.assertIsNone(scan_tree('root'))
            nodes['root/.git'] = 'file'
            self.assertIsNone(scan_tree('root'))
            nodes['root/.git'] = 'link'
            self.assertEqual(scan_tree('root'), 'symlink: .git')
            del nodes['root/.git']
            nodes['root/samples'] = 'dir'
            nodes['root/samples/clean.txt'] = 'link'
            self.assertEqual(scan_tree('root'), 'symlink: samples/clean.txt')
            nodes['root/samples/clean.txt'] = 'file'
            self.assertEqual(scan_tree('root'), 'nul: samples/clean.txt')
            del nodes['root/samples/clean.txt']
            nodes['root/__pycache__'] = 'dir'
            self.assertEqual(scan_tree('root'), 'pycache: __pycache__')
        nodes = {'root': 'dir', 'root/file': 'file'}
        with mock.patch('tests.tree.os.path.islink', side_effect=islink), mock.patch('tests.tree.os.path.isdir', side_effect=isdir), mock.patch('tests.tree.os.listdir', side_effect=listdir), mock.patch('builtins.open', mock.mock_open(read_data=b'\xff')):
            self.assertEqual(scan_tree('root'), 'utf8: file')


if __name__ == '__main__':
    unittest.main()
