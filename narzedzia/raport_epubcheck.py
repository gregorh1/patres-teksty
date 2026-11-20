#!/usr/bin/env python3
"""Sums up the JSON reports of EPUBCheck for the workflow.

    python3 narzedzia/raport_epubcheck.py RAPORTY KATALOG_EPUB

RAPORTY holds <id>.json from `java -jar epubcheck.jar <id>.epub --json
<id>.json` and <id>.log, its console output, for each <id>.epub in
KATALOG_EPUB. The script prints each kind of message once, with how often and
in how many files it occurs and one example, then every error; it writes the
table to the job summary ($GITHUB_STEP_SUMMARY) and adds one annotation per
kind (::error, ::warning), which the public API of a workflow run lists, while
the run's log needs a sign-in. It fails on any fatal error or error and when
an EPUB has no readable report.

Standard library only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ORDER = ['FATAL', 'ERROR', 'WARNING', 'USAGE', 'INFO']
FAILING = {'FATAL', 'ERROR'}
COMMANDS = {'FATAL': 'error', 'ERROR': 'error', 'WARNING': 'warning'}
# GitHub keeps at most 10 error and 10 warning annotations of a step.
ANNOTATIONS = 10
DETAILS = 300


def read_reports(folder: Path, epubs: Path) -> tuple[dict, list[str]]:
    """The report of each EPUB by its id, and the ids without one."""
    reports, missing = {}, []
    for epub in sorted(epubs.glob('*.epub')):
        try:
            reports[epub.stem] = json.loads(
                (folder / f'{epub.stem}.json').read_text('utf-8'))
        except (OSError, ValueError):
            missing.append(epub.stem)
    return reports, missing


def where(name: str, message: dict, location: dict) -> str:
    place = location.get('path') or ''
    if location.get('line') not in (None, -1):
        place += f":{location['line']}"
    out = f'{name}.epub {place}'.rstrip()
    out += f": {message.get('message') or ''}".rstrip()
    if location.get('context'):
        out += f" ({location['context']})"
    return out


def messages(reports: dict):
    """(id, severity, code, message, its locations) of every message."""
    for name, report in sorted(reports.items()):
        for message in report.get('messages') or []:
            severity = str(message.get('severity') or '').upper()
            code = message.get('ID') or message.get('id') or '?'
            yield name, severity, code, message, (message.get('locations')
                                                  or [{}])


def kinds_of(reports: dict) -> list[dict]:
    """One entry per severity and code, the most severe and most frequent
    first."""
    kinds: dict[tuple, dict] = {}
    for name, severity, code, message, locations in messages(reports):
        kind = kinds.setdefault((severity, code), {
            'severity': severity, 'code': code, 'count': 0, 'files': set(),
            'example': where(name, message, locations[0])})
        kind['count'] += len(locations)
        kind['files'].add(name)

    def rank(kind: dict) -> tuple:
        level = (ORDER.index(kind['severity']) if kind['severity'] in ORDER
                 else len(ORDER))
        return level, -kind['count'], kind['code']
    return sorted(kinds.values(), key=rank)


def command_data(text: str) -> str:
    return (text.replace('%', '%25').replace('\r', '%0D')
            .replace('\n', '%0A'))


def times(count: int, files: int) -> str:
    return (f"{count} {'raz' if count == 1 else 'razy'} "
            f"w {files} {'pliku' if files == 1 else 'plikach'}")


def summarize(reports: dict, missing: list[str]) \
        -> tuple[list[str], list[str], bool]:
    """The summary table (Markdown), the annotations and whether the check
    failed."""
    kinds = kinds_of(reports)
    counted = sum(int((report.get('checker') or {}).get(key) or 0)
                  for report in reports.values()
                  for key in ('nFatal', 'nError'))
    failed = (bool(missing) or counted > 0
              or any(kind['severity'] in FAILING for kind in kinds))
    errors = sum(kind['count'] for kind in kinds
                 if kind['severity'] in FAILING)
    warnings = sum(kind['count'] for kind in kinds
                   if kind['severity'] == 'WARNING')
    table = ['### EPUBCheck', '',
             f'Pliki EPUB: {len(reports) + len(missing)}, bez raportu: '
             f'{len(missing)}, błędy: {errors}, ostrzeżenia: {warnings}.', '']
    if missing:
        table += ['Bez raportu: ' + ', '.join(missing[:20])
                  + (' i inne.' if len(missing) > 20 else '.'), '']
    if kinds:
        table += ['| Waga | Kod | Wystąpienia | Pliki | Przykład |',
                  '| --- | --- | --- | --- | --- |']
        table += [f"| {kind['severity']} | {kind['code']} | {kind['count']} "
                  f"| {len(kind['files'])} "
                  f"| {kind['example'].replace('|', '/')} |"
                  for kind in kinds]
    annotations = []
    if missing:
        annotations.append(
            f'::error title=EPUBCheck::Pliki EPUB bez raportu: '
            f'{len(missing)}, np. {missing[0]}.epub')
    errors_left = ANNOTATIONS - len(annotations)
    for command, limit in (('error', errors_left), ('warning', ANNOTATIONS)):
        chosen = [kind for kind in kinds
                  if COMMANDS.get(kind['severity']) == command][:limit]
        annotations += [
            f"::{command} title=EPUBCheck {kind['code']}::"
            + command_data(f"{times(kind['count'], len(kind['files']))}, "
                           f"np. {kind['example']}")
            for kind in chosen]
    return table, annotations, failed


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.split('\n\n')[1])
        return 2
    folder, epubs = Path(argv[1]), Path(argv[2])
    reports, missing = read_reports(folder, epubs)
    table, annotations, failed = summarize(reports, missing)
    print('\n'.join(table))
    for name in missing[:3]:
        log = folder / f'{name}.log'
        if log.exists():
            print(f'\nKoniec {log.name}:')
            print('\n'.join(log.read_text('utf-8', 'replace')
                            .splitlines()[-20:]))
    details = [where(name, message, location)
               for name, severity, code, message, locations
               in messages(reports) if severity in FAILING
               for location in locations]
    if details:
        print(f'\nBłędy ({len(details)}):')
        print('\n'.join(details[:DETAILS]))
    for line in annotations:
        print(line)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as out:
            out.write('\n'.join(table) + '\n')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
