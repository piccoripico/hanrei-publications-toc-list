# Hyakusen Case Law Table of Contents — Data Specification

[日本語](SPEC.md) | English

## 1. Overview

Bibliographic and periodical article index data from the National Diet Library Search (NDL Search) is formatted and supplemented, and `hanrei_id` is assigned by matching entries with the case law search service (裁判例検索) on Japan's Courts website.

The books covered and the extent to which their tables of contents have been supplemented are described in each Release.

## 2. Distribution data

### 2.1 Distribution files

| File | Contents |
|---|---|
| `hyakusen-toc-list.xlsx` | Table of contents in Excel format |
| `hyakusen-toc-list.json.gz` | Table of contents in gzip-compressed JSON format |
| `manifest.json` | JSON version numbers, size and SHA-256 |

The row data in Excel and JSON must be identical. JSON additionally contains metadata such as information sources.

### 2.2 Data fields

| JSON field name | Excel column name (actual Japanese label and English meaning) | Type | Source and processing |
|---|---|---|---|
| `volume_issue` | 巻号表記（原文・キー） — Volume/issue notation (original text/key) | string | Unify the reference comments in the original RDF into a display key |
| `issue` | 通号 — Issue number | integer | Extract from volume/issue information |
| `publication_month` | 刊行年月 — Publication year and month | string | Format the publication year and month as YYYY-MM |
| `book_title` | 書籍名 — Book title | string | Extract from NDL Search article information |
| `ndl_book_url` | NDL書籍URL — NDL book URL | string | Book URL from NDL Search |
| `ndl_toc_raw` | NDL目次（原文） — NDL table of contents (original text) | string/null | Original article label from NDL Search |
| `toc_heading` | 目次（見出し） — Table of contents (heading) | string | Extract from the NDL table of contents or supplement by referring to Yuhikaku Online |
| `toc_case_info` | 目次（裁判等情報） — Table of contents (decision and related information) | string/null | Extract from the NDL table of contents or supplement by referring to Yuhikaku Online |
| `entry_no` | 掲載番号 — Entry number | string | Assign based on research |
| `court` | 裁判所 — Court | string/null | Extract from decision and related information |
| `authority` | 機関（裁判所以外） — Authority (other than a court) | string/null | Same as above |
| `era` | 年（和暦1） — Year (Japanese era 1) | string/null | Same as above |
| `era_year` | 年（和暦2） — Year (Japanese era 2) | integer/null | Convert the Japanese era year to an integer |
| `year` | 年（西暦） — Year (Gregorian) | integer/null | Extract or convert the Gregorian year |
| `month` | 月 — Month | integer/null | Extract from decision and related information |
| `day` | 日 — Day | integer/null | Same as above |
| `chamber` | 法廷（最高裁） — Supreme Court bench | string/null | Same as above |
| `decision_type` | 裁判等種別 — Decision or related matter type | string/null | Same as above |
| `case_info_parse_status` | 裁判等情報の解析結果 — Parsing result for decision and related information | string | Parsing result produced by this project |
| `ndl_toc_url` | NDL目次URL — NDL table-of-contents URL | string/null | Article URL from NDL Search |
| `yuhikaku_toc_url` | 有斐閣Online目次URL — Yuhikaku Online table-of-contents URL | string/null | URL of the table of contents used for supplementation |
| `hanrei_id` | hanrei_id（裁判所ウェブサイト） — hanrei_id (Courts website) | string/null | Assign the ID matched with the case law search service |

JSON null values are represented by blank cells in Excel. Non-null strings must not be empty strings. The information source and the party performing the processing are distinct; the columns that structure values derived from NDL Search are also results of processing by this project.

### 2.3 Sources of table-of-contents information

| `ndl_toc_url` | `yuhikaku_toc_url` | Source of table-of-contents information |
|---|---|---|
| Present | Absent | NDL Search |
| Absent | Present | Yuhikaku Online |
| Present | Present | NDL Search (partially supplemented using Yuhikaku Online) |

Rows in which both URLs are null are not permitted. When both are present, the heading from NDL Search and the supplemented information for the individual decisions or other matters are used.

`ndl_toc_raw` retains the article label from the original RDF without alteration only when an NDL table-of-contents URL is present. Otherwise it is null; no synthetic original text is generated.

Supplementation based on Yuhikaku Online uses the table of contents of the same edition as the book concerned. The source URL for supplementation consists of `https://yuhikaku.com/list/lawlibrary/B` followed by the four-digit issue number. A supplementation source URL is not assigned when the source was consulted solely to research entry numbers. Book URLs, article URLs and rights-statement URLs contained in the original RDF are distinguished from the search URL used in the data acquisition procedure.

### 2.4 Data rows and entry numbers

One row represents the combination of one published decision or other matter and one `hanrei_id`.

- If an article contains multiple decisions or other matters, create individual rows corresponding to consecutive circled numbers at the end of the entry number, such as ①②③ (from ① through ⑳).
- If multiple `hanrei_id` values correspond to the same published decision or other matter, retain its entry number and create a separate row for each ID.
- Retain published decisions or other matters without a `hanrei_id` as separate rows. Do not merge distinct publication slots even if their decision or related information is identical. Do not change the order of publication slots based on whether an ID is present.
- Do not include the same `hanrei_id` more than once within an article. Do not allow an assigned ID and null to coexist in the same slot.

The combination of `ndl_book_url`, `entry_no` and `hanrei_id` must be unique. Stop if there are duplicate articles, missing slots, orphaned references or articles in the intermediate Excel main sheet that have not been included.

Use the order established from the original table of contents for entry numbers. However, for publication slots whose identities have been established but whose publication order cannot be determined, use ascending numeric ID order only where that numbering has been separately established. This does not indicate the actual publication order in the original table of contents. The generator does not infer numbering; it uses the established order in the supplementary JSON.

The output order is issue number, article order recorded in the supplementary JSON, publication slot order, and ascending numeric ID order within the same slot.

### 2.5 hanrei_id

Store the ID of a case in the case law search service on Japan's Courts website as a string representing a positive integer without leading zeros.

Use null when there is no match. A null value does not mean that the case itself does not exist.

Case detail pages can be accessed in the following format:

```text
https://www.courts.go.jp/hanrei/{hanrei_id}/detail2/index.html
```

### 2.6 JSON format

Use UTF-8 without a BOM, one final LF, and compact JSON without unnecessary whitespace for both the distribution JSON and Manifest. Preserve non-ASCII characters directly except for necessary string escapes; do not insert spaces around separators. Generate gzip with `gzip.compress(..., compresslevel=9, mtime=0)`. Require the header `1f8b08000000000002ff` (DEFLATE, no extra fields, embedded filename or other flags, mtime=0, XFL=2, OS=255) and exactly one member with valid CRC32 and ISIZE. No following members, padding or other extra bytes are permitted.

The top-level fields are as follows.

| Field | Contents |
|---|---|
| `schema_version` | Data structure version number (integer, currently 4) |
| `data_version` | Data version number (positive integer from the supplementary JSON) |
| `creator` | Data creator |
| `license` | License and scope of application |
| `sources` | Information sources and processing performed |
| `rows` | Array of table-of-contents rows |

`creator` is `piccoripico`. `license` contains `id` (CC-BY-4.0), `url` and `scope`. CC BY 4.0 applies to the processing and supplementation carried out by this project; the National Diet Library's terms of use apply to data obtained from NDL Search. This does not grant rights to the information sources themselves.

`sources` contains `title`, `provider`, `source_url` and `transformations` for each information source. The NDL Search source also includes `terms_url`.

| Service name (title; actual value and English meaning) | Provider (provider; actual value and English meaning) | source_url |
|---|---|---|
| 国立国会図書館サーチ（NDLサーチ） — National Diet Library Search (NDL Search) | 国立国会図書館 — National Diet Library | https://ndlsearch.ndl.go.jp/ |
| 有斐閣Online — Yuhikaku Online | 有斐閣 — Yuhikaku | https://yuhikaku.com/ |
| 裁判例検索 — Case Law Search | 裁判所 — Courts in Japan | https://www.courts.go.jp/hanrei/search2/index.html |

The `terms_url` for NDL Search is https://www.ndl.go.jp/data/data_service/quickguide. `transformations` describes the processing performed on each information source.

Unknown fields, duplicate keys, type mismatches and non-finite numbers are not permitted.

### 2.7 Manifest

The structure of `manifest.json` is as follows.

| Field | Contents |
|---|---|
| `schema_version` | JSON schema version number |
| `data_version` | JSON data version number |
| `payload.file` | gzip filename |
| `payload.gzip_bytes` | Compressed size in bytes |
| `payload.json_bytes` | Uncompressed size in bytes |
| `payload.sha256` | SHA-256 of the gzip file |

### 2.8 Excel format

Use a single sheet named "判例百選目次リスト" (Hyakusen Case Law Table of Contents), with the fields in the order specified in 2.2.

Freeze the header and set a filter. Preserve the cell values and types corresponding to JSON strings, integers and nulls. Do not use formulas. Sources and licenses are described in the Release.

## 3. Input data

### 3.1 File structure

| File | Contents |
|---|---|
| `inputs/ndl.rdf` | Original data in DC-NDL (RDF) version 3 format obtained from NDL Search |
| `inputs/supplement.json` | Supplementation of table-of-contents information, entry numbers and matches with hanrei_id |
| `inputs.lock.json` | Filenames, sizes and SHA-256 values of the two files above |

`ndl.rdf` retains the original bytes as acquired. The lock contains `file`, `bytes` and `sha256` for each of the `rdf` and `supplement` keys. Verify the original bytes of the inputs. Research materials are not required for the build.

### 3.2 Supplementary JSON

The top level contains `data_version` and `entries`.

`entries` is an array of all included articles, arranged by issue number and publication order.

Each article contains the following fields.

| Field | Contents |
|---|---|
| `ndl_book_url` | NDL book URL |
| `ndl_toc_url` | NDL table-of-contents URL; null for an added article |
| `entry_no` | Entry number for the article as a whole |
| `toc` | Supplementary heading when there is no NDL table of contents |
| `yuhikaku_toc_url` | URL of the table of contents used for supplementation; null if there is no supplementation |
| `cases` | Array of individual published decisions or other matters (one or more elements) |

`toc` is null when an NDL table of contents is available; otherwise it is an object containing only `toc_heading`.

Each element of `cases` corresponds to one row of the distribution data and contains the following fields.

| Field | Contents |
|---|---|
| `entry_no` | Entry number for the individual decision or other matter |
| `toc_case_info` | Decision and related information to be supplemented (string or null) |
| `hanrei_id` | Corresponding ID or null |

When `toc_case_info` is null, use the information and structured fields for a single decision or other matter extracted from the NDL table of contents. For articles requiring supplementation of individual decision and related information, such as added articles, articles omitting multiple decisions or other matters, or articles selected from reference data, explicitly provide non-empty decision and related information for every slot. The presence of supplementation must agree with the presence of a supplementation source URL.

For articles containing multiple decisions or other matters, explicitly provide all publication slots and information for each individual decision or other matter. If multiple IDs correspond to the same slot, their decision and related information must be identical and null IDs must not coexist with assigned IDs.

Do not duplicate bibliographic information or original table-of-contents text obtainable from NDL Search.

## 4. Formatting data from NDL Search

### 4.1 Reading RDF

Parse consecutive `rdf:RDF` elements, after removing XML declarations, within a virtual root. Require one or more `rdf:RDF` elements and no other elements directly under that root, with exactly one `BibResource` and one `BibAdminResource` in each record. Retain the parent bibliographic record's key, URL, title, volume/issue, publication date and rights statement, as well as the `hasPart` URLs, labels, volume/issue comments, order and direct table-of-contents entries.

Parent bibliographic record and article URLs must consist of `https://ndlsearch.ndl.go.jp/books/` followed by a single nonempty ID (path segment), with no query. Use that ID as the key, excluding any fragment. Merge duplicate articles while retaining all reference relationships with parent bibliographic records.

Missing or invalid required URLs, missing parent titles, article labels or volume/issue comments (including whitespace-only values), duplicate parent keys, and conflicting original text, URLs or comments for the same article key are errors.

### 4.2 Identifying books

Among the records referenced by an article, give priority to a parent bibliographic record for a single issue (notation containing an optional volume/issue designation, a single issue number and a publication year and month), and use its ID as the group identifier. Where different comments refer to the same single-issue ID, unify the display key to the first comment encountered and retain the original comments in the reference relationship sheet.

For the issue number, give priority to a unique "通号 数字" (issue number followed by digits) or "=数字" (= followed by digits) in the comment; otherwise use the unique issue number of the single-issue parent bibliographic record. Obtain the publication year and month from a Gregorian year.month at the end of the comment (optionally with a day); if absent, use the explicitly stated year and month of the single-issue parent record. Do not infer a single issue number from the first number of a combined issue, range or slash-separated notation.

For articles included in the main sheet, the single-issue parent bibliographic record must be uniquely identifiable. Stop in the event of an explicit issue-number or year/month conflict with that record, or a display-key collision between different single-issue IDs. For discrepancies in reference bibliographic records, preserve the original comments and display a warning in the "通号の根拠" (basis for issue number) field. Retain out-of-scope articles whose single issue cannot be identified as reference data grouped by original comment.

Extract the book title from ` (書名 ; 分類)` (book title; classification) or ` (書名)` (book title) at the end of the article label. Use agreement of the trailing book titles across all articles, or an explicit statement of the same book title in another article, as the basis. For a single article containing decision and related information, use only the trailing book title as the basis; if there is none, leave the field blank. Retain the label of a single article without decision and related information as a reference book title. If the book title is not established, do not infer it from the article title.

### 4.3 Extracting table-of-contents information

Treat the contents of half-width or full-width square brackets in an article label as a candidate for decision and related information if they contain a known Japanese era or a four-digit Gregorian year with a complete date (dot-separated or using year/month/day notation), or if they contain clues indicating a court, authority or decision type together with a date-like sequence of digits. Treat a misspelled era as a candidate if the latter condition is met, and treat an explicit date without an authority name as a candidate as well. Edition indications, indexes and the like are out of scope.

Remove only the recognized decision and related information and the established trailing book title and classification notation. Trim leading and trailing whitespace from the remaining text to obtain the table-of-contents heading. Preserve other parentheses or brackets.

Include articles with a candidate for decision and related information in the main sheet of the intermediate Excel workbook. Perform recognition and parsing separately, and do not exclude candidates that cannot be parsed. Do not impose restrictions based on book series or number of articles. Retain direct table-of-contents entries without article identifiers as reference data.

Display multiple candidates in their original order, separated by ` / `. Leave the structured fields blank and warn of multiple candidates, including when a single bracketed expression contains multiple explicit dates. Do not arbitrarily choose one candidate.

### 4.4 Parsing decision and related information

Only for the text used for parsing, convert full-width digits and full-width periods to half-width characters, collapse consecutive Unicode whitespace to a single half-width space, and trim leading and trailing whitespace. Allow spaces within dates, between an authority and a date, and at the boundaries between benches, divisions and decision types. Do not remove spaces within authority names or alter the original text or portions of article titles unrelated to decision information.

#### Decision date

Parse Meiji, Taisho, Showa, Heisei or Reiwa (明治, 大正, 昭和, 平成, 令和) followed by the first-year marker (元) or an integer year, or a four-digit Gregorian year, together with month and day. Dates use dot-separated or year/month/day notation. The first year of a Japanese era is 1.

| Era | Number added to the Japanese era year |
|---|---:|
| Meiji (明治) | 1867 |
| Taisho (大正) | 1911 |
| Showa (昭和) | 1925 |
| Heisei (平成) | 1988 |
| Reiwa (令和) | 2018 |

For Gregorian notation, leave the Japanese era fields blank.

Check the calendar date and era period. If invalid, retain the values derived from the original text and issue a warning. For dates expressed in the Meiji era before Meiji 6 (1873), treat the calendar system as unverified and do not establish a correction or conversion of the calendar system. The era boundaries are Taisho 1912-07-30, Showa 1926-12-25, Heisei 1989-01-08 and Reiwa 2019-05-01.

For a single recognized item of decision and related information where the era name "平和" is immediately followed by a complete Japanese-era date, correct it to "平成" only during parsing. Record "元号補正（平和→平成）" (era name correction: 平和 → 平成) in the parsing result, retaining any other warnings. Do not correct multiple items of decision and related information, other era misspellings or numeric errors. Do not change the recognition conditions, original RDF or original-text fields.

#### Courts and authorities

Recognize the Supreme Court (最高裁/最高裁判所), the former Great Court of Cassation (大審院), district courts, high courts, family courts and summary courts, including their abbreviations and branch notations (including the Intellectual Property High Court). Split the abbreviations 最判・最決, 地判・高判・家判・簡判 and the corresponding abbreviations ending in 決 into a court name and decision type. For ordinary names, preserve the notation in the text used for parsing.

Separate the Grand Bench and the First, Second and Third Petty Benches of the Supreme Court (大法廷・第一小法廷・第二小法廷・第三小法廷) into the bench field.

Place the Japan Fair Trade Commission (公正取引委員会), explicit committees, commissioners and agencies, the Judge Impeachment Court (裁判官弾劾裁判所), and the like in the non-court authority field. Do not infer unknown names; leave both the court and authority fields blank and issue a warning. Also warn when the authority name is missing.

#### Decision or related matter type

Recognize judgments (判決), rulings (決定), interlocutory judgments (中間判決), orders (命令), administrative appeal decisions (裁決), recommendation decisions (勧告審決), hearing decisions (審判審決), cease and desist orders (排除措置命令), combined cease and desist and surcharge payment orders (排除措置命令・課徴金納付命令), consent decisions (同意審決), adjudications (審判), recommendations (勧告), approval of commitment plans (確約認定), administrative decisions (審決), surcharge payment orders (課徴金納付命令), settlements (和解) and determinations (判定).

Exclude explicitly stated civil divisions, joint civil divisions and joint civil and criminal divisions of lower courts (民事部・民事連合部・民事刑事連合部) from the decision type while preserving the original text. If the court abbreviation conflicts with the explicitly stated decision type, or if the decision type is unknown, leave the type field blank and issue a warning. Separate a standalone trailing "他" (others) from the type and warn that other decisions or matters exist. Also warn when the type is missing, and do not infer missing fields.

#### Decision and related information supplemented from Yuhikaku Online

Parse abbreviated decision and related information in the format `裁判所等の短縮表記＋元号＋年・月・日` (abbreviated court or authority notation + era + year/month/day). Recognize the court abbreviations 最一小・最二小・最三小・最大 (Supreme Court petty and grand benches), abbreviations for the former Great Court of Cassation (大, 大一〜五民/刑, 大民連), and the district, high, family and summary court abbreviations 地・高・家・簡 and branch notations. Separate trailing 判・決・審 into 判決 (judgment), 決定 (ruling) and 審判 (adjudication). Also cover Japan Fair Trade Commission cease and desist orders, surcharge payment orders, hearing decisions, recommendation decisions, consultation cases and business combination cases (排除措置命令, 課徴金納付命令, 審判審決, 勧告審決, 相談事例, 企業結合事例). Require a month from 1 to 12 and a day from 1 to 31. Stop for unknown formats. Confirm the accuracy of the supplemented content and calendar dates through a separate content review.

#### Parsing result

Use "解析成功（警告なし）" (parsing successful, no warnings) if parsing succeeds without warnings. If syntactic parsing is impossible, leave all structured fields blank and use "書式未判定" (format undetermined). Display multiple candidates, undetermined or missing authorities and decision types, non-court authorities, discrepancies such as calendar-date or era-period mismatches, the presence of other decisions or matters, and era corrections in the parsing result field. Join multiple warnings with a full-width semicolon.

Successful parsing does not guarantee the accuracy of the table-of-contents information or the `hanrei_id` matches. Preserve the structured information for single decisions or other matters derived from NDL Search from the intermediate Excel workbook through to the final Excel workbook and JSON.

### 4.5 Intermediate Excel workbook

Generate the formatted NDL Search data as `ndl-toc-list-intermediate.xlsx`.

| Sheet name (actual Japanese name and English meaning) | Contents |
|---|---|
| 判例百選目次リスト — Hyakusen Case Law Table of Contents | Formatted articles containing decision and related information (19 columns) |
| 参考_書籍・号一覧 — Reference: books and issues | Books, volumes/issues and basis of identification |
| 参考_目次・記事一覧 — Reference: contents and articles | Table-of-contents information for all articles (7 columns) |
| 参考_親書誌一覧 — Reference: parent bibliographic records | Original information for parent bibliographic records |
| 参考_親書誌と記事の対応 — Reference: parent record/article relationships | Reference relationships between parent bibliographic records and articles, reference order in the original data and volume/issue comments |
| 参考_直接目次 — Reference: direct table of contents | Direct table-of-contents entries without article identifiers |

Retain all references and original text in the original RDF, and do not split rows even when individual decisions or other matters are omitted. Use the NDL table-of-contents URL to identify articles. Do not include a separate explanatory sheet; manage the acquisition procedure in this document and the input hashes in the input lock.

The intermediate Excel workbook is used for the build and must not be edited manually. It is not included in the Release.

## 5. Data generation

### 5.1 Development environment

Use Python and the dependencies specified in `requirements.txt`.

Development and generation environment: Python 3.14, openpyxl 3.1.5, et_xmlfile 2.0.0. Record the exact Python version, OS, and build-time and runtime zlib versions used to generate a release.

When reading or writing text files such as RDF and JSON in source code or test code, explicitly specify UTF-8 without relying on the default encoding of the OS or locale. For reading RDF, use `utf-8-sig`, which also supports a UTF-8 BOM. Preserve the original bytes for binary input and output.

```sh
python -m venv .venv
```

Activate the virtual environment.

- Windows PowerShell: `.venv\Scripts\Activate.ps1`
- macOS/Linux: `source .venv/bin/activate`

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

### 5.2 Build

Preserve existing outputs separately, prepare an empty `dist/` directory and run the following commands in order. The two current inputs and the input lock obtained from Git can be used as they are.

```sh
python -c "from pathlib import Path; Path('dist').mkdir(exist_ok=True)"
python build_ndl.py inputs/ndl.rdf dist/ndl-toc-list-intermediate.xlsx
python generate.py
python verify.py
```

| Script | Processing |
|---|---|
| `build_ndl.py` | Generate the intermediate Excel workbook from RDF |
| `generate.py` | Check the input lock and compare all cells of the intermediate Excel workbook with the results of re-parsing the original RDF, then integrate the actual intermediate Excel workbook with the supplementary JSON to generate the distribution data |
| `verify.py` | Independently verify the inputs and generated results |
| `verify_ndl.py` | Used for independent verification of information derived from NDL Search |

The first stage can be run even if the supplementary JSON is incomplete. The second stage requires both input files and the input lock.

When running `generate.py`, the output directory must contain only the intermediate Excel workbook. Do not overwrite existing outputs. The completed `dist/` contains four files.

The output location can be changed using `--output`. Preserve any existing `repeat/` directory separately and empty it before running the following commands.

```sh
python -c "from pathlib import Path; Path('repeat').mkdir(exist_ok=True)"
python build_ndl.py inputs/ndl.rdf repeat/ndl-toc-list-intermediate.xlsx
python generate.py --output repeat
python verify.py --output dist --reproduce-with repeat
```

For reproducibility verification, use `dist/` and `repeat/` newly generated in the same environment. Preserve previously published artifacts separately without overwriting them.

Placing the output files requires an environment that supports creating hard links within the same filesystem. Stop in an environment that does not support this.

## 6. Data updates

### 6.1 Obtaining original data from NDL Search

Use the [NDL Search results for Bessatsu Jurist (別冊ジュリスト; ISSN 1342-5048)](https://ndlsearch.ndl.go.jp/search/detail-search?cs=detail-search&collapse=none&display=panel&from=0&size=20&f-ht=ndl&f-isbn=1342-5048).

Restrict the data source to the National Diet Library and obtain the data from search results that are not grouped by title, in DC-NDL (RDF) version 3 format. Confirm that there are no omissions in the scope of the bulk export.

Place the acquired original data at `inputs/ndl.rdf`.

The scripts in this repository do not make API requests or automatically collect data from Yuhikaku Online.

### 6.2 Updating supplementary data

For newly included books and articles, check missing table-of-contents information, entry numbers, information for individual decisions or other matters, and matches with the case law search service, and update `inputs/supplement.json`.

If an existing supplemented article is newly included in NDL Search, confirm that it is the same article, set the NDL table-of-contents URL, set `toc` to null and remove supplementary information that is no longer necessary.

Independently check new articles in the intermediate Excel main sheet, decisions on inclusion of reference articles, the edition of the table of contents used for supplementation, entry numbers, decisions on inclusion of IDs, and parsing results for new formats. Do not use unconfirmed matches, automatically merge records based on ambiguous title comparisons, or reuse past verification results without review.

### 6.3 Input lock and version numbers

After changing the input data, check its contents and then update `inputs.lock.json`.

The file sizes and SHA-256 values can be checked using the following command.

```sh
python -c "import hashlib; from pathlib import Path; print([(p.name, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()) for p in [Path('inputs/ndl.rdf'),Path('inputs/supplement.json')]])"
```

Manage the software version using Git tags. Update `data_version` when the content of the decompressed distribution JSON (including data metadata) changes, and `schema_version` when the data structure changes. Changes solely to the compressed representation, the internal Excel container, or the resulting size and hash fields in the Manifest do not change the data version numbers.

### 6.4 Git and Releases

Track the two current input files, the input lock, source code, tests, documentation and configuration in Git.

Manage the two input files and the input lock in the same commit, and do not convert the line endings of the input files.

Manage past input files through Git history. Use `inputs/archive/` for local backup as needed and track only `.gitkeep` in Git.

Do not track `dist/`, working files, caches, credentials or research materials in Git.

Do not modify published tags or distribution files. Place the three verified distribution files in a new GitHub Release, and describe the books covered, extent of supplementation, counts and changes in the Release notes. Display the sources and terms of use in accordance with the README. The software is provided under the MIT License.

## 7. Verification

### 7.1 Generation consistency

`verify.py` and `verify_ndl.py` independently verify the following without importing the generators (`build_ndl.py` or `generate.py`).

- Input file sizes and SHA-256 values
- The RDF input contract in Section 4.1, bibliographic records, articles, reference relationships and direct table-of-contents entries
- Headers, coverage, every cell (including blanks), types and row order in all six intermediate Excel sheets, according to Sections 4.1-4.5
- Consistency of the supplementary JSON structure, publication slots, IDs and sources
- Fields, types, values, order and duplicates in the distribution JSON
- Agreement of every final Excel cell with the distribution JSON, sheet structure and filters
- Consistency of JSON metadata and the Manifest, canonical JSON and Manifest format under Section 2.6, and gzip structure and integrity

Derive the expected intermediate workbook values solely from the original RDF, without using the intermediate workbook itself, distribution data or generator outputs. Verify the basis for bibliographic and table-of-contents identification, original text, structured fields, warnings and display order. Warn of invalid calendar dates and similar issues originating in the source under Section 4.4 without correcting the values. Verify downstream outputs only after the intermediate workbook matches.

Check the gzip header in Section 2.6, decompress the single DEFLATE member and verify CRC32, ISIZE, the end of the stream, and the absence of extra bytes. Header declarations alone cannot establish that compression level 9 was used. Ordinary generation consistency verification does not require the compressed bytes to match local recompression; the compression-level generation contract and compressed-byte reproducibility are verified under Section 7.3. Establish the authenticity of published artifacts against trusted SHA-256 values from publication. Agreement between the distribution file and the accompanying Manifest alone cannot establish its authenticity at publication.

### 7.2 Content review

`GO_GENERATION_ONLY` indicates that the locked input structure, mechanical derivations from the original RDF and fixed supplementary JSON, and consistency of the distribution data have been confirmed. Generation consistency checks the publication order against the fixed supplementary JSON.

Independently review the accuracy of supplementary information and its structured fields, entry numbers and publication order, the `hanrei_id` matches themselves, and completeness within the defined coverage, against original sources and fixed expected values. Agreement between the fixed supplementary JSON and the output does not guarantee the accuracy of their content. When relying on an earlier content review, verify that its evidence applies to the current inputs.

### 7.3 Acceptance and reproducibility

Fix the verification target, inputs, expected values and pass/fail criteria, and do not change them during verification. Use separate directories for negative tests without modifying original data. A test succeeds only if the valid control is accepted and the anomaly is rejected for the intended reason.

Perform two independent builds in distinct empty output directories in the same generation environment, and verify both outputs using `python verify.py --output dist --reproduce-with repeat`. Compare the first gzip byte-for-byte with the result of compressing the decompressed canonical JSON using `gzip.compress(..., compresslevel=9, mtime=0)` in that environment. Require byte-identical JSON.GZ and Manifest files and agreement of all cells (values and types), dimensions, sheet structure, visibility, frozen headers, filters and table ranges in both the intermediate and final Excel workbooks. Report `GO_REPRODUCIBILITY` only if all conditions hold. Identical internal Excel ZIP timestamps and similar container metadata are not required. Identical compressed bytes across different operating systems, Python and zlib environments are not guaranteed. The comparison does not itself establish the provenance of two independent build executions.

When changing the generation environment without changing data content, independently verify that the decompressed JSON bytes, all cells and structure of the intermediate and final Excel workbooks, and data version numbers agree with the previous published version.

Formal acceptance requires successful content review, verification of the actual inputs, all necessary regression tests and reproducibility checks for all three distribution files. Do not grant formal acceptance or distribute data when there is a specification violation, a verification failure, an unverified requirement or an indeterminate result.
