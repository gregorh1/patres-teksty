<!-- Ten plik powstaje ze wzoru narzedzia/README.szablon.md. Zmiany wprowadzaj we wzorze, a potem uruchom python3 narzedzia/zbuduj.py. -->

# Patres - teksty

Polskie przekłady pism Ojców Kościoła i dawnych pisarzy chrześcijańskich z aplikacji Patres ([Google Play](https://play.google.com/store/apps/details?id=eu.devgreg.patres), [App Store](https://apps.apple.com/app/id6822321510)).

Repozytorium zawiera 455 tekstów, razem około 16,6 miliona słów. To dzieła 205 autorów od I do XX wieku. 448 tekstów to nowe przekłady: 261 dzieł przełożono z łaciny, 148 z greki, 13 z włoskiego, 11 z francuskiego, 7 z hiszpańskiego, 3 z angielskiego, 1 z niemieckiego, 1 ze starofrancuskiego, 1 z syryjskiego, 1 z gruzińskiego i 1 z cerkiewnosłowiańskiego. Z pozostałych trzy pochodzą z Wikiźródeł, a cztery odczytaliśmy ze skanów dawnych polskich wydań. Spis wszystkich tekstów jest w pliku [SPIS.md](SPIS.md), a pliki do pobrania są na stronie projektu: https://gregorh1.github.io/patres-teksty/.

## Kto przełożył i opracował te teksty

Nowe przekłady wykonał model językowy Claude (Opus) firmy Anthropic. Podstawą były wydania, które są w domenie publicznej, albo ich wersje cyfrowe na wolnych licencjach. Większość dzieł przełożył z języka oryginału. Część przełożył z dawnego przekładu, najczęściej łacińskiego, bo oryginał zaginął albo nie ma go w domenie publicznej. Metryczka każdego tekstu podaje wydanie, z którego powstał przekład.

Przekładów nie czytał żaden specjalista, patrolog ani filolog klasyczny. Mogą zawierać błędy w rozumieniu oryginału, w imionach i w odsyłaczach do Pisma Świętego. W pracy naukowej korzystaj z wydania krytycznego i z przekładów wydanych drukiem.

Teksty z Wikiźródeł to Bogurodzica, dwa z ośmiu Kazań sejmowych Piotra Skargi i Myśli św. Jana Chryzostoma. Bogurodzica i kazania Skargi powstały po polsku. Myśli to przekład z 1937 roku pod redakcją Józefa Birkenmajera.

Ze skanów Polony, cyfrowej biblioteki prowadzonej przez Bibliotekę Narodową, pochodzą konferencje duchowne Felińskiego, *Życie duchowne* Pelczara, listy Beyzyma i listy pasterskie Bilczewskiego. Z każdej z tych książek wybraliśmy jedną część. Skany odczytał ten sam model językowy. Poprawił błędy druku i zapisał teksty w dzisiejszej pisowni, a słów autorów nie zmieniał. Tych czterech tekstów też nie czytał żaden specjalista.

## Formaty

Każdy tekst jest dostępny w czterech formatach:

| Format | Do czego | Gdzie |
| --- | --- | --- |
| Markdown | czytanie na GitHubie (pliki do około 500 KB) i porównywanie wersji | katalog `teksty/` |
| EPUB | czytniki e-booków i aplikacje do czytania | strona projektu |
| HTML | czytanie w przeglądarce i druk | strona projektu |
| JSON | programy; ten sam format, którego używa aplikacja | katalog `api/v1/` i strona projektu |

GitHub formatuje plik Markdown tylko do około 500 KB. Większy plik pokazuje jako tekst źródłowy, a zamiast największych, ponad 2 MB, tylko odnośnik "View raw". Długie teksty wygodniej czytać w formacie EPUB albo HTML.

Plik EPUB jednego tekstu ma adres `https://gregorh1.github.io/patres-teksty/epub/<id>.epub`, a plik HTML adres `https://gregorh1.github.io/patres-teksty/html/<id>.html`. Sam plik Markdown, bez strony GitHuba, ma adres `https://raw.githubusercontent.com/gregorh1/patres-teksty/main/teksty/<id>.md`, a przeglądarka pokazuje go jako zwykły tekst. W miejsce `<id>` wpisz identyfikator tekstu ze spisu, na przykład `didache`.

Archiwa zip ze wszystkimi tekstami w jednym formacie są w zakładce Releases. Najnowsze archiwa mają stałe adresy, na przykład `https://github.com/gregorh1/patres-teksty/releases/latest/download/patres-teksty-epub.zip`. Pozostałe archiwa mają w nazwie `html`, `md` albo `json` zamiast `epub`.

## Dane dla programów

Pliki JSON udostępniamy na stronie projektu, więc program może je pobierać bez klonowania repozytorium:

- `https://gregorh1.github.io/patres-teksty/api/v1/teksty.json` - lista tekstów z autorem, epoką, licencją, wersją i adresami plików,
- `https://gregorh1.github.io/patres-teksty/api/v1/teksty/<id>.json` - cały tekst,
- `https://gregorh1.github.io/patres-teksty/api/v1/autorzy.json` - autorzy z datami życia i krótkim życiorysem.

Tekst dzieli się na rozdziały. Rozdział ma tytuł, czasem nazwę księgi, w której się znajduje, treść i przypisy. Akapity w treści są oddzielone znakiem nowej linii i zawierają proste oznaczenia: `*kursywa*`, `**pogrubienie**`, `{12}` numer części według wydania i `[^3]` odsyłacz do przypisu. Znak U+2028 oznacza koniec wersu w tekstach poetyckich. Wszystkie pola są opisane w pliku [FORMAT.md](FORMAT.md).

Pliki są statyczne. Nie ma tu wyszukiwarki ani zapytań o wybrany fragment tekstu.

## Jak wskazać miejsce w tekście

Podawaj identyfikator tekstu i numer części według wydania, na przykład `didache` 9, 2. Te numery się nie zmieniają. Numery akapitów i rozdziałów w plikach mogą się przesunąć po poprawkach przekładu.

## Licencja

Nowe przekłady udostępniamy na licencji [Creative Commons Uznanie autorstwa - Na tych samych warunkach 4.0 Międzynarodowe](https://creativecommons.org/licenses/by-sa/4.0/deed.pl) (CC BY-SA 4.0), takiej samej jak wiele cyfrowych wydań, z których powstały. Możesz je kopiować, zmieniać i rozpowszechniać, także w celach zarobkowych. Podaj wtedy autorstwo i udostępnij zmienioną wersję na tej samej licencji. Pełny tekst licencji po angielsku jest w pliku [LICENSE](LICENSE).

Przykład podpisu: "Didache, przekład: Claude (Opus), projekt Patres, licencja CC BY-SA 4.0, https://github.com/gregorh1/patres-teksty".

Trzy teksty z Wikiźródeł i cztery teksty ze skanów polskich wydań są w domenie publicznej. Metryczka każdego tekstu podaje jego licencję.

Edyta Stein zginęła w 1942 roku, więc w Unii Europejskiej jej tekst jest w domenie publicznej od 2013 roku. W Stanach Zjednoczonych niemiecki oryginał może być jeszcze chroniony.

## Wersje

Po każdym dodaniu albo poprawieniu tekstów publikujemy nową wersję w zakładce Releases. Jej opis wymienia teksty nowe, uzupełnione, poprawione i usunięte. Nowe przekłady i teksty ze skanów mają też w metryczce własny numer wersji i datę.

## Błędy

Błąd w przekładzie albo w przypisie zgłoś w zakładce Issues. Podaj identyfikator tekstu, numer części i proponowaną poprawkę.

Pliki w tym repozytorium generujemy skryptem z danych aplikacji, dlatego nie przyjmujemy poprawek przez pull requesty. Poprawiamy przekład w aplikacji i publikujemy go w następnej wersji.

## In English

Polish translations of works of the Church Fathers and other early Christian writers, published with the Patres app: 455 texts in all. Claude (Opus), Anthropic's language model, translated 448 of them, most of them from Latin and Greek, from editions that are in the public domain or under free licenses. Some come from an old translation, because the original is lost or not in the public domain. No specialist has reviewed these translations, which are licensed under CC BY-SA 4.0. The other seven texts are in the public domain: three come from Polish Wikisource, and four Polish originals were read off scans of old editions. Edith Stein's text is in the public domain in the European Union, but its German original may still be protected in the United States. Each text is available as Markdown, EPUB, HTML and JSON; the files are on https://gregorh1.github.io/patres-teksty/ and the JSON format is described (in Polish) in `FORMAT.md`.
