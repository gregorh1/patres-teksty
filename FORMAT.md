# Format plików JSON

Ten opis dotyczy plików w katalogu `api/v1/`. Te same pliki są na stronie projektu pod adresem `https://gregorh1.github.io/patres-teksty/api/v1/`. Wszystkie pliki są zapisane w UTF-8. Pole bez wartości ma wartość `null` albo nie występuje.

## Lista tekstów: `teksty.json`

| Pole | Znaczenie |
| --- | --- |
| `formatVersion` | wersja tego opisu, dziś 1 |
| `updated` | data ostatniej zmiany tekstów w formacie RRRR-MM-DD |
| `contentVersion` | skrót zawartości wszystkich tekstów; zmienia się po każdej zmianie któregoś z nich |
| `texts` | lista tekstów w kolejności katalogu aplikacji |

Pola jednego tekstu na liście:

| Pole | Znaczenie |
| --- | --- |
| `id` | identyfikator tekstu, także nazwa jego plików |
| `title` | tytuł polski |
| `titleOriginal` | tytuł w języku oryginału |
| `author` | autor tak, jak podaje go aplikacja, na przykład `Św. Augustyn z Hippony` |
| `authorId` | identyfikator autora w pliku `autorzy.json` |
| `authorOriginal` | imię autora w języku oryginału |
| `era` | wiek powstania, na przykład `IV w.` |
| `yearWritten` | czas powstania dokładniej, jeżeli jest znany, na przykład `przełom I i II w.` |
| `category` | rodzaj pisma, na przykład `patrystyka` albo `kaznodziejstwo` |
| `translatedFrom` | język, z którego powstał nowy przekład: `la` (łacina), `grc` (greka), `it` (włoski), `fr` (francuski), `es` (hiszpański), `en` (angielski), `de` (niemiecki), `fro` (starofrancuski), `syc` (syryjski), `oge` (starogruziński) albo `cu` (cerkiewnosłowiański); gdy dzieło przełożono z dawnego przekładu, jest to język tego przekładu; `null` w tekstach z Wikiźródeł i w polskich oryginałach |
| `translator` | tłumacz albo redaktor przekładu; `null` w tekstach napisanych po polsku |
| `translationYear` | rok przekładu |
| `source` | wydanie, z którego powstał przekład albo odpis polskiego oryginału, albo źródło tekstu |
| `license` | `CC BY-SA 4.0` albo `public_domain` |
| `status` | `complete` dla całego dzieła, `partial` dla wyboru albo części dzieła |
| `structureLabel` | zakres tekstu po polsku, na przykład `Tytuł i 16 rozdziałów` |
| `structureLabelEn` | zakres tekstu po angielsku |
| `chaptersCount` | liczba rozdziałów w pliku tekstu |
| `version` | wersja przekładu albo odpisu z metryczki, na przykład `1.0`; `null` w tekstach z Wikiźródeł |
| `date` | data tej wersji w formacie RRRR-MM-DD |
| `words` | liczba słów w rozdziałach razem z naszym wstępem, bez przypisów |
| `size` | rozmiar pliku JSON tekstu w bajtach |
| `sha256` | skrót SHA-256 pliku JSON tekstu |
| `files` | adresy plików tekstu w czterech formatach: `json`, `epub` i `html` na stronie projektu oraz `md`, sam plik z repozytorium na serwerze raw.githubusercontent.com |

## Tekst: `teksty/<id>.json`

To ten sam plik, którego używa aplikacja Patres. Pola opisu tekstu mają te same nazwy co na liście tekstów. Gdy pole ma na liście inną wartość niż w pliku tekstu, aktualna jest wartość z listy. Plik tekstu ma też pola, których nie ma na liście:

| Pole | Znaczenie |
| --- | --- |
| `formatVersion` | wersja formatu pliku w aplikacji, dziś 2; tekstom z Wikiźródeł brakuje tego pola |
| `language` | język tekstu, zawsze `pl` |
| `description` | krótki opis dzieła |
| `colophon` | metryczka przekładu: wersja i data, język źródła, wydanie i tłumacz; w polskim oryginale wersja i data oraz kto odczytał skan; tekstom z Wikiźródeł brakuje tego pola |
| `chapters` | rozdziały w kolejności czytania |

Pola rozdziału:

| Pole | Znaczenie |
| --- | --- |
| `title` | tytuł rozdziału |
| `group` | nazwa księgi albo części dzieła, do której należy rozdział; kolejne rozdziały z tą samą nazwą tworzą jedną księgę |
| `intro` | `true` we wstępie, który napisaliśmy do przekładu albo do polskiego oryginału |
| `content` | treść rozdziału |
| `notes` | przypisy rozdziału |

Pola przypisu:

| Pole | Znaczenie |
| --- | --- |
| `n` | numer przypisu; numery zaczynają się od 1 w każdym rozdziale |
| `lemma` | słowa tekstu, których dotyczy przypis |
| `text` | treść przypisu |

## Treść rozdziału

Akapity są oddzielone znakiem nowej linii (`\n`). Pusty wiersz nie jest akapitem. Znak U+2028 oznacza koniec wersu wewnątrz akapitu, na przykład w hymnie.

Akapity, tytuły, nazwy ksiąg i przypisy mogą zawierać takie oznaczenia:

| Oznaczenie | Znaczenie | Jak pokazuje je aplikacja |
| --- | --- | --- |
| `*słowa*` | kursywa | słowa kursywą |
| `**słowa**` | pogrubienie | słowa pogrubione |
| `[^3]` | odsyłacz do przypisu o numerze 3 w tym samym rozdziale | 3 w indeksie górnym |
| `{12}` | numer części według wydania | 12 |
| `{79b}` | numer części z literą | 79b |
| `{1,10}` | numer z dwoma poziomami, na przykład rozdział i werset | 1,10 |
| `{2,8,16}` | numer z trzema poziomami, na przykład seria, rozdział i werset | 2,8,16 |
| `{28_29}` | zakres części | 28 i 29 połączone półpauzą |
| `{pr}` | skrót słowa zamiast numeru, na przykład przedmowy | pr. |
| `{3,pr}` | numer i skrót słowa | 3 pr. |
| `{praef,1}` | skrót słowa i numer | praef. 1 |

Szczegóły:

- Spacja po zamykającym nawiasie klamrowym należy do oznaczenia numeru części.
- Część numeru złożona z samych małych liter jest skrótem słowa: aplikacja dodaje po niej kropkę i oddziela ją od sąsiednich części spacją, a nie przecinkiem.
- Ten sam przypis może mieć w rozdziale kilka odsyłaczy. Numery odsyłaczy nie zawsze rosną w kolejności czytania.
- Gdy gwiazdek `*` albo par gwiazdek `**` jest w akapicie nieparzysta liczba, ostatnia z nich jest zwykłym znakiem.

Oznaczenia można znaleźć tym wyrażeniem regularnym, czytając tekst od lewej do prawej:

```
\[\^(\d+)\]|\{([0-9a-z]+(?:[,_][0-9a-z]+)*)\} ?|\*\*|\*
```

Tekst bez oznaczeń, na przykład do wyszukiwania albo cytowania, otrzymasz, gdy usuniesz odsyłacze, numery części i gwiazdki, a znak U+2028 zamienisz na spację.

## Autorzy: `autorzy.json`

| Pole | Znaczenie |
| --- | --- |
| `authors` | autorzy tekstów z tego repozytorium |
| `authorMapping` | słownik: autor tak, jak podaje go pole `author` tekstu, i identyfikator autora |

Pola autora: `id` (identyfikator), `name` (imię po polsku), `nameOriginal` (imię w języku oryginału), `dates` (daty życia), `era` (wiek), `bio` (życiorys) i `significance` (znaczenie autora i jego dzieł).

## Zmiany formatu

Do plików w katalogu `api/v1/` możemy dodawać nowe pola, dlatego program powinien pomijać pola, których nie zna. Zmiany, które usuwają pole albo zmieniają jego znaczenie, opublikujemy w nowym katalogu `api/v2/`.
