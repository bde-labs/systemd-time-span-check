Check one saved systemd time span and print its microsecond total.

[![Checks](https://github.com/bde-labs/systemd-time-span-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/systemd-time-span-check/actions/workflows/checks.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)
![MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

```sh
uvx --from git+https://github.com/bde-labs/systemd-time-span-check systemd-time-span-check samples/clean.txt
pipx install git+https://github.com/bde-labs/systemd-time-span-check
python3 -B -m systemd_time_span_check samples/clean.txt
```

The clean sample prints:

```text
usec 9000000000
```

## What it checks

The tool reads one saved span and prints its total in microseconds, or a single error code. It accepts whole numbers with supported units from microseconds through years, or a bare number of seconds. It checks input size and unsigned 64-bit totals.

## Scope and non-goals

The tool does not accept `ns` or `nsec`, parse timestamps or calendar lines, fold case, or call systemd. It works offline.

## Contributing

Issues, fixtures, and pull requests are welcome. Run `bash check` before submitting changes.
