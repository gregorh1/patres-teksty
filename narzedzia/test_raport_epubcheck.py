"""Tests of raport_epubcheck.py: python3 -m unittest discover -s narzedzia"""
import json
import tempfile
import unittest
from pathlib import Path

import raport_epubcheck as r


def report(*messages, errors: int = 0) -> dict:
    return {'checker': {'nFatal': 0, 'nError': errors, 'nWarning': 0},
            'messages': list(messages)}


def message(severity: str, code: str, *lines: int) -> dict:
    return {'ID': code, 'severity': severity, 'message': 'Opis.',
            'locations': [{'path': 'EPUB/nav.xhtml', 'line': line,
                           'column': 1, 'context': 'nav.xhtml#toc'}
                          for line in lines or (5,)]}


class Summary(unittest.TestCase):
    def test_clean_reports_pass(self):
        table, annotations, failed = r.summarize(
            {'a': report(), 'b': report()}, [])
        self.assertFalse(failed)
        self.assertEqual(annotations, [])
        self.assertIn('Pliki EPUB: 2, bez raportu: 0, błędy: 0, '
                      'ostrzeżenia: 0.', table)

    def test_each_kind_is_annotated_once(self):
        reports = {
            'a': report(message('ERROR', 'RSC-011', 5, 9), errors=2),
            'b': report(message('ERROR', 'RSC-011'),
                        message('WARNING', 'OPF-053'), errors=1)}
        table, annotations, failed = r.summarize(reports, [])
        self.assertTrue(failed)
        self.assertEqual(annotations, [
            '::error title=EPUBCheck RSC-011::3 razy w 2 plikach, np. '
            'a.epub EPUB/nav.xhtml:5: Opis. (nav.xhtml#toc)',
            '::warning title=EPUBCheck OPF-053::1 raz w 1 pliku, np. '
            'b.epub EPUB/nav.xhtml:5: Opis. (nav.xhtml#toc)'])
        self.assertIn('| ERROR | RSC-011 | 3 | 2 | a.epub EPUB/nav.xhtml:5: '
                      'Opis. (nav.xhtml#toc) |', table)

    def test_counted_errors_fail_without_messages(self):
        self.assertTrue(r.summarize({'a': report(errors=1)}, [])[2])

    def test_missing_report_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / 'epub').mkdir()
            (base / 'raporty').mkdir()
            for name in ('a', 'b', 'c'):
                (base / 'epub' / f'{name}.epub').write_bytes(b'')
            (base / 'raporty' / 'a.json').write_text(json.dumps(report()),
                                                     'utf-8')
            (base / 'raporty' / 'b.json').write_text('{"messages": [',
                                                     'utf-8')
            reports, missing = r.read_reports(base / 'raporty', base / 'epub')
        self.assertEqual(list(reports), ['a'])
        self.assertEqual(missing, ['b', 'c'])
        table, annotations, failed = r.summarize(reports, missing)
        self.assertTrue(failed)
        self.assertEqual(annotations, ['::error title=EPUBCheck::Pliki EPUB '
                                       'bez raportu: 2, np. b.epub'])

    def test_annotation_text_is_escaped(self):
        self.assertEqual(r.command_data('50%\r\nx'), '50%25%0D%0Ax')


if __name__ == '__main__':
    unittest.main()
