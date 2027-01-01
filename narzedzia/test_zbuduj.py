"""Tests of zbuduj.py: python3 -m unittest discover -s narzedzia"""
import json
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import zbuduj as z

XHTML = '{http://www.w3.org/1999/xhtml}'
OPF = {'opf': 'http://www.idpf.org/2007/opf'}


def sample_text() -> dict:
    return {
        'id': 'proba', 'title': 'Próba', 'titleOriginal': 'Probatio',
        'author': 'Św. Autor', 'authorOriginal': 'Auctor', 'era': 'IV w.',
        'yearWritten': 'ok. 380', 'category': 'patrystyka', 'language': 'pl',
        'translator': 'Claude (Opus)', 'translationYear': '2026',
        'source': 'Wydanie & spółka', 'license': 'CC BY-SA 4.0',
        'colophon': 'Wersja 1.2, 5 października 2026. Przekład z greki '
                    '(wyd. X) w ramach projektu Patres.',
        'description': 'Opis *dzieła*.',
        'chapters': [
            {'title': 'Wstęp tłumacza', 'intro': True, 'content': 'Wstęp.'},
            {'title': 'Rozdział 1', 'group': 'Księga 1',
             'content': '{1} Pierwszy[^1] akapit[^1].\n\n'
                        '{2} Wers drugi[^2] *',
             'notes': [{'n': 1, 'lemma': 'Pierwszy',
                        'text': 'Przypis *pierwszy*.'},
                       {'n': 2, 'lemma': 'drugi', 'text': 'Drugi.'}]},
            {'title': 'Rozdział 2', 'group': 'Księga 1',
             'content': '{3,pr} Trzeci & ostatni, 1 < 2.'},
        ],
    }


def sample_entry(text: dict) -> dict:
    raw = json.dumps(text, ensure_ascii=False).encode('utf-8')
    listed = {'id': 'proba', 'era': 'IV w.', 'status': 'partial',
              'structureLabel': '2 rozdziały'}
    return z.index_entry(listed, text, raw, {'Św. Autor': 'autor'})


class InlineMarkup(unittest.TestCase):
    def test_section_labels(self):
        self.assertEqual(z.section_label('12'), '12')
        self.assertEqual(z.section_label('1,10'), '1,10')
        self.assertEqual(z.section_label('2,8,16'), '2,8,16')
        self.assertEqual(z.section_label('28_29'), '28–29')
        self.assertEqual(z.section_label('pr'), 'pr.')
        self.assertEqual(z.section_label('3,pr'), '3 pr.')
        self.assertEqual(z.section_label('praef,1'), 'praef. 1')

    def test_segments(self):
        self.assertEqual(z.parse_inline('{5} Ojcze *nasz*[^2]'), [
            z.Section('5'), z.Run('Ojcze '), z.Run('nasz', italic=True),
            z.NoteRef(2)])

    def test_unmatched_star_stays(self):
        self.assertEqual(z.plain('a *b* c * d'), 'a b c * d')
        self.assertEqual(z.plain('a **b** c ** d'), 'a b c ** d')

    def test_plain_text(self):
        self.assertEqual(z.plain('{1} Wers drugi[^2].'), 'Wers drugi.')


class Markdown(unittest.TestCase):
    def test_line_starts_are_escaped(self):
        self.assertEqual(z.md_paragraph('2. Osoby te'), '2\\. Osoby te')
        self.assertEqual(z.md_paragraph('12) a'), '12\\) a')
        self.assertEqual(z.md_paragraph('- a'), '\\- a')
        self.assertEqual(z.md_paragraph('# a'), '\\# a')
        self.assertEqual(z.md_paragraph('> a'), '\\> a')
        self.assertEqual(z.md_paragraph('a - b'), 'a\\\n\\- b')

    def test_special_characters_are_escaped(self):
        self.assertEqual(z.md_text('a_b [c] <d> $e | f'),
                         'a\\_b \\[c\\] \\<d> \\$e \\| f')
        self.assertEqual(z.md_text('&amp; & x'), '&amp;amp; & x')

    def test_emphasis(self):
        self.assertEqual(z.md_inline('a *b c* d'), 'a *b c* d')
        self.assertEqual(z.md_inline('a **b** d'), 'a **b** d')
        self.assertEqual(z.md_inline('*a *b'), '*a* b')
        self.assertEqual(z.md_inline('*a *b *c'), '*a* b \\*c')

    def test_emphasis_that_asterisks_would_break(self):
        self.assertEqual(z.md_inline('*„Słowo”*a'), '<i>„Słowo”</i>a')
        self.assertEqual(z.md_inline('x*„Słowo”* a'), 'x<i>„Słowo”</i> a')

    def test_emphasis_next_to_emphasis(self):
        self.assertEqual(z.md_inline('*virgo*, jakby *virago*', bold=True),
                         '<b><i>virgo</i></b>**, jakby** ***virago***')
        self.assertEqual(z.md_inline('*a*{5} b'), '<i>a</i>**5** b')

    def test_numbers_and_references(self):
        self.assertEqual(z.md_inline('{3,pr} x'), '**3 pr.** x')
        self.assertEqual(z.md_inline('a[^2] b'), 'a<sup>2</sup> b')

    def test_text(self):
        text = sample_text()
        md = z.text_markdown(sample_entry(text), text)
        self.assertIn('## Wstęp tłumacza\n', md)
        self.assertIn('## Księga 1\n\n### Rozdział 1\n', md)
        self.assertIn('**1** Pierwszy<sup>1</sup> akapit<sup>1</sup>.', md)
        self.assertIn('**2** Wers\\\ndrugi<sup>2</sup> \\*', md)
        self.assertIn('<sup>1</sup> **Pierwszy** – Przypis *pierwszy*.', md)
        self.assertIn('Trzeci & ostatni, 1 \\< 2.', md)
        self.assertIn('- **Wersja:** 1.2, 5 października 2026', md)


class Index(unittest.TestCase):
    def test_entry(self):
        entry = sample_entry(sample_text())
        self.assertEqual(entry['version'], '1.2')
        self.assertEqual(entry['date'], '2026-10-05')
        self.assertEqual(entry['translatedFrom'], 'grc')
        self.assertEqual(entry['authorId'], 'autor')
        self.assertEqual(entry['chaptersCount'], 3)
        # Wstęp. | Pierwszy akapit. | Wers drugi * | Trzeci ostatni 1 2
        self.assertEqual(entry['words'], 9)
        self.assertEqual(entry['files']['epub'],
                         z.PAGES + '/epub/proba.epub')
        self.assertEqual(entry['files']['md'], z.RAW + '/teksty/proba.md')

    def test_polish_original_names_its_edition(self):
        text = sample_text()
        text.update(translator=None, translationYear=None,
                    license=z.PUBLIC_DOMAIN,
                    colophon='Wersja 1.0, 23 grudnia 2026. Polski oryginał.')
        entry = sample_entry(text)
        self.assertEqual(entry['version'], '1.0')
        self.assertIsNone(entry['translatedFrom'])
        entry['id'] = min(z.SCANNED)
        md = z.text_markdown(entry, text)
        self.assertIn('- **Wydanie:** Wydanie & spółka', md)
        self.assertNotIn('Przekład:', md)

    def test_translation_needs_version_and_language(self):
        text = sample_text()
        text['colophon'] = 'Przekład z greki.'
        with self.assertRaises(SystemExit):
            sample_entry(text)


class Order(unittest.TestCase):
    def test_centuries(self):
        self.assertEqual(z.century('IV–V w.'), 4)
        self.assertEqual(z.century('IX w.'), 9)
        self.assertEqual(z.century('XII w.'), 12)
        self.assertEqual(z.century('XX w.'), 20)
        self.assertEqual(z.roman(9), 'IX')
        self.assertEqual(z.roman(16), 'XVI')

    def test_polish_order_without_honorifics(self):
        texts = [{'era': 'IV w.', 'author': a, 'title': 't'}
                 for a in ('Św. Łukasz', 'Lucjan', 'Św. Ambroży', 'Żywot')]
        self.assertEqual([e['author'] for e in z.ordered(texts)],
                         ['Św. Ambroży', 'Lucjan', 'Św. Łukasz', 'Żywot'])

    def test_plural(self):
        words = [z.plural(n, 'tekst', 'teksty', 'tekstów')
                 for n in (1, 3, 5, 12, 22, 201, 204)]
        self.assertEqual(words, ['1 tekst', '3 teksty', '5 tekstów',
                                 '12 tekstów', '22 teksty', '201 tekstów',
                                 '204 teksty'])


class Readme(unittest.TestCase):
    def test_template_fills(self):
        texts = [
            {'id': 'a', 'author': 'A', 'era': 'I w.', 'license': z.CC_BY_SA,
             'translatedFrom': 'grc', 'words': 4_000_000},
            {'id': 'b', 'author': 'B', 'era': 'XVI w.',
             'license': z.PUBLIC_DOMAIN, 'translatedFrom': None,
             'words': 3_900_000},
            {'id': 'c', 'author': 'Pius XI', 'era': 'XX w.',
             'license': z.CC_BY_SA, 'translatedFrom': 'la', 'words': 1000},
        ]
        text = z.readme({'texts': texts})
        self.assertNotIn('$', text)
        self.assertIn('3 teksty, razem około 7,9 miliona słów', text)
        self.assertIn('3 autorów od I do XX wieku', text)
        self.assertIn('2 teksty to nowe przekłady: 1 dzieło przełożono '
                      'z łaciny i 1 z greki', text)

    def test_languages(self):
        def works(*codes):
            return [{'translatedFrom': code} for code in codes]
        self.assertEqual(z.by_language(works('grc', 'grc')),
                         '2 dzieła przełożono z greki')
        self.assertEqual(
            z.by_language(works('de', 'la', 'it', 'grc', 'la', 'grc')),
            '2 dzieła przełożono z łaciny, 2 z greki, 1 z włoskiego '
            'i 1 z niemieckiego')
        self.assertEqual(z.by_language(works('fro')),
                         '1 dzieło przełożono ze starofrancuskiego')

    def test_language_of_a_colophon(self):
        def code(colophon):
            return z.LANGUAGES[z.TRANSLATED_FROM.search(colophon).group(1)]
        self.assertEqual(code('Wersja 1.0. Przekład z łaciny (wyd. A)'), 'la')
        self.assertEqual(code('Przekład ze starofrancuskiego (wyd. A)'),
                         'fro')
        self.assertEqual(code('Przekład z gruzińskiego przekładu zaginionego '
                              'greckiego oryginału (wyd. A)'), 'oge')


class Release(unittest.TestCase):
    def test_notes(self):
        a = {'id': 'a', 'author': 'A', 'title': 'Ta', 'era': 'IV w.',
             'sha256': '1', 'words': 1000, 'structureLabel': '3 księgi'}
        b = dict(a, id='b', title='Tb', sha256='2')
        c = dict(a, id='c', title='Tc', sha256='3')
        d = dict(a, id='d', title='Td', sha256='4',
                 structureLabel='księga 1 z 3')
        f = dict(d, id='f', title='Tf', sha256='5')
        new = {'updated': '2026-11-20', 'contentVersion': 'x',
               'texts': [dict(a), dict(b, sha256='9', words=1010), c,
                         dict(d, sha256='8', words=3000,
                              structureLabel='3 księgi'),
                         dict(f, sha256='7', words=3000,
                              structureLabel=None)]}
        notes = z.release_notes(new, {'texts': [a, b, d, f]})
        self.assertIn('Nowe teksty:\n\n- A, *Tc*\n\n', notes)
        self.assertIn('Uzupełnione teksty:\n\n- A, *Td*: 3 księgi\n'
                      '- A, *Tf*\n\n', notes)
        self.assertIn('Poprawione teksty:\n\n- A, *Tb*\n\n', notes)
        self.assertNotIn('Usunięte', notes)
        self.assertIn('Pierwsza wersja', z.release_notes(new, None))
        self.assertEqual(z.tag(new), 'v2026.11.20-x')
        self.assertEqual(z.title(new), 'Teksty z 20 listopada 2026')


class Epub(unittest.TestCase):
    def setUp(self):
        text = sample_text()
        self.files = dict(z.epub_files(sample_entry(text), text,
                                       '2026-11-20'))
        self.pages = {name[len('EPUB/'):]: ElementTree.fromstring(
            content.encode('utf-8'))
            for name, content in self.files.items()
            if name.endswith('.xhtml')}

    def test_package_lists_every_file_in_reading_order(self):
        opf = ElementTree.fromstring(
            self.files['EPUB/content.opf'].encode('utf-8'))
        items = {i.get('id'): i.get('href')
                 for i in opf.iterfind('.//opf:item', OPF)}
        self.assertEqual({'EPUB/' + h for h in items.values()},
                         set(self.files) - {'META-INF/container.xml',
                                            'EPUB/content.opf'})
        spine = [items[r.get('idref')]
                 for r in opf.iterfind('.//opf:itemref', OPF)]
        self.assertEqual(spine, ['tytul.xhtml', 'r001.xhtml', 'r002.xhtml',
                                 'r003.xhtml'])
        ElementTree.fromstring(self.files['EPUB/toc.ncx'].encode('utf-8'))

    def test_links_reach_their_targets(self):
        opf = ElementTree.fromstring(
            self.files['EPUB/content.opf'].encode('utf-8'))
        items = {i.get('id'): i.get('href')
                 for i in opf.iterfind('.//opf:item', OPF)}
        spine = {items[r.get('idref')]
                 for r in opf.iterfind('.//opf:itemref', OPF)}
        ids = {}
        for name, root in self.pages.items():
            found = [e.get('id') for e in root.iter() if e.get('id')]
            self.assertEqual(len(found), len(set(found)), name)
            ids[name] = set(found)
        for name, root in self.pages.items():
            for a in root.iter(XHTML + 'a'):
                href = a.get('href')
                if href.startswith('https://'):
                    continue
                path, _, fragment = href.partition('#')
                target = path or name
                self.assertIn(target, ids, href)
                if path:
                    # EPUBCheck RSC-011: only documents of the spine.
                    self.assertIn(target, spine, f'{name}: {href}')
                if fragment:
                    self.assertIn(fragment, ids[target], href)

    def test_repeated_reference_has_its_own_anchor(self):
        chapter = self.files['EPUB/r002.xhtml']
        self.assertIn('id="o2-1"', chapter)
        self.assertIn('id="o2-1-2"', chapter)
        self.assertIn('<aside epub:type="footnote" id="p2-1">', chapter)

    def test_landmarks_start_after_the_introduction(self):
        self.assertIn('epub:type="bodymatter" href="r002.xhtml"',
                      self.files['EPUB/nav.xhtml'])

    def test_mimetype_comes_first_uncompressed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'proba.epub'
            z.write_epub(path, [('EPUB/a.css', 'x')], (2026, 11, 20, 0, 0, 0))
            with zipfile.ZipFile(path) as archive:
                first = archive.infolist()[0]
                self.assertEqual(first.filename, 'mimetype')
                self.assertEqual(first.compress_type, zipfile.ZIP_STORED)
                self.assertEqual(archive.read('mimetype'),
                                 b'application/epub+zip')


class Html(unittest.TestCase):
    def test_links_reach_their_targets(self):
        text = sample_text()
        page = z.text_html(sample_entry(text), text)
        ids = re.findall(r' id="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)))
        for target in re.findall(r' href="#([^"]+)"', page):
            self.assertIn(target, ids)
        self.assertIn('<a href="#g2">Księga 1</a>', page)
        self.assertIn('1 &lt; 2', page)

    def test_every_page_leads_to_the_app(self):
        text = sample_text()
        entry = sample_entry(text)
        for page in (z.text_html(entry, text),
                     z.landing_page({'texts': [entry]})):
            self.assertIn('href="https://play.google.com/store/apps/details'
                          '?id=eu.devgreg.patres&amp;utm_source=', page)
            self.assertIn(f'href="{z.APP_STORE}"', page)
        # Readers of an EPUB may be offline and keep the file for years.
        for content in dict(z.epub_files(entry, text, '2026-11-20')).values():
            self.assertNotIn('play.google.com', content)


class SearchEngines(unittest.TestCase):
    def describe(self, **changes) -> str:
        text = sample_text()
        text.update({k: v for k, v in changes.items() if k in text})
        entry = dict(sample_entry(text), **changes)
        return z.search_description(entry, text)

    def test_description_names_the_scope(self):
        self.assertEqual(self.describe(),
                         'Próba po polsku, za darmo, w przekładzie AI '
                         'z greki: 2 rozdziały. Opis dzieła.')
        # A complete text may still be a part of the work: what has survived.
        self.assertIn('z greki: 10 zachowanych ksiąg z 20. Opis',
                      self.describe(status='complete',
                                    structureLabel='10 zachowanych ksiąg z 20'))

    def test_description_without_a_scope_to_name(self):
        self.assertIn('z greki. Opis', self.describe(structureLabel=None))
        self.assertIn('z greki. Opis', self.describe(
            title='Kazanie o jałmużnie', structureLabel='Kazanie'))

    def test_page_title_of_a_translation(self):
        text = sample_text()
        self.assertEqual(z.page_title(text),
                         f"Próba po polsku - {text['author']}")
        self.assertIn(f'<title>{z.page_title(text)}</title>',
                      z.text_html(sample_entry(text), text))
        text['translator'] = None
        self.assertEqual(z.page_title(text), f"Próba - {text['author']}")

    def test_quotation_marks_close_a_title(self):
        def title(**changes) -> str:
            return z.in_polish(dict(sample_text(), **changes))

        self.assertEqual(title(title='O modlitwie'),
                         '„O modlitwie” po polsku')
        self.assertEqual(title(title='Kto czyta?'), '„Kto czyta?” po polsku')
        self.assertEqual(title(title='Objawienia'), 'Objawienia po polsku')
        for text_id in z.QUOTED_TITLES:
            self.assertEqual(title(id=text_id), '„Próba” po polsku')
        self.assertTrue(self.describe(title='O modlitwie').startswith(
            '„O modlitwie” po polsku, za darmo'))

    def test_quoted_titles_are_those_of_our_texts(self):
        texts = z.load(z.API / 'teksty.json')['texts']
        self.assertLessEqual(z.QUOTED_TITLES, {e['id'] for e in texts})

    def test_description_of_a_text_that_is_not_our_translation(self):
        self.assertEqual(self.describe(license='public_domain'),
                         'Próba, tekst za darmo: 2 rozdziały. Opis dzieła.')

    def test_long_description_ends_after_a_word(self):
        self.assertEqual(z.shortened('Ala ma kota', 11), 'Ala ma kota')
        self.assertEqual(z.shortened('Ala ma, kota', 11), 'Ala ma...')
        self.assertEqual(z.shortened('Ala ma. Kot nie', 14), 'Ala ma. Kot...')
        for limit in range(8, 40):
            cut = z.shortened('Jeden dwa, trzy. Cztery pięć; sześć siedem osiem',
                              limit)
            self.assertLessEqual(len(cut), limit)
            self.assertRegex(cut, r'\w\.\.\.$')

    def test_description_is_escaped_in_the_page(self):
        text = sample_text()
        text['description'] = 'Mowa "o <chlebie>" & winie.'
        page = z.text_html(sample_entry(text), text)
        self.assertIn('2 rozdziały. Mowa &quot;o &lt;chlebie&gt;&quot; &amp; '
                      'winie.">', page)
        self.assertEqual(page.count('<meta name="description"'), 1)

    def test_only_the_landing_page_has_the_owner_tag(self):
        text = sample_text()
        entry = sample_entry(text)
        head = z.landing_page({'texts': [entry]}).split('</head>')[0]
        self.assertEqual(head.count('<meta name="google-site-verification" '
                                    f'content="{z.GOOGLE_VERIFICATION}">'), 1)
        self.assertNotIn('google-site-verification', z.text_html(entry, text))

    def test_sitemap_lists_every_page(self):
        entry = sample_entry(sample_text())
        root = ElementTree.fromstring(
            z.sitemap({'texts': [entry]}).encode('utf-8'))
        space = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
        self.assertEqual(root.tag, space + 'urlset')
        self.assertEqual([e.text for e in root.iter(space + 'loc')],
                         [z.PAGES + '/', z.PAGES + '/html/proba.html'])


if __name__ == '__main__':
    unittest.main()
