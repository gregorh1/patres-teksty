#!/usr/bin/env python3
"""Builds the files of this repository and of its site from the texts of the
Patres app.

    python3 narzedzia/zbuduj.py --aplikacja ../patres/assets
        takes the texts and their authors from the app into api/v1, then
        writes the files below
    python3 narzedzia/zbuduj.py
        writes teksty/<id>.md, SPIS.md and README.md from api/v1
    python3 narzedzia/zbuduj.py --sprawdz
        checks that those files and api/v1 agree, writes nothing
    python3 narzedzia/zbuduj.py --wydanie KATALOG
        writes the site into KATALOG/strona (index.html, sitemap.xml,
        api/v1, each text as EPUB and HTML) and the zip archives of
        a release into KATALOG/archiwa
    python3 narzedzia/zbuduj.py --tag | --tytul | --notatki [LISTA]
        the tag, title and notes of a release; the notes name the texts
        added, completed, corrected or removed since LISTA, the previous
        teksty.json

Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import string
import sys
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / 'api' / 'v1'
GITHUB = 'https://github.com/gregorh1/patres-teksty'
PAGES = 'https://gregorh1.github.io/patres-teksty'
# The repository's files themselves. GitHub's page of a Markdown file formats
# it only up to about 500 KB and leaves out the text of the largest files.
RAW = 'https://raw.githubusercontent.com/gregorh1/patres-teksty/main'
ARCHIVES = GITHUB + '/releases/latest/download'
# The app in the stores. Play Console counts who came to its listing by the
# utm_source and utm_campaign of the link; without the country Apple opens
# the American store, in English.
GOOGLE_PLAY = ('https://play.google.com/store/apps/details'
               '?id=eu.devgreg.patres&utm_source=patres-teksty'
               '&utm_campaign=strona')
APP_STORE = 'https://apps.apple.com/pl/app/id6822321510?l=pl'
# By this tag on the landing page Google Search Console knows the owner of
# the site. It has to stay there: Google looks for it again from time to time.
GOOGLE_VERIFICATION = '8hMejOSmP6mtVsDNDBbk1TH9E3oJTbr7N3z6EXUlNhc'
LICENSE_DEED = 'https://creativecommons.org/licenses/by-sa/4.0/deed.pl'
CC_BY_SA = 'CC BY-SA 4.0'
PUBLIC_DOMAIN = 'public_domain'
# The texts from Wikisource, which README.szablon.md describes by name.
WIKISOURCE = {'bogurodzica', 'chryzostom-mysli', 'skarga-kazania-sejmowe'}
# The texts written in Polish that we read off scans of old editions, which
# README.szablon.md describes by name too.
SCANNED = {'beyzym-listy', 'bilczewski-listy-pasterskie',
           'felinski-konferencje', 'pelczar-zycie-duchowne'}
MONTHS = ('stycznia', 'lutego', 'marca', 'kwietnia', 'maja', 'czerwca',
          'lipca', 'sierpnia', 'września', 'października', 'listopada',
          'grudnia')
# The languages a colophon names ("Przekład z łaciny") and their codes, in
# the order of the README's list. For a work translated from an old
# translation it is the language of that translation ("Przekład
# z gruzińskiego przekładu zaginionego greckiego oryginału").
LANGUAGES = {'z łaciny': 'la', 'z greki': 'grc', 'z włoskiego': 'it',
             'z francuskiego': 'fr', 'z hiszpańskiego': 'es',
             'z angielskiego': 'en', 'z niemieckiego': 'de',
             'ze starofrancuskiego': 'fro', 'z syryjskiego': 'syc',
             'z gruzińskiego': 'oge', 'z cerkiewnosłowiańskiego': 'cu'}
ARCHIVE_FORMATS = ('epub', 'html', 'md', 'json')


# --- Inline markup, as lib/models/inline_markup.dart in the app reads it ---

LINE = ' '
TOKEN = re.compile(r'\[\^(\d+)\]|\{([0-9a-z]+(?:[,_][0-9a-z]+)*)\} ?|\*\*|\*')
WORD = re.compile(r'[a-z]+')


@dataclass(frozen=True)
class Run:
    """Text in one style; may contain LINE, a line break inside a verse."""
    text: str
    italic: bool = False
    bold: bool = False


@dataclass(frozen=True)
class Section:
    label: str


@dataclass(frozen=True)
class NoteRef:
    n: int


def section_label(raw: str) -> str:
    """A section number as the app shows it: "28_29" as 28–29, a word as an
    abbreviation set off by a space: "3,pr" as "3 pr.", "pr,1" as "pr. 1"."""
    parts = raw.replace('_', '–').split(',')
    out = []
    for i, part in enumerate(parts):
        word = WORD.fullmatch(part) is not None
        if i:
            out.append(' ' if word or WORD.fullmatch(parts[i - 1]) else ',')
        out.append(part + '.' if word else part)
    return ''.join(out)


def parse_inline(markup: str) -> list:
    """Runs, section numbers and note references; an unmatched * or **
    stays as it is."""
    matches = list(TOKEN.finditer(markup))
    literal = set()
    for marker in ('**', '*'):
        toggles = [m.start() for m in matches if m.group(0) == marker]
        if len(toggles) % 2:
            literal.add(toggles[-1])
    segments: list = []
    buffer: list[str] = []
    italic = bold = False
    position = 0

    def flush():
        text = ''.join(buffer)
        if text:
            segments.append(Run(text, italic, bold))
        buffer.clear()

    for m in matches:
        buffer.append(markup[position:m.start()])
        position = m.end()
        token = m.group(0)
        if token in ('*', '**') and m.start() in literal:
            buffer.append(token)
        elif m.group(1) is not None:
            flush()
            segments.append(NoteRef(int(m.group(1))))
        elif m.group(2) is not None:
            flush()
            segments.append(Section(section_label(m.group(2))))
        elif token == '**':
            flush()
            bold = not bold
        else:
            flush()
            italic = not italic
    buffer.append(markup[position:])
    flush()
    return segments


def plain(markup: str) -> str:
    """The text without markup, section numbers and note references."""
    return ''.join(s.text for s in parse_inline(markup)
                   if isinstance(s, Run)).replace(LINE, ' ')


def paragraphs(content: str) -> list[str]:
    return [p for p in content.split('\n') if p.strip()]


WORDS = re.compile(r"\w+(?:[-'’]\w+)*")


def count_words(text: dict) -> int:
    """Words of the chapters, the translator's introduction included, the
    notes left out."""
    return sum(len(WORDS.findall(plain(p)))
               for chapter in text['chapters']
               for p in paragraphs(chapter['content']))


# --- Markdown ---

MD_ESCAPE = re.compile(r'([\\`*_\[\]<~$|])')
MD_ENTITY = re.compile(r'&(?=#?[0-9A-Za-z]+;)')
MD_TAGS = {'*': ('<i>', '</i>'), '**': ('<b>', '</b>'),
           '***': ('<b><i>', '</i></b>')}


def md_text(text: str) -> str:
    return MD_ENTITY.sub('&amp;', MD_ESCAPE.sub(r'\\\1', text))


def _punct(ch: str) -> bool:
    return ch != '' and (ch in string.punctuation
                         or unicodedata.category(ch).startswith('P'))


def _space(ch: str) -> bool:
    return ch == '' or ch.isspace()


def md_flanks(before: str, inner: str, after: str) -> bool:
    """Whether * around inner opens and closes emphasis in CommonMark, given
    the characters before and after the delimiters ('' at an edge)."""
    first, last = inner[0], inner[-1]
    opens = not _punct(first) or _space(before) or _punct(before)
    closes = not _punct(last) or _space(after) or _punct(after)
    return opens and closes


EDGES = re.compile(r'(\s*)(.*?)(\s*)', re.S)


def md_inline(markup: str, bold: bool = False) -> str:
    """Markdown of a paragraph; emphasis that * would not open or close
    there is written as <i> or <b>. LINE stays in the result."""
    pieces: list = []
    for s in parse_inline(markup):
        if isinstance(s, Run):
            text = md_text(s.text)
            strong = s.bold or bold
            lead, inner, trail = EDGES.fullmatch(text).groups()
            if not (s.italic or strong) or not inner:
                pieces.append(text)
            else:
                delim = '***' if s.italic and strong else (
                    '**' if strong else '*')
                pieces.append((lead, inner, trail, delim))
        elif isinstance(s, Section):
            pieces.append(f'**{md_text(s.label)}** ')
        else:
            pieces.append(f'<sup>{s.n}</sup>')

    out: list[str] = []
    last = ''
    for i, piece in enumerate(pieces):
        if isinstance(piece, tuple):
            lead, inner, trail, delim = piece
            after = trail[:1]
            if not after and i + 1 < len(pieces):
                following = pieces[i + 1]
                after = (following[0][:1] or '*') if isinstance(
                    following, tuple) else following[:1]
            # Asterisks right next to other asterisks make one run of them.
            touches = ((not lead and last == '*')
                       or (not trail and after == '*'))
            if not touches and md_flanks((lead or last)[-1:], inner, after):
                piece = f'{lead}{delim}{inner}{delim}{trail}'
            else:
                start, end = MD_TAGS[delim]
                piece = f'{lead}{start}{inner}{end}{trail}'
        out.append(piece)
        last = piece[-1:] or last
    return ''.join(out)


LIST_ITEM = re.compile(r'(\d{1,9})(?=[.)](\s|$))')


def md_line_start(line: str) -> str:
    """Escapes what would start a list, heading, quote or rule."""
    line = line.lstrip()
    m = LIST_ITEM.match(line)
    if m:
        return line[:m.end()] + '\\' + line[m.end():]
    if line[:1] in ('#', '>', '+', '-', '='):
        return '\\' + line
    return line


def md_paragraph(markup: str, bold: bool = False) -> str:
    lines = md_inline(markup, bold).split(LINE)
    return '\\\n'.join(md_line_start(line) for line in lines)


# --- Facts of a text, shared by every format ---

def polish_date(iso: str) -> str:
    year, month, day = iso.split('-')
    return f'{int(day)} {MONTHS[int(month) - 1]} {year}'


def facts(entry: dict, text: dict) -> list[tuple[str, str | None]]:
    """(label, value) pairs; the license has the value None."""
    out = []
    author, original = text['author'], text.get('authorOriginal')
    if original and original not in (author, 'Anonymus'):
        author = f'{author} ({original})'
    out.append(('Autor', author))
    if text.get('yearWritten'):
        out.append(('Czas powstania', text['yearWritten']))
    out.append(('Epoka', entry['era']))
    if text.get('translator'):
        translation = text['translator']
        if text.get('translationYear'):
            translation += f", {text['translationYear']}"
        out.append(('Przekład', translation))
    if text.get('source'):
        label = ('Podstawa przekładu' if entry['license'] == CC_BY_SA
                 else 'Wydanie' if entry['id'] in SCANNED else 'Źródło')
        out.append((label, text['source']))
    if entry.get('structureLabel'):
        out.append(('Zakres', entry['structureLabel']))
    if entry.get('version'):
        out.append(('Wersja',
                    f"{entry['version']}, {polish_date(entry['date'])}"))
    out.append(('Licencja', None))
    return out


def plain_description(text: dict) -> str:
    return ' '.join(plain(p) for p in
                    paragraphs(text.get('description') or ''))


def md_license(entry: dict) -> str:
    if entry['license'] == CC_BY_SA:
        return f'[{CC_BY_SA}]({LICENSE_DEED})'
    return 'domena publiczna'


def html_license(entry: dict) -> str:
    if entry['license'] == CC_BY_SA:
        return f'<a href="{LICENSE_DEED}">{CC_BY_SA}</a>'
    return 'domena publiczna'


def text_markdown(entry: dict, text: dict) -> str:
    out = [f"# {md_inline(text['title'])}", '']
    original = text.get('titleOriginal')
    if original and original != text['title']:
        out += [md_paragraph(f'*{original}*'), '']
    for label, value in facts(entry, text):
        value = md_license(entry) if value is None else md_text(value)
        out.append(f'- **{label}:** {value}')
    files = entry['files']
    out.append(f"- **Pliki:** [EPUB]({files['epub']}), "
               f"[HTML]({files['html']}), [JSON]({files['json']})")
    out.append('')
    for p in paragraphs(text.get('description') or ''):
        out += [md_paragraph(p), '']
    if text.get('colophon'):
        out += ['> ' + md_paragraph(text['colophon']), '']

    group = None
    for chapter in text['chapters']:
        current = chapter.get('group')
        if current and current != group:
            out += [f'## {md_inline(current)}', '']
        group = current
        level = '###' if current else '##'
        out += [f"{level} {md_inline(chapter['title'])}", '']
        for p in paragraphs(chapter['content']):
            out += [md_paragraph(p), '']
        notes = chapter.get('notes') or []
        if notes:
            out += ['**Przypisy**', '']
        for note in notes:
            line = f"<sup>{note['n']}</sup> "
            if note.get('lemma'):
                line += md_inline(note['lemma'], bold=True) + ' – '
            line += md_inline(note['text'])
            out += ['\\\n'.join(md_line_start(x) if i else x for i, x in
                                enumerate(line.split(LINE))), '']
    return '\n'.join(out).rstrip('\n') + '\n'


# --- Order of the list of texts ---

ROMAN = {'I': 1, 'V': 5, 'X': 10, 'L': 50}


def century(era: str) -> int:
    m = re.search(r'\b([IVXL]+)\b', era)
    if not m:
        return 99
    total, previous = 0, 0
    for ch in reversed(m.group(1)):
        value = ROMAN[ch]
        total += -value if value < previous else value
        previous = max(previous, value)
    return total


def roman(number: int) -> str:
    out = ''
    for value, letters in ((50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'),
                           (5, 'V'), (4, 'IV'), (1, 'I')):
        while number >= value:
            out += letters
            number -= value
    return out


ALPHABET = 'aąbcćdeęfghijklłmnńoóprsśtuvwxyzźż'
HONORIFIC = re.compile(r'^(Św\.|Bł\.)\s+')


def collate(name: str) -> list[int]:
    name = HONORIFIC.sub('', name).casefold()
    return [-1 if c == ' ' else ALPHABET.index(c) if c in ALPHABET
            else 100 + ord(c) for c in name]


def ordered(texts: list[dict]) -> list[dict]:
    return sorted(texts, key=lambda e: (century(e['era']),
                                        collate(e['author']),
                                        collate(e['title'])))


# --- Counts for the README and the notes ---

def plural(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return f'{n} {one}'
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f'{n} {few}'
    return f'{n} {many}'


def count(index: dict) -> str:
    return plural(len(index['texts']), 'tekst', 'teksty', 'tekstów')


def millions(words: int) -> str:
    return f'{words / 1_000_000:.1f}'.replace('.', ',')


def by_language(translations: list[dict]) -> str:
    """How many of the works come from each of LANGUAGES: "2 dzieła
    przełożono z łaciny, 2 z greki i 1 z włoskiego"."""
    parts = []
    for name, code in LANGUAGES.items():
        n = sum(e['translatedFrom'] == code for e in translations)
        if not n:
            continue
        works = f"{plural(n, 'dzieło', 'dzieła', 'dzieł')} przełożono"
        parts.append(f'{n if parts else works} {name}')
    if len(parts) < 2:
        return ''.join(parts)
    return f"{', '.join(parts[:-1])} i {parts[-1]}"


def readme(index: dict) -> str:
    texts = index['texts']
    ours = [e for e in texts if e['license'] == CC_BY_SA]
    centuries = sorted(century(e['era']) for e in texts)
    values = {
        'teksty': plural(len(texts), 'tekst', 'teksty', 'tekstów'),
        'slowa': millions(sum(e['words'] for e in texts)),
        'autorzy': plural(len({e['author'] for e in texts}),
                          'autora', 'autorów', 'autorów'),
        'od': roman(centuries[0]),
        'do': roman(centuries[-1]),
        'przeklady': plural(len(ours), 'tekst', 'teksty', 'tekstów'),
        'jezyki': by_language(ours),
        'n': str(len(texts)),
        'p': str(len(ours)),
        'GITHUB': GITHUB,
        'PAGES': PAGES,
        'RAW': RAW,
    }
    template = (ROOT / 'narzedzia' / 'README.szablon.md').read_text('utf-8')
    return string.Template(template).substitute(values)


def contents_markdown(index: dict) -> str:
    texts = ordered(index['texts'])
    out = ['# Spis tekstów', '',
           f"{plural(len(texts), 'tekst', 'teksty', 'tekstów')} w kolejności"
           ' wieków, w których powstały. Tytuł prowadzi do tekstu w formacie'
           ' Markdown. Pliki EPUB i HTML są na stronie'
           f' [{PAGES}/]({PAGES}/), a dane JSON w katalogu `api/v1/`.', '']
    current = None
    for e in texts:
        c = century(e['era'])
        if c != current:
            heading = f'{roman(c)} wiek' if c != 99 else 'Inne'
            out += ['', f'## {heading}', '',
                    '| Autor | Tytuł | Epoka | Zakres | Pliki |',
                    '| --- | --- | --- | --- | --- |']
            current = c
        files = e['files']
        scope = e.get('structureLabel') or ''
        out.append(
            f"| {md_text(e['author'])} "
            f"| [{md_text(e['title'])}](teksty/{e['id']}.md) "
            f"| {md_text(e['era'])} | {md_text(scope)} "
            f"| [EPUB]({files['epub']}), [HTML]({files['html']}), "
            f"[JSON](api/v1/teksty/{e['id']}.json) |")
    return '\n'.join(out) + '\n'


# --- HTML and EPUB ---

def esc(text: str) -> str:
    return html.escape(text, quote=True)


def html_inline(markup: str, ref=None, bold: bool = False) -> str:
    out = []
    for s in parse_inline(markup):
        if isinstance(s, Run):
            t = html.escape(s.text, quote=False).replace(LINE, '<br/>')
            if s.italic:
                t = f'<i>{t}</i>'
            if s.bold or bold:
                t = f'<b>{t}</b>'
            out.append(t)
        elif isinstance(s, Section):
            out.append(f'<span class="nr">{esc(s.label)}</span> ')
        else:
            out.append(ref(s.n) if ref else f'<sup>{s.n}</sup>')
    return ''.join(out)


def chapter_parts(chapter: dict, number: int, epub: bool):
    """The paragraphs and notes of a chapter; a reference links to its note
    and the note back to its first reference."""
    notes = chapter.get('notes') or []
    numbers = [note['n'] for note in notes]
    if len(set(numbers)) != len(numbers):
        raise SystemExit(f'rozdział {number}: powtórzony numer przypisu')
    seen: dict[int, int] = {}

    def ref(n: int) -> str:
        if n not in numbers:
            return f'<sup>{n}</sup>'
        seen[n] = seen.get(n, 0) + 1
        anchor = f'o{number}-{n}' + (f'-{seen[n]}' if seen[n] > 1 else '')
        kind = ' epub:type="noteref"' if epub else ''
        return (f'<sup><a{kind} id="{anchor}" href="#p{number}-{n}">'
                f'{n}</a></sup>')

    body = [f'<p>{html_inline(p, ref)}</p>'
            for p in paragraphs(chapter['content'])]
    out = []
    for note in notes:
        n = note['n']
        mark = f'<a href="#o{number}-{n}">{n}</a>' if n in seen else str(n)
        text = f'<span class="nrp">{mark}</span> '
        if note.get('lemma'):
            text += html_inline(note['lemma'], bold=True) + ' – '
        text += html_inline(note['text'])
        if epub:
            out.append(f'<aside epub:type="footnote" id="p{number}-{n}">'
                       f'<p>{text}</p></aside>')
        else:
            out.append(f'<p class="przypis" id="p{number}-{n}">{text}</p>')
    return body, out


def toc_tree(chapters: list[dict]) -> list:
    """[label, chapter index, children]; a group links to its first
    chapter."""
    tree: list = []
    node = previous = None
    for i, chapter in enumerate(chapters):
        group = chapter.get('group')
        if group:
            if group != previous:
                node = [group, i, []]
                tree.append(node)
            node[2].append([chapter['title'], i, []])
        else:
            tree.append([chapter['title'], i, []])
        previous = group
    return tree


def title_block(entry: dict, text: dict, heading: str) -> list[str]:
    out = [f'<{heading} class="tytul">{html_inline(text["title"])}'
           f'</{heading}>']
    original = text.get('titleOriginal')
    if original and original != text['title']:
        out.append(f'<p class="oryginal">{html_inline(original)}</p>')
    out.append(f'<p class="autor">{esc(text["author"])}</p>')
    rows = ''.join(
        f'<dt>{esc(label)}</dt><dd>'
        f'{html_license(entry) if value is None else esc(value)}</dd>'
        for label, value in facts(entry, text))
    out.append(f'<dl class="metryczka">{rows}</dl>')
    for p in paragraphs(text.get('description') or ''):
        out.append(f'<p class="opis">{html_inline(p)}</p>')
    if text.get('colophon'):
        out.append(f'<p class="kolofon">{html_inline(text["colophon"])}</p>')
    return out


HTML_CSS = """
:root {
  color-scheme: light dark;
  --tlo: #fbf7f0; --tekst: #2a211b; --slabszy: #6f6257;
  --akcent: #7b2230; --linia: #ddd0bf; --wyroznienie: #f3e6c8;
}
@media (prefers-color-scheme: dark) {
  :root {
    --tlo: #191512; --tekst: #e8dfd3; --slabszy: #a99c8d;
    --akcent: #e3a3ab; --linia: #3d342c; --wyroznienie: #3a2f22;
  }
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0 auto; max-width: 40rem; padding: 2rem 1rem 4rem;
  background: var(--tlo); color: var(--tekst);
  font: 1.125rem/1.65 "Iowan Old Style", "Palatino Linotype", Palatino,
    "Book Antiqua", Georgia, serif;
  overflow-wrap: break-word;
}
h1, h2, h3 { line-height: 1.25; font-weight: 600; }
h1 { font-size: 2rem; margin: 0 0 .3em; }
h2 { font-size: 1.45rem; margin: 2.5em 0 .8em; }
h3 { font-size: 1.2rem; margin: 2em 0 .8em; }
p { margin: 0 0 .8em; }
a { color: var(--akcent); }
.oryginal { font-style: italic; color: var(--slabszy); margin: 0 0 .3em; }
.autor { margin: 0 0 1em; }
dl.metryczka {
  display: grid; grid-template-columns: max-content 1fr; gap: .25em 1em;
  margin: 1.5em 0; font-size: .95rem;
}
dl.metryczka dt { color: var(--slabszy); }
dl.metryczka dd { margin: 0; }
.kolofon {
  font-size: .95rem; color: var(--slabszy);
  border-left: 2px solid var(--linia); padding-left: 1em;
}
.aplikacja {
  margin: 1.5em 0; padding: .8em 0; font-size: .95rem;
  border: solid var(--linia); border-width: 1px 0;
}
nav.spis ol { padding-left: 1.3em; }
nav.spis li { margin: .15em 0; }
.nr { color: var(--akcent); font-weight: 700; font-size: .8em; }
sup { line-height: 0; }
sup a { text-decoration: none; font-weight: 600; }
.przypisy {
  margin-top: 2em; padding-top: .8em; border-top: 1px solid var(--linia);
  font-size: .92rem; color: var(--slabszy);
}
.przypisy-tytul {
  font-variant: small-caps; letter-spacing: .08em; color: var(--akcent);
}
.nrp a { text-decoration: none; font-weight: 700; }
.przypis:target, sup a:target { background: var(--wyroznienie); }
ul.teksty { list-style: none; padding: 0; }
ul.teksty li { padding: .8em 0; border-bottom: 1px solid var(--linia); }
ul.teksty p { margin: 0 0 .2em; }
.tytul-tekstu { font-weight: 600; }
.opis-tekstu, .pliki { font-size: .92rem; color: var(--slabszy); }
footer {
  margin-top: 4em; padding-top: 1em; border-top: 1px solid var(--linia);
  font-size: .9rem; color: var(--slabszy);
}
@media (max-width: 30rem) {
  dl.metryczka { grid-template-columns: 1fr; gap: 0; }
  dl.metryczka dd { margin-bottom: .5em; }
}
@media print {
  :root {
    --tlo: #fff; --tekst: #000; --slabszy: #333; --akcent: #000;
    --linia: #999;
  }
  body { max-width: none; padding: 0; font-size: 11pt; }
  nav.spis { break-after: page; }
  .aplikacja { display: none; }
  a { text-decoration: none; }
}
"""


def html_page(title: str, description: str, body: str, head: str = '') -> str:
    return ('<!doctype html>\n<html lang="pl">\n<head>\n'
            '<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, '
            'initial-scale=1">\n'
            f'<title>{esc(title)}</title>\n'
            f'<meta name="description" content="{esc(description)}">\n'
            f'{head}<style>{HTML_CSS}</style>\n'
            f'</head>\n<body>\n{body}\n</body>\n</html>\n')


def shortened(text: str, limit: int = 300) -> str:
    """The text cut after a whole word, with "..." for the rest."""
    if len(text) <= limit:
        return text
    return text[:limit - 2].rsplit(' ', 1)[0].rstrip(' .,;:–(„') + '...'


# These titles start with a noun, but "po polsku" would still read as a part
# of them: "Wspomnienia spisane przez sekretarkę po polsku".
QUOTED_TITLES = {
    'de-chaugy-wspomnienia-o-joannie-de-chantal',
    'jan-bosko-maraviglie-maria-ausiliatrice',
    'jan-chryzostom-jakie-zony-nalezy-brac',
    'montfort-traite-vraie-devotion',
    'ogeriusz-z-lucedio-sermones-de-sermone-domini-in-cena',
    'orygenes-homilie-o-ksiedze-jeremiasza-lacinskie',
    'pius-x-divino-afflatu',
    'pseudo-chryzostom-homilia-6-o-modlitwie',
    'roza-z-limy-pisma',
}


def in_polish(text: dict) -> str:
    """The title with the words by which people look for a translation.
    Quotation marks close the title where those words would change what it
    says: "O modlitwie po polsku" is about praying in Polish."""
    title = plain(text['title'])
    if (title.startswith(('O ', 'Do ', 'Na ', 'W ', 'Przeciw ', 'Przeciwko '))
            or title[-1] in '?!' or text['id'] in QUOTED_TITLES):
        title = f'„{title}”'
    return f'{title} po polsku'


def page_title(text: dict) -> str:
    # A text without a translator was written in Polish.
    title = in_polish(text) if text['translator'] else plain(text['title'])
    return f"{title} - {text['author']}"


def search_description(entry: dict, text: dict) -> str:
    """What a search engine may show under the title of a text's page: who
    translated it and how much of it is here, then what it is. The scope is
    the one the page names, since a work marked as complete may still be
    only what has survived of it, or one of its books."""
    title = plain(text['title'])
    if entry['license'] == CC_BY_SA:
        language = next(name for name, code in LANGUAGES.items()
                        if code == entry['translatedFrom'])
        lead = f'{in_polish(text)}, za darmo, w przekładzie AI {language}'
    else:
        lead = f'{title}, tekst za darmo'
    scope = entry['structureLabel'] or ''
    # "Kazanie" says nothing new after the title "Kazanie o jałmużnie".
    if scope.casefold() not in title.casefold():
        lead += f': {scope}'
    return shortened(f'{lead}. {plain_description(text)}'.strip())


def app_note() -> str:
    return ('<p class="aplikacja">Bezpłatna aplikacja Patres z pismami Ojców '
            'Kościoła działa bez internetu i nie wymaga konta. Jest w '
            f'<a href="{esc(GOOGLE_PLAY)}">Google Play</a> na telefony '
            f'z Androidem i w <a href="{esc(APP_STORE)}">App Store</a> '
            "na iPhone'a.</p>")


def footer(entry: dict | None) -> str:
    license_text = ''
    if entry is not None and entry['license'] == CC_BY_SA:
        license_text = (f' Przekład jest dostępny na licencji '
                        f'{html_license(entry)}.')
    elif entry is not None:
        license_text = ' Tekst jest w domenie publicznej.'
    return (f'<footer><p>Projekt Patres: <a href="{PAGES}/">wszystkie '
            f'teksty</a> i <a href="{GITHUB}">repozytorium na GitHubie</a>.'
            f'{license_text}</p></footer>')


def text_html(entry: dict, text: dict) -> str:
    chapters = text['chapters']

    # Only a group has children; it links to its own heading.
    def items(nodes) -> str:
        return '<ol>' + ''.join(
            f'<li><a href="#{"g" if children else "r"}{i + 1}">'
            f'{html_inline(label)}</a>'
            f'{items(children) if children else ""}</li>'
            for label, i, children in nodes) + '</ol>'

    out = ['<header>', *title_block(entry, text, 'h1'), app_note(),
           '</header>',
           f'<nav class="spis"><h2>Spis treści</h2>'
           f'{items(toc_tree(chapters))}</nav>', '<main>']
    group = None
    for i, chapter in enumerate(chapters, 1):
        current = chapter.get('group')
        if current and current != group:
            out.append(f'<h2 class="grupa" id="g{i}">'
                       f'{html_inline(current)}</h2>')
        group = current
        level = 'h3' if current else 'h2'
        body, notes = chapter_parts(chapter, i, epub=False)
        out.append(f'<section id="r{i}">')
        out.append(f'<{level}>{html_inline(chapter["title"])}</{level}>')
        out += body
        if notes:
            out.append('<div class="przypisy">'
                       '<p class="przypisy-tytul">Przypisy</p>')
            out += notes
            out.append('</div>')
        out.append('</section>')
    out += ['</main>', footer(entry)]
    return html_page(page_title(text),
                     search_description(entry, text), '\n'.join(out))


EPUB_CSS = """body { margin: 0 4%; line-height: 1.5; }
h1, h2 { text-align: center; line-height: 1.3; margin: 1.5em 0 1em; }
h1 { font-size: 1.5em; }
h1.grupa { margin-top: 3em; }
h1.tytul { font-size: 1.8em; margin-top: 3em; }
h2 { font-size: 1.25em; }
p { margin: 0 0 .6em; text-indent: 0; }
.oryginal, .autor { text-align: center; }
.oryginal { font-style: italic; }
dl.metryczka { margin: 2em 0; font-size: .9em; }
dl.metryczka dt { font-weight: bold; margin-top: .4em; }
dl.metryczka dd { margin: 0; }
.kolofon { font-size: .9em; font-style: italic; }
.nr { font-weight: bold; font-size: .8em; }
sup { font-size: .75em; line-height: 0; }
.przypisy { margin-top: 2em; border-top: 1px solid #999; padding-top: .5em;
  font-size: .85em; }
.przypisy p { margin: 0 0 .4em; }
.nrp { font-weight: bold; }
"""


def xhtml(title: str, body: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="pl" '
            'lang="pl">\n<head>\n<meta charset="utf-8"/>\n'
            f'<title>{esc(title)}</title>\n'
            '<link rel="stylesheet" type="text/css" href="tekst.css"/>\n'
            f'</head>\n<body>\n{body}\n</body>\n</html>\n')


def epub_files(entry: dict, text: dict, updated: str) -> list:
    """(name, content) of each file of the EPUB but mimetype, in order."""
    chapters = text['chapters']
    width = max(3, len(str(len(chapters))))
    names = [f'r{i:0{width}d}.xhtml' for i in range(1, len(chapters) + 1)]
    uid = 'urn:uuid:' + str(uuid.uuid5(uuid.NAMESPACE_URL,
                                       f"{GITHUB}/{entry['id']}"))
    title = plain(text['title'])
    files = [('META-INF/container.xml',
              '<?xml version="1.0" encoding="utf-8"?>\n'
              '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument'
              ':xmlns:container">\n<rootfiles>\n<rootfile full-path="EPUB/'
              'content.opf" media-type="application/oebps-package+xml"/>\n'
              '</rootfiles>\n</container>\n'),
             ('EPUB/tekst.css', EPUB_CSS)]

    files.append(('EPUB/tytul.xhtml', xhtml(title, (
        '<section epub:type="titlepage" class="strona-tytulowa">\n'
        + '\n'.join(title_block(entry, text, 'h1')) + '\n</section>'))))

    group = None
    for i, chapter in enumerate(chapters, 1):
        current = chapter.get('group')
        parts = []
        if current and current != group:
            parts.append(f'<h1 class="grupa">{html_inline(current)}</h1>')
        group = current
        parts.append(f'<h2>{html_inline(chapter["title"])}</h2>')
        body, notes = chapter_parts(chapter, i, epub=True)
        parts += body
        if notes:
            parts.append('<div class="przypisy">\n' + '\n'.join(notes)
                         + '\n</div>')
        kind = 'introduction' if chapter.get('intro') else 'chapter'
        files.append((f'EPUB/{names[i - 1]}', xhtml(
            plain(chapter['title']),
            f'<section epub:type="{kind}" id="r{i}">\n' + '\n'.join(parts)
            + '\n</section>')))

    tree = [['Strona tytułowa', 'tytul.xhtml', []]] + [
        [label, names[i], [[c, names[j], []] for c, j, _ in children]]
        for label, i, children in toc_tree(chapters)]

    def nav_items(nodes) -> str:
        return '<ol>' + ''.join(
            f'<li><a href="{href}">{html_inline(label)}</a>'
            f'{nav_items(children) if children else ""}</li>'
            for label, href, children in nodes) + '</ol>'

    body_start = next((names[i] for i, chapter in enumerate(chapters)
                       if not chapter.get('intro')), names[0])
    # A link may lead only to a document of the spine (EPUBCheck RSC-011),
    # and the spine leaves out nav.xhtml, so no landmark points to it.
    files.append(('EPUB/nav.xhtml', xhtml('Spis treści', (
        f'<nav epub:type="toc" id="toc"><h1>Spis treści</h1>'
        f'{nav_items(tree)}</nav>\n'
        '<nav epub:type="landmarks" id="landmarks" hidden="hidden">'
        '<h2>Punkty orientacyjne</h2><ol>'
        '<li><a epub:type="titlepage" href="tytul.xhtml">Strona tytułowa'
        f'</a></li><li><a epub:type="bodymatter" href="{body_start}">Tekst'
        '</a></li></ol></nav>'))))

    spine = ['tytul.xhtml'] + names
    order = {href: i for i, href in enumerate(spine, 1)}
    counter = iter(range(1, 1_000_000))

    def nav_points(nodes) -> str:
        return ''.join(
            f'<navPoint id="n{next(counter)}" playOrder="{order[href]}">'
            f'<navLabel><text>{esc(plain(label))}</text></navLabel>'
            f'<content src="{href}"/>{nav_points(children)}</navPoint>\n'
            for label, href, children in nodes)

    depth = 2 if any(children for _, _, children in tree) else 1
    files.append(('EPUB/toc.ncx', (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" '
        'xml:lang="pl">\n<head>\n'
        f'<meta name="dtb:uid" content="{uid}"/>\n'
        f'<meta name="dtb:depth" content="{depth}"/>\n'
        '<meta name="dtb:totalPageCount" content="0"/>\n'
        '<meta name="dtb:maxPageNumber" content="0"/>\n</head>\n'
        f'<docTitle><text>{esc(title)}</text></docTitle>\n'
        f'<navMap>\n{nav_points(tree)}</navMap>\n</ncx>\n')))

    modified = f"{entry.get('date') or updated}T00:00:00Z"
    meta = [f'<dc:identifier id="uid">{uid}</dc:identifier>',
            f'<dc:title>{esc(title)}</dc:title>',
            '<dc:language>pl</dc:language>',
            f'<dc:creator id="autor">{esc(text["author"])}</dc:creator>',
            '<meta refines="#autor" property="role" '
            'scheme="marc:relators">aut</meta>']
    if text.get('translator'):
        meta += [f'<dc:contributor id="tlumacz">{esc(text["translator"])}'
                 '</dc:contributor>',
                 '<meta refines="#tlumacz" property="role" '
                 'scheme="marc:relators">trl</meta>']
    rights = (f'{CC_BY_SA}, {LICENSE_DEED}' if entry['license'] == CC_BY_SA
              else 'Domena publiczna')
    meta += ['<dc:publisher>Patres</dc:publisher>',
             f'<dc:rights>{esc(rights)}</dc:rights>']
    if text.get('source'):
        meta.append(f'<dc:source>{esc(text["source"])}</dc:source>')
    description = plain_description(text)
    if description:
        meta.append(f'<dc:description>{esc(description)}</dc:description>')
    if entry.get('date'):
        meta.append(f"<dc:date>{entry['date']}</dc:date>")
    meta.append(f'<meta property="dcterms:modified">{modified}</meta>')
    items = ['<item id="nav" href="nav.xhtml" '
             'media-type="application/xhtml+xml" properties="nav"/>',
             '<item id="ncx" href="toc.ncx" '
             'media-type="application/x-dtbncx+xml"/>',
             '<item id="css" href="tekst.css" media-type="text/css"/>']
    items += [f'<item id="{href[:-6]}" href="{href}" '
              'media-type="application/xhtml+xml"/>' for href in spine]
    files.append(('EPUB/content.opf', (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
        'unique-identifier="uid" xml:lang="pl">\n'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        + '\n'.join(meta) + '\n</metadata>\n<manifest>\n'
        + '\n'.join(items) + '\n</manifest>\n<spine toc="ncx">\n'
        + '\n'.join(f'<itemref idref="{href[:-6]}"/>' for href in spine)
        + '\n</spine>\n</package>\n')))
    return files


def zip_time(iso: str) -> tuple:
    year, month, day = (int(x) for x in iso.split('-'))
    return (year, month, day, 0, 0, 0)


def write_epub(path: Path, files: list, when: tuple) -> None:
    with zipfile.ZipFile(path, 'w') as z:
        info = zipfile.ZipInfo('mimetype', date_time=when)
        info.compress_type = zipfile.ZIP_STORED
        z.writestr(info, 'application/epub+zip')
        for name, content in files:
            info = zipfile.ZipInfo(name, date_time=when)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, content.encode('utf-8'))


def check_xml(name: str, content: str) -> None:
    try:
        ElementTree.fromstring(content.encode('utf-8'))
    except ElementTree.ParseError as error:
        raise SystemExit(f'{name}: niepoprawny XML: {error}')


def landing_page(index: dict) -> str:
    texts = ordered(index['texts'])
    words = millions(sum(e['words'] for e in texts))
    ours = sum(e['license'] == CC_BY_SA for e in texts)
    archives = ', '.join(
        f'<a href="{ARCHIVES}/patres-teksty-{kind}.zip">{label}</a>'
        for kind, label in (('epub', 'EPUB'), ('html', 'HTML'),
                            ('md', 'Markdown'), ('json', 'JSON')))
    out = ['<header>', '<h1>Patres - teksty</h1>',
           '<p>Polskie przekłady pism Ojców Kościoła i dawnych pisarzy '
           'chrześcijańskich z aplikacji Patres: '
           f"{plural(len(texts), 'tekst', 'teksty', 'tekstów')}, razem "
           f'około {words} miliona słów. Model językowy Claude (Opus) firmy '
           f'Anthropic przełożył {ours} z nich, najwięcej z łaciny i z greki. '
           'Większość dzieł przełożył z języka oryginału, a część z dawnego '
           'przekładu. Tych przekładów nie czytał żaden specjalista. Trzy '
           'teksty pochodzą z Wikiźródeł, a cztery ze skanów dawnych polskich '
           'wydań. Te siedem tekstów jest w domenie publicznej.</p>',
           app_note(),
           '<p>Licencja, format plików i sposób podawania źródła są opisane '
           f'w <a href="{GITHUB}#readme">README repozytorium</a>.</p>',
           f'<p>Wszystkie teksty w jednym archiwum zip: {archives}.</p>',
           '</header>', '<main>']
    current = None
    for e in texts:
        c = century(e['era'])
        if c != current:
            if current is not None:
                out.append('</ul>')
            heading = f'{roman(c)} wiek' if c != 99 else 'Inne'
            out += [f'<h2>{heading}</h2>', '<ul class="teksty">']
            current = c
        files = e['files']
        details = ' · '.join(esc(x) for x in (e['author'], e['era'],
                                              e.get('structureLabel'))
                             if x)
        out.append(
            f'<li><p class="tytul-tekstu"><a href="html/{e["id"]}.html">'
            f'{esc(e["title"])}</a></p>'
            f'<p class="opis-tekstu">{details}</p>'
            f'<p class="pliki"><a href="epub/{e["id"]}.epub">EPUB</a> · '
            f'<a href="html/{e["id"]}.html">HTML</a> · '
            f'<a href="api/v1/teksty/{e["id"]}.json">JSON</a> · '
            f'<a href="{files["md"]}">Markdown</a></p></li>')
    out += ['</ul>', '</main>', footer(None)]
    description = ('Pisma Ojców Kościoła i dawnych pisarzy chrześcijańskich '
                   f'po polsku, za darmo: {count(index)} do czytania '
                   'w przeglądarce i do pobrania jako EPUB. '
                   f'{ours} z nich przełożył model AI Claude.')
    return html_page('Patres - teksty', description, '\n'.join(out),
                     '<meta name="google-site-verification" '
                     f'content="{GOOGLE_VERIFICATION}">\n')


def sitemap(index: dict) -> str:
    """The pages for search engines, without dates: the date of a text's
    version is often older than its last correction, and Google uses only
    dates that are exact."""
    pages = [f'{PAGES}/'] + [e['files']['html'] for e in index['texts']]
    urls = ''.join(f'<url><loc>{esc(page)}</loc></url>\n' for page in pages)
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f'{urls}</urlset>\n')


# --- Import from the app ---

VERSION = re.compile(r'Wersja (\d+(?:\.\d+)*), (\d{1,2}) (\w+) (\d{4})')
TRANSLATED_FROM = re.compile(r'Przekład (ze? \w+)')


def load(path: Path):
    return json.loads(path.read_text('utf-8'))


def dump(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + '\n'


def index_entry(listed: dict, text: dict, raw: bytes,
                mapping: dict) -> dict:
    text_id = listed['id']
    colophon = text.get('colophon') or ''
    version = date = translated_from = None
    m = VERSION.search(colophon)
    if m:
        version = m.group(1)
        month = MONTHS.index(m.group(3)) + 1
        date = f'{m.group(4)}-{month:02d}-{int(m.group(2)):02d}'
    m = TRANSLATED_FROM.search(colophon)
    if m:
        if m.group(1) not in LANGUAGES:
            raise SystemExit(f'{text_id}: nowy język źródła '
                             f'"{m.group(1)}": dopisz go do LANGUAGES '
                             'i do FORMAT.md')
        translated_from = LANGUAGES[m.group(1)]
    if text['license'] == CC_BY_SA and not (version and translated_from):
        raise SystemExit(f'{text_id}: metryczka bez wersji, daty '
                         'albo języka źródła')
    return {
        'id': text_id,
        'title': text['title'],
        'titleOriginal': text.get('titleOriginal'),
        'author': text['author'],
        'authorId': mapping.get(text['author']),
        'authorOriginal': text.get('authorOriginal'),
        # The manifest's era, which the app's library shows.
        'era': listed['era'],
        'yearWritten': text.get('yearWritten'),
        'category': text.get('category'),
        'translatedFrom': translated_from,
        'translator': text.get('translator'),
        'translationYear': text.get('translationYear'),
        'source': text.get('source'),
        'license': text['license'],
        'status': listed.get('status', 'complete'),
        'structureLabel': listed.get('structureLabel'),
        'structureLabelEn': listed.get('structureLabelEn'),
        'chaptersCount': len(text['chapters']),
        'version': version,
        'date': date,
        'words': count_words(text),
        'size': len(raw),
        'sha256': hashlib.sha256(raw).hexdigest(),
        'files': {
            'json': f'{PAGES}/api/v1/teksty/{text_id}.json',
            'md': f'{RAW}/teksty/{text_id}.md',
            'epub': f'{PAGES}/epub/{text_id}.epub',
            'html': f'{PAGES}/html/{text_id}.html',
        },
    }


def import_app(assets: Path) -> None:
    manifest = load(assets / 'texts' / 'manifest.json')
    authors = load(assets / 'authors.json')
    mapping = authors['authorMapping']
    target = API / 'teksty'
    target.mkdir(parents=True, exist_ok=True)
    entries = []
    for listed in manifest['texts']:
        raw = (assets / 'texts' / listed['file']).read_bytes()
        text = json.loads(raw)
        if text['id'] != listed['id']:
            raise SystemExit(f"{listed['file']}: id {text['id']}")
        path = target / f"{listed['id']}.json"
        if not path.exists() or path.read_bytes() != raw:
            path.write_bytes(raw)
        entries.append(index_entry(listed, text, raw, mapping))
    ids = {e['id'] for e in entries}
    for path in target.glob('*.json'):
        if path.stem not in ids:
            path.unlink()
    names = {e['author'] for e in entries}
    used = {mapping[name] for name in names if name in mapping}
    write(API / 'autorzy.json', dump({
        'authors': [a for a in authors['authors'] if a['id'] in used],
        'authorMapping': {name: author_id for name, author_id
                          in mapping.items() if name in names},
    }))
    write(API / 'teksty.json', dump({
        'formatVersion': 1,
        'updated': manifest['lastUpdated'],
        'contentVersion': manifest['contentVersion'],
        'texts': entries,
    }))


# --- Building and checking ---

def write(path: Path, content: str) -> None:
    if path.exists() and path.read_text('utf-8') == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, 'utf-8', newline='\n')


def check_index(index: dict) -> list[str]:
    """What in api/v1 does not fit together or with README.szablon.md."""
    problems = []
    texts = index['texts']
    licenses = {e['license'] for e in texts}
    if not licenses <= {CC_BY_SA, PUBLIC_DOMAIN}:
        problems.append(f'nieznana licencja: {licenses}')
    public = {e['id'] for e in texts if e['license'] == PUBLIC_DOMAIN}
    if public != WIKISOURCE | SCANNED:
        problems.append(f'teksty w domenie publicznej to {sorted(public)}; '
                        'popraw WIKISOURCE, SCANNED i README.szablon.md')
    unknown = [e['id'] for e in texts if century(e['era']) == 99]
    if unknown:
        problems.append(f'epoka bez wieku: {unknown}')
    ids = {e['id'] for e in texts}
    on_disk = {p.stem for p in (API / 'teksty').glob('*.json')}
    if on_disk != ids:
        problems.append(f'pliki tekstów poza listą albo brakujące: '
                        f'{sorted(on_disk ^ ids)}')
    for e in texts:
        path = API / 'teksty' / f"{e['id']}.json"
        if path.exists() and hashlib.sha256(
                path.read_bytes()).hexdigest() != e['sha256']:
            problems.append(f"{e['id']}: plik nie zgadza się z teksty.json")
    authors = load(API / 'autorzy.json')
    known = {a['id'] for a in authors['authors']}
    missing = {e['authorId'] for e in texts} - known - {None}
    if missing:
        problems.append(f'autorzy bez opisu w autorzy.json: {missing}')
    return problems


def outputs(index: dict) -> dict[str, str]:
    files = {}
    for e in index['texts']:
        text = load(API / 'teksty' / f"{e['id']}.json")
        files[f"teksty/{e['id']}.md"] = text_markdown(e, text)
    files['SPIS.md'] = contents_markdown(index)
    files['README.md'] = readme(index)
    return files


def build(check: bool) -> int:
    index = load(API / 'teksty.json')
    problems = check_index(index)
    if problems:
        print('\n'.join(problems), file=sys.stderr)
        return 1
    files = outputs(index)
    stale = [p for p in (ROOT / 'teksty').glob('*.md')
             if f'teksty/{p.name}' not in files]
    if check:
        wrong = [name for name, content in files.items()
                 if not (ROOT / name).exists()
                 or (ROOT / name).read_text('utf-8') != content]
        wrong += [str(p.relative_to(ROOT)) for p in stale]
        if wrong:
            print('Pliki niezgodne z api/v1 (uruchom narzedzia/zbuduj.py): '
                  + ', '.join(sorted(wrong)), file=sys.stderr)
            return 1
        print(f"Pliki zgodne z api/v1: {count(index)}.")
        return 0
    for name, content in files.items():
        write(ROOT / name, content)
    for path in stale:
        path.unlink()
    print(f"Zbudowane z api/v1: {count(index)}.")
    return 0


def zip_dir(path: Path, members: list[tuple[str, Path]], when: tuple) -> None:
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, source in sorted(members):
            info = zipfile.ZipInfo(f'{path.stem}/{name}', date_time=when)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, source.read_bytes())


def release(target: Path) -> int:
    index = load(API / 'teksty.json')
    problems = check_index(index)
    if problems:
        print('\n'.join(problems), file=sys.stderr)
        return 1
    site, archives = target / 'strona', target / 'archiwa'
    for folder in (site, archives):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
    shutil.copytree(API, site / 'api' / 'v1')
    (site / 'epub').mkdir()
    (site / 'html').mkdir()
    write(site / 'index.html', landing_page(index))
    write(site / 'sitemap.xml', sitemap(index))
    updated = index['updated']
    for e in index['texts']:
        text = load(API / 'teksty' / f"{e['id']}.json")
        files = epub_files(e, text, updated)
        for name, content in files:
            if not name.endswith('.css'):
                check_xml(f"{e['id']}.epub/{name}", content)
        write_epub(site / 'epub' / f"{e['id']}.epub", files,
                   zip_time(e.get('date') or updated))
        write(site / 'html' / f"{e['id']}.html", text_html(e, text))

    when = zip_time(updated)
    common = [('README.md', ROOT / 'README.md'), ('LICENSE', ROOT / 'LICENSE')]
    formats = ROOT / 'FORMAT.md'
    members = {
        'epub': [(p.name, p) for p in (site / 'epub').glob('*.epub')],
        'html': [(p.name, p) for p in (site / 'html').glob('*.html')],
        'md': [(f'teksty/{p.name}', p) for p in (ROOT / 'teksty').glob('*.md')]
        + [('SPIS.md', ROOT / 'SPIS.md'), ('FORMAT.md', formats)],
        'json': [(f'api/v1/{p.relative_to(API).as_posix()}', p)
                 for p in API.rglob('*.json')] + [('FORMAT.md', formats)],
    }
    for kind in ARCHIVE_FORMATS:
        zip_dir(archives / f'patres-teksty-{kind}.zip',
                members[kind] + common, when)
    print(f"Wydanie: {count(index)} w {site}, "
          f"archiwa w {archives}.")
    return 0


def tag(index: dict) -> str:
    return f"v{index['updated'].replace('-', '.')}-{index['contentVersion']}"


def title(index: dict) -> str:
    return f"Teksty z {polish_date(index['updated'])}"


def release_notes(index: dict, previous: dict | None) -> str:
    texts = index['texts']
    words = millions(sum(e['words'] for e in texts))
    out = [f"{plural(len(texts), 'tekst', 'teksty', 'tekstów')}, razem "
           f'około {words} miliona słów.', '']
    if previous is None:
        out += ['Pierwsza wersja repozytorium.', '']
    else:
        old = {e['id']: e for e in previous['texts']}
        new = {e['id']: e for e in texts}
        changed = [e for i, e in new.items()
                   if i in old and old[i]['sha256'] != e['sha256']]
        # A text that got more of its work ("4 listy z 276", now "276 listów").
        grown = [e for e in changed
                 if e['words'] > old[e['id']]['words']
                 and e['structureLabel'] != old[e['id']]['structureLabel']]
        groups = (
            ('Nowe teksty', [e for i, e in new.items() if i not in old]),
            ('Uzupełnione teksty', grown),
            ('Poprawione teksty', [e for e in changed if e not in grown]),
            ('Usunięte teksty', [e for i, e in old.items() if i not in new]))
        for label, items in groups:
            if items:
                out += [f'{label}:', '']
                out += [f"- {e['author']}, *{e['title']}*"
                        + (f": {e['structureLabel']}"
                           if items is grown and e['structureLabel'] else '')
                        for e in ordered(items)]
                out.append('')
        if not any(items for _, items in groups):
            out += ['Teksty są takie same jak w poprzedniej wersji. Zmieniły '
                    'się tylko pliki EPUB i HTML.', '']
    out.append('Archiwa zip poniżej zawierają wszystkie teksty w jednym '
               'formacie. Pojedyncze pliki EPUB i HTML są na stronie '
               f'{PAGES}/.')
    return '\n'.join(out) + '\n'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--aplikacja', type=Path,
                        help='katalog assets aplikacji Patres')
    parser.add_argument('--sprawdz', action='store_true')
    parser.add_argument('--wydanie', type=Path, metavar='KATALOG')
    parser.add_argument('--tag', action='store_true')
    parser.add_argument('--tytul', action='store_true')
    parser.add_argument('--notatki', nargs='?', const='', metavar='LISTA')
    args = parser.parse_args(argv)
    if args.tag or args.tytul or args.notatki is not None:
        index = load(API / 'teksty.json')
        if args.tag:
            print(tag(index))
        elif args.tytul:
            print(title(index))
        else:
            previous = load(Path(args.notatki)) if args.notatki else None
            sys.stdout.write(release_notes(index, previous))
        return 0
    if args.wydanie:
        return release(args.wydanie)
    if args.aplikacja:
        import_app(args.aplikacja)
    return build(check=args.sprawdz)


if __name__ == '__main__':
    sys.exit(main())
