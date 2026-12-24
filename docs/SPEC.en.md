# Table of Contents List of Japanese Case Commentary Publications — Data Specification

[日本語](SPEC.md) | English

## 1. Overview

Bibliographic and periodical article index data from the National Diet Library Search (NDL Search) is formatted and supplemented, adding mappings to the case law search service (裁判例検索) on Japan's Courts website (`hanrei_id`, detail URL, full-text PDF URL) and to the Japan Fair Trade Commission (JFTC) Decisions Database (審決等データベース) (`jftc_document_key`, detail URL, PDF URL).

The scope covers five series of case law commentary collections and Supreme Court Research Official (調査官) case commentaries whose individual article indexes are continuously recorded in NDL Search. The full text of individual articles is not included.

The issues covered and the extent to which their tables of contents have been supplemented are described in each Release.

## 2. Distribution data

### 2.1 Distribution files

| File | Contents |
|---|---|
| `hanrei-publications-toc-list.xlsx` | Table of contents in Excel format (single sheet) |
| `hanrei-publications-toc-list.json.gz` | Table of contents in gzip-compressed JSON format |
| `manifest.json` | JSON version numbers, size and SHA-256 |

The row data in Excel and JSON must be identical. JSON additionally contains metadata such as the series catalog and information sources.

### 2.2 Covered series and commentary types

Only the fixed values below are permitted for `series` and `commentary_type`. No separate sequential numeric IDs or boolean flags are used.

| `series` | `commentary_type` | Publisher | Source publication | NDL identification key |
|---|---|---|---|---|
| `判例百選` | `判例評釈` | 有斐閣 (Yuhikaku) | 別冊ジュリスト (Bessatsu Jurist) | ISSN `1342-5048` / NDLBibID `000000021418` |
| `新・判例解説Watch` | `判例評釈` | 日本評論社 (Nippon Hyoronsha) | 新・判例解説Watch（法学セミナー増刊） | Call number `Z71-V916` / NDLBibID `025298002` |
| `私法判例リマークス` | `判例評釈` | 日本評論社 (Nippon Hyoronsha) | 私法判例リマークス（法律時報別冊） | Call number `Z2-1852` / NDLBibID `000000074346` |
| `最高裁判所判例解説（法曹時報）` | `調査官解説` | 法曹会 (Hosokai) | 法曹時報 (Hoso Jiho) | ISSN `0023-9453` / NDLBibID `000000021780` |
| `最高裁時の判例（ジュリスト）` | `調査官解説` | 有斐閣 (Yuhikaku) | ジュリスト (Jurist) | ISSN `0448-0791` / NDLBibID `000000011053` |

For Supreme Court Research Official commentaries, both the prompt summary edition (*Jurist*, "Toki no Hanrei") and the full detailed edition (*Hoso Jiho*, "Saiko Saibansho Hanrei Kaisetsu") are included as distinct series.

### 2.3 Data fields

| JSON field name | Excel column name (actual Japanese label and English meaning) | Type | Source and processing |
|---|---|---|---|
| `series` | シリーズ名 — Series name | string | Fixed value from Section 2.2 |
| `commentary_type` | 解説種別 — Commentary type | string | Fixed value from Section 2.2 (`判例評釈` or `調査官解説`) |
| `volume_issue` | 巻号表記（原文・キー） — Volume/issue notation (original text/key) | string | Unify the reference comments in the original RDF into a display key |
| `issue` | 通号 — Issue number | integer/null | Extract from volume/issue information (`null` for Hoso Jiho, which has no continuous issue number) |
| `publication_period` | 刊行時期 — Publication period | string | Format as `YYYY-MM`, or `YYYY-上` / `YYYY-下` for semi-annual Shiho Hanrei Remarks |
| `publication_title` | 掲載誌・書籍名 — Publication or book title | string | Extract from article metadata for Hyakusen; construct from publication title and volume/issue for the other four series |
| `ndl_toc_raw` | NDL目次（原文） — NDL table of contents (original text) | string/null | Original article label from NDL Search |
| `toc_heading` | 目次（見出し） — Table of contents (heading) | string | Extract from the NDL table of contents or supplement by referring to a publisher website |
| `toc_case_info` | 目次（裁判等情報） — Table of contents (decision and related information) | string/null | Extract from the NDL table of contents or supplement by referring to a publisher website |
| `entry_no` | 掲載番号 — Entry number | string/null | Assign based on research (required for publisher-added entries; nullable for unresearched NDL entries; circled numbers `①`–`⑳` for split multi-case entries) |
| `court` | 裁判所 — Court | string/null | Extract from decision and related information (including formal-name normalization and Supreme Court inference per Section 4.4) |
| `authority` | 機関（裁判所以外） — Authority (other than a court) | string/null | Extract from decision and related information (including formal-name normalization per Section 4.4) |
| `era` | 年（和暦1） — Year (Japanese era 1) | string/null | Same as above |
| `era_year` | 年（和暦2） — Year (Japanese era 2) | integer/null | Convert the Japanese era year to an integer |
| `year` | 年（西暦） — Year (Gregorian) | integer/null | Extract or convert to a Gregorian year |
| `month` | 月 — Month | integer/null | Extract from decision and related information |
| `day` | 日 — Day | integer/null | Same as above |
| `chamber` | 法廷（最高裁） — Bench (Supreme Court) | string/null | Same as above (including Grand Bench inference per Section 4.4) |
| `decision_type` | 裁判等種別 — Decision or related matter type | string/null | Same as above |
| `case_info_parse_status` | 裁判等情報の解析結果 — Parsing result of decision and related information | string | Syntactic and calendar parsing result produced by this project (separate from data provenance/manual overrides) |
| `case_info_source` | 裁判等情報の由来区分 — Source classification of decision and related information | string | `NDL原文`, `NDL原文補正`, `NDL原文分割`, `出版社目次補完（NDL未収録）` or `出版社目次補完（NDL一部補完）` |
| `ndl_search_bib_url` | NDLサーチ書誌リンク — NDL Search bibliographic link | string | Single-issue parent bibliographic URL from NDL Search (or bound-volume fallback per Section 4.2); native hyperlink in Excel |
| `ndl_search_article_url` | NDLサーチ雑誌記事索引リンク — NDL Search periodical article index link | string/null | Article URL from NDL Search; native hyperlink in Excel |
| `publisher_toc_url` | 出版社目次リンク — Publisher table-of-contents link | string/null | Publisher table-of-contents URL used for supplementation; native hyperlink in Excel |
| `hanrei_id` | hanrei_id（裁判所ウェブサイト） — hanrei_id (Courts website) | string/null | Matched ID on Japan's Courts website (duplicate registrations of the same decision consolidated to one by priority order) |
| `court_detail_url` | 裁判所ウェブサイト詳細リンク — Courts website detail page link | string/null | `https://www.courts.go.jp/hanrei/{hanrei_id}/detail{N}/index.html`; native hyperlink in Excel |
| `court_full_text_pdf_url` | 裁判所ウェブサイト全文PDFリンク — Courts website full-text PDF link | string/null | `https://www.courts.go.jp/assets/hanrei/hanrei-pdf-{hanrei_id}.pdf` (additional attachments are linked from `court_detail_url`); native hyperlink in Excel |
| `jftc_document_key` | jftc_document_key（審決等データベース） — jftc_document_key (JFTC Decisions Database) | string/null | Matched document key in the JFTC Decisions Database (derived from legacy `documentKey`) |
| `jftc_detail_url` | 審決等データベース詳細リンク — JFTC Decisions Database detail link | string/null | `https://snk.jftc.go.jp/DC005/{jftc_document_key}`; native hyperlink in Excel |
| `jftc_pdf_url` | 審決等データベースPDFリンク — JFTC Decisions Database PDF link | string/null | Attached PDF URL (at most one; `null` when unavailable); native hyperlink in Excel |

A `null` value in JSON is represented as a blank cell in Excel. Non-null strings must not be empty strings. Information sources and the processing party are distinct; structured columns derived from NDL Search values are also processing outputs of this project.

### 2.4 Sources of table-of-contents information

| `ndl_search_article_url` | `publisher_toc_url` | Source of table-of-contents information |
|---|---|---|
| Present | Absent | NDL Search |
| Absent | Present | Publisher website (Yuhikaku Online) |
| Present | Present | NDL Search (partially supplemented using publisher website) |

Rows where both URLs are `null` are not permitted. When both are present, the heading from NDL Search and the supplemented individual decision and related information are used.

`ndl_toc_raw` retains the unmodified article label from the original RDF only when `ndl_search_article_url` is present. Otherwise it is `null`; synthetic original text is not generated.

For Hyakusen, supplementation referring to Yuhikaku Online is based on the table of contents of the same edition as the target book. The publisher URL is `https://yuhikaku.com/list/lawlibrary/B` followed by the four-digit continuous issue number. When Yuhikaku Online is used solely to research entry numbers, `publisher_toc_url` is not set. Issue URLs, article URLs and rights URLs contained in the original RDF are distinguished from the search URLs used in data acquisition.

### 2.5 Data rows and entry numbers

One row represents a tuple of one listed decision (or related matter), one `hanrei_id` (at most one per slot), and one `jftc_document_key`.

- When a single article covers multiple decisions or related matters, separate rows are created corresponding to consecutive circled numbers (`①`, `②`, `③`, ..., up to `⑳`) at the end of `entry_no`. When splitting a multi-case article in pure-NDL series other than `判例百選`, `①`, `②`, `③`, ... are likewise assigned in `entry_no`.
- At most one canonical `hanrei_id` (consolidated per Section 2.6 priority order) is assigned per entry slot.
- When a single article/slot covers multiple distinct JFTC decisions, orders or court rulings (`jftc_document_key`), separate rows are emitted per `jftc_document_key` while preserving `entry_no` and all `hanrei_id`-related fields. When a slot matches both one `hanrei_id` and one `jftc_document_key`, both are recorded on the same row.
- Listed decisions without a `hanrei_id` or `jftc_document_key` are retained as independent rows. Distinct entry slots are not merged even if their decision notation is identical. The order of entry slots does not change depending on whether an ID is present.
- When a slot expands into multiple rows, every row in that slot must carry a unique non-null `jftc_document_key` (never mixed with `null`). Across the entire dataset, every distinct `hanrei_id` must map consistently to a single `court_detail_section`, and every distinct `jftc_document_key` must map consistently to a single `jftc_pdf_url`.

The tuple (`series`, `ndl_search_bib_url`, `ndl_search_article_url`, `entry_no`, `hanrei_id`, `jftc_document_key`) must be unique (in addition, for rows with a non-null `entry_no`, (`series`, `ndl_search_bib_url`, `entry_no`, `hanrei_id`, `jftc_document_key`) must also be unique). Duplicate articles, missing slots, orphaned references or unrecorded primary-sheet articles from the intermediate Excel workbook cause generation to stop.

For Hyakusen, `entry_no` uses the order confirmed from the original table of contents. However, only for identified entry slots whose publication order could not be confirmed and for which ascending numeric ID numbering was separately approved, that approved numbering is used; this does not represent the actual order in the original table of contents. The generator does not infer numbering and uses the confirmed order recorded in the supplementary JSON.

Output order is: `series` (order defined in Section 2.2), `publication_period` (ascending, with `YYYY-上` before `YYYY-下`), `issue` (ascending integer; `volume_issue` ascending when `issue` is `null`), article order recorded in `supplement.json`, slot order, and ascending `jftc_document_key` within the same slot (`null` last).

### 2.6 hanrei_id and jftc_document_key

The case ID in the case law search service (裁判例検索) on Japan's Courts website is stored as a string representing a positive integer without leading zeros.

When there is no match, the value is `null`. A `null` value does not mean that the case itself does not exist.

For each `hanrei_id`, both `court_detail_url` (using its authoritative section `detail2`–`detail8`) and `court_full_text_pdf_url` are provided (where separate attachment PDFs exist, follow `court_detail_url`):

```text
https://www.courts.go.jp/hanrei/{hanrei_id}/detail{N}/index.html
https://www.courts.go.jp/assets/hanrei/hanrei-pdf-{hanrei_id}.pdf
```

Matching and recording of `hanrei_id` follow these rules:

- **Content verification required**: IDs are never assigned solely by matching decision date and court. Each candidate is verified against official Courts website metadata (Supreme Court records, detail pages, and opening pages of court PDFs where summaries are absent). Ambiguous cases are left as `null` (held) rather than guessed.
- **Duplicate IDs for the same decision**: When the Courts website registers the exact same decision across multiple sections, it is consolidated to a single canonical ID in priority order `detail2` (Supreme Court) > `detail8` (IP High Court) > `detail3` (High Court) > `detail4` (Lower Courts) > `detail5` (Administrative) > `detail6` (Labor) > `detail7` (IP); ties within the same section are broken by smallest numeric `hanrei_id`.
- **Same-day companion decisions**: When multiple substantively identical companion cases are decided on the same day by the same bench (e.g., a Minshu/Keishu lead decision alongside Shumin/Shukei companion decisions), articles citing multiple decisions (including "他") or confirmed via publisher listings as covering multiple cases are split with explicit per-slot `toc_case_info`; single-decision citations map to the Minshu/Keishu lead decision.
- **Exclusion of review rationale**: Rationale for matched, non-listed, out-of-scope, corrected and held entries is not included in the distribution JSON/Excel (`schema_version: 6`).
- **JFTC Decisions Database mappings**: `jftc_document_key` stores the canonical document ID (including percent-encoded forms where present in the official database) only after substantive content verification, together with `jftc_detail_url` (`https://snk.jftc.go.jp/DC005/{jftc_document_key}`) and `jftc_pdf_url` (actual attached PDF URL, or `null` when unavailable). Mappings are not expanded to same-day companion cases involving different parties.

### 2.7 JSON format

JSON and Manifest files must be UTF-8 without BOM, use LF line endings with a single trailing LF, and contain no extra whitespace. Non-ASCII characters are preserved directly except where JSON string escaping is required, and separators have no spaces. gzip output is generated with `gzip.compress(..., compresslevel=9, mtime=0)`. The header must be `1f8b08000000000002ff` (DEFLATE, no extra fields or embedded filename, `mtime=0`, `XFL=2`, `OS=255`), containing only a single member with valid CRC32 and ISIZE. Trailing members, padding or any extra bytes are not permitted.

Top-level fields are:

| Field | Contents |
|---|---|
| `schema_version` | Schema version number (integer, currently 6) |
| `data_version` | Data version number (positive integer from the supplementary JSON) |
| `creator` | Data creator |
| `license` | License and its scope |
| `series_catalog` | Definition array of the five covered series |
| `sources` | Information sources and processing performed |
| `rows` | Array of table-of-contents rows |

`creator` is `piccoripico`. `license` contains `id` (`CC-BY-4.0`), `url` and `scope`. CC BY 4.0 applies to the processing and supplementation carried out by this project; NDL-authored bibliographic and periodical article index data obtained from NDL Search is subject to the [National Diet Library Website Terms of Use](https://www.ndl.go.jp/sitepolicy/terms), and data obtained from the JFTC Decisions Database is subject to the [Japan Fair Trade Commission Website Usage Guide](https://www.jftc.go.jp/kiyaku/) (both based on Public Data License v1.0 / PDL1.0, compatible with CC BY 4.0). Where the public dataset of the separate project [piccoripico/jftc-shinketsu-db](https://github.com/piccoripico/jftc-shinketsu-db) is referred to for JFTC Decisions Database matching, CC BY 4.0 applies to that dataset's processed and corrected portion as well (the referenced release version is documented in each Release). No rights are granted over the underlying sources themselves.

Each element of `series_catalog` contains `series`, `commentary_type`, `publisher`, `source_publication`, `ndl_bib_id` and `ndl_identifier`, ordered as in Section 2.2.

`sources` contains `title`, `provider`, `source_url` and `transformations` for each source. The NDL Search and JFTC Decisions Database entries also include `terms_url`.

| Service name (`title`) | Provider (`provider`) | `source_url` | `terms_url` |
|---|---|---|---|
| 国立国会図書館サーチ（NDLサーチ） | 国立国会図書館 | https://ndlsearch.ndl.go.jp/ | https://www.ndl.go.jp/sitepolicy/terms |
| 有斐閣Online | 有斐閣 | https://yuhikaku.com/ | (none) |
| 裁判例検索 | 裁判所 | https://www.courts.go.jp/hanrei/search2/index.html | (none) |
| 公正取引委員会審決等データベース | 公正取引委員会 | https://snk.jftc.go.jp/ | https://www.jftc.go.jp/kiyaku/ |

`transformations` describes the processing applied to each source.

Unknown fields, duplicate keys, type mismatches and non-finite numbers are not permitted.

### 2.8 Manifest

The structure of `manifest.json` is:

| Field | Contents |
|---|---|
| `schema_version` | JSON schema version number (currently 6) |
| `data_version` | JSON data version number |
| `payload.file` | gzip filename (`hanrei-publications-toc-list.json.gz`) |
| `payload.gzip_bytes` | Compressed byte size |
| `payload.json_bytes` | Uncompressed byte size |
| `payload.sha256` | SHA-256 of the gzip file |

### 2.9 Excel format

The workbook contains a single sheet named `判例解説刊行物目次リスト`, with columns ordered as in Section 2.3 (30 columns).

The header row is frozen and an auto-filter is enabled. For the seven link columns (columns 22–24, 26–27, 29–30), non-null URLs are stored as native Excel hyperlinks (display text equal to each column header, no formulas, within Excel's 65,530 hyperlinks-per-sheet limit); all other columns preserve exact JSON string, integer and `null` values. Sources and licenses are stated in the Release notes.

## 3. Input data

### 3.1 File structure

| File | Role name | Contents |
|---|---|---|
| `inputs/ndl-hyakusen.rdf.gz` | `rdf_hyakusen` | Losslessly gzip-compressed original RDF for Bessatsu Jurist (Hyakusen) |
| `inputs/ndl-watch.rdf.gz` | `rdf_watch` | Losslessly gzip-compressed original RDF for Shin Hanrei Kaisetsu Watch |
| `inputs/ndl-remarks.rdf.gz` | `rdf_remarks` | Losslessly gzip-compressed original RDF for Shiho Hanrei Remarks |
| `inputs/ndl-hoso-jiho.rdf.gz` | `rdf_hoso_jiho` | Losslessly gzip-compressed original RDF for Hoso Jiho |
| `inputs/ndl-jurist.rdf.gz` | `rdf_jurist` | Losslessly gzip-compressed original RDF for Jurist |
| `inputs/supplement.json` | `supplement` | Table-of-contents supplementation, entry numbers, `hanrei_id` (with detail section) and `jftc_document_key` mappings |
| `inputs.lock.json` | — | Filenames, byte sizes and SHA-256 digests of the six files above |

Each `.rdf.gz` file losslessly compresses the unmodified DC-NDL (RDF) version 3 export bytes obtained from NDL Search using `gzip.compress(..., compresslevel=9, mtime=0)`, conforming to the same single-member gzip header contract as Section 2.7. The decompressed XML bytes must remain completely unmodified from the original export.

`inputs.lock.json` has `file`, `bytes` and `sha256` under each of the six role keys and verifies the stored bytes of each compressed RDF file and `supplement.json`. Research materials are not required for building.

### 3.2 Supplementary JSON

Top-level fields are `data_version` and `entries`.

`entries` is an array of all covered articles across all five series, ordered by series, publication period, issue and publication order (full-listing model). Every primary-sheet article in the intermediate Excel workbook must be explicitly listed; any unrecorded primary-sheet article, duplicate article or orphaned reference causes generation and verification to stop.

Note that `inputs/supplement.json` is a cumulative master covering all volumes in the current release and retains all previously confirmed entries (past snapshots are preserved in Git commit history and release tags).

Each article entry has:

| Field | Contents |
|---|---|
| `series` | Series name from Section 2.2 |
| `ndl_search_bib_url` | NDL Search bibliographic URL |
| `ndl_search_article_url` | NDL Search periodical article index URL (`null` for publisher-added articles) |
| `entry_no` | Article-level entry number (required for publisher-added articles; nullable for unresearched NDL articles) |
| `toc` | Supplemented heading when no NDL table of contents exists |
| `publisher_toc_url` | Publisher table-of-contents URL used for supplementation (`null` if none) |
| `cases` | Array of individual listed decisions/matters (one or more) |

`toc` is `null` when `ndl_search_article_url` is present; otherwise it is an object containing only `toc_heading`.

Each element of `cases` corresponds to one row of distribution data and has:

| Field | Contents |
|---|---|
| `entry_no` | Entry number for the individual decision/matter (string or `null`) |
| `toc_case_info` | Supplemented, split or overridden decision/matter information (string or `null`) |
| `hanrei_id` | Matched `hanrei_id` or `null` |
| `court_detail_section` | Courts website section number (integer `2`–`8`) or `null` (must match presence of `hanrei_id`) |
| `jftc_document_key` | Matched JFTC Decisions Database document ID or `null` |
| `jftc_pdf_url` | Actual JFTC attached PDF URL or `null` (must be `null` when `jftc_document_key` is `null`) |

The relationship between `toc_case_info` and `publisher_toc_url` follows three categories:

1. **Publisher-added article** (`ndl_search_article_url` is `null`): `toc`, `publisher_toc_url`, `entry_no` and non-empty `toc_case_info` on every slot are all required.
2. **NDL article partially supplemented from publisher** (both `ndl_search_article_url` and `publisher_toc_url` non-null): `toc` must be `null`, and non-empty `toc_case_info` is required on every slot.
3. **Pure-NDL article** (`ndl_search_article_url` non-null, `publisher_toc_url` `null`): `toc` must be `null`. When using the single NDL-extracted citation and structured fields directly, every slot has `toc_case_info: null`. Only when splitting a pure-NDL multi-case article (`①`–`⑳`) or overriding a source typo may non-empty `toc_case_info` be specified on every slot without fabricating a `publisher_toc_url`.

When splitting a multi-case article, all slots and their individual decision information must be explicitly listed. Each slot may hold at most one canonical (`hanrei_id`, `court_detail_section`) pair. When a slot expands into multiple rows, every row must have a unique non-null `jftc_document_key` and non-null and `null` values must not coexist.

Bibliographic fields and original table-of-contents text obtainable from NDL Search are not duplicated in `supplement.json`.

## 4. Formatting data from NDL Search

### 4.1 Reading RDF and scope filtering

Each `.rdf.gz` file is verified for single-member gzip integrity, decompressed, and decoded as UTF-8 (`utf-8-sig` to support BOM). Consecutive `rdf:RDF` documents (with XML declarations stripped) are parsed inside a virtual root element. Direct children of the virtual root must be one or more `rdf:RDF` elements only, and each record must contain exactly one `BibResource` and one `BibAdminResource`.

Parent key, URL, NDLBibID, title, volume, issued date, rights URL, `hasPart` URL/label/comment/order and direct table-of-contents entries are retained.

Parent and article URLs must consist of `https://ndlsearch.ndl.go.jp/books/` followed by a single non-empty ID path segment with no query string. That ID (without fragment) is used as the identifier key. Duplicate articles are merged while retaining all parent-article reference edges within the filtered scope.

Missing or invalid required URLs, missing (or whitespace-only) parent titles, article labels or volume comments, duplicate parent keys within a series, or conflicting original text/URL/comment for the same article key raise an error.

For general legal periodicals, the following filters exclude unrelated monographs and general articles:

| Series | Parent filter | Article (corner) filter |
|---|---|---|
| `判例百選` | All | All |
| `新・判例解説Watch` | All | All |
| `私法判例リマークス` | All | All |
| `最高裁判所判例解説（法曹時報）` | `NDLBibID = 000000021780` | Articles satisfying any of:<br>(1) Label contains `判例解説` (including `最高裁判所判例解説`, variant `最髙裁判所判例解説`, `最高裁判例解説`), or starts with `民事関係` or `刑事関係`<br>(2) Label ends with a parenthesized Supreme Court citation containing a specific date (e.g., `(最判昭和53.12.21)`, `(最決平成2.11.16)`, `(最高裁判決平成6.11.29)`, `(平成10.11.4最高裁決定)`, including trailing unclosed parentheses caused by NDL truncation)<br>(3) Label starts with `【最高裁判決...】` or `【最高裁決定...】` |
| `最高裁時の判例（ジュリスト）` | `NDLBibID = 000000011053` | Label starts with `<時の判例>`, `時の判例`, `最高裁時の判例`, `最高裁 時の判例`, `最高裁大法廷時の判例`, `最高裁大法廷 時の判例` or `最高裁 大法廷 時の判例` (excluding `下級審・時の判例` and non-corner occurrences such as `近時の判例`) |

### 4.2 Identifying publications and issues

Among a target article's parent links, a parent matching the series' single-issue volume pattern is prioritized, and its ID serves as the group identifier. Distinct comments linked to the same single-issue parent ID are unified to the first-seen comment as the display key while preserving original comments in the reference sheet.

| Series | Single-issue parent volume pattern | `issue` | `publication_period` | `publication_title` rule |
|---|---|---|---|---|
| `判例百選` | `(?:[0-9]+巻[0-9]+号)?\(通号\s*([0-9]+)\)\s*([0-9]{4})年([0-9]{1,2})月` | Continuous issue (integer) | `YYYY-MM` | Extract from trailing ` (Title ; Section)` or ` (Title)` in article labels when consistent across the issue or explicitly named in another article; retain single non-case label as reference |
| `新・判例解説Watch` | `([0-9]+)巻\s*([0-9]{4})年([0-9]{1,2})月` | Volume number (integer) | `YYYY-MM` | `新・判例解説Watch {issue}巻` |
| `私法判例リマークス` | `\(([0-9]+)\):([0-9]{4})\.(上\|下)` | Issue number (integer) | `YYYY-上` / `YYYY-下` | `私法判例リマークス {issue}号` |
| `最高裁判所判例解説（法曹時報）` | `([0-9]+)巻([0-9]+)号\s*([0-9]{4})年([0-9]{1,2})月` | `null` | `YYYY-MM` | `法曹時報 {vol}巻{no}号` |
| `最高裁時の判例（ジュリスト）` | `([0-9]+)号\s*([0-9]{4})年([0-9]{1,2})月(?:[0-9]{1,2}日(?:(?:/\|-[0-9]{4}年[0-9]{1,2}月)[0-9]{1,2}日)?)?` or `\(通号\s*([0-9]+)\)\s*(?:\(_L\)\s*)?([0-9]{4})(?:年([0-9]{1,2})月\|\.([0-9]{1,2})\.[0-9]{1,2}(?:/[0-9]{1,2})?)` | Issue number (integer) | `YYYY-MM` | `ジュリスト {issue}号` |

In principle, every primary-sheet article must resolve uniquely to a single-issue parent, and bound/range volumes are never guessed as single issues. However, solely for `最高裁判所判例解説（法曹時報）` when no single-issue parent exists (for example, 1984 volume 36, which has only bound-volume parents in NDL Search), a conditional bound-volume fallback applies if and only if all four conditions hold:

1. Exactly one linked parent matches the bound-volume pattern (e.g., `([0-9]+)\(([0-9]+)\)-\1\(([0-9]+)\)\s*([0-9]{4})([0-9]{2})00-\4([0-9]{2})00`)
2. The article's volume comment uniquely yields volume, issue number and year-month (`([0-9]+)\(([0-9]+)\)[\s:]+([0-9]{4})\.([0-9]{1,2})`)
3. The comment's volume equals the bound-volume parent's volume, and both its issue number and year-month fall within the parent's start–end range
4. The bound-volume parent's URL is stored in `ndl_search_bib_url`, while grouping, `publication_title` (`法曹時報 {vol}巻{no}号`) and `publication_period` (`YYYY-MM`) are constructed at the individual issue level from the comment

Whenever a single-issue parent exists, it always takes precedence. Explicit contradiction between an article comment and its resolved parent, failure of a primary-sheet article to satisfy the single-issue or fallback rules, or display-key collision between distinct issue groups within the same series causes processing to stop. Discrepancies on non-primary reference items keep the original comment and record a warning. Non-primary items without a single-issue parent are grouped by original comment.

### 4.3 Extracting table-of-contents information

A string is recognized as a decision/matter citation candidate if, after normalization, it contains either (a) a known Japanese era (including single-character abbreviations) or four-digit Gregorian year with a complete month/day date (dot-separated, middle-dot-separated, mixed 年+dot, double-dot or kanji 年月日), or (b) a court/authority/bench/decision-type cue together with a date-like numeric sequence. Misspelled eras meeting (b) and explicit dates without an authority name are recognized. Edition notes, monthly section headers and indexes are excluded.

Candidate extraction rules by series:

1. **All series (highest priority)**: Extract candidates from half-width or full-width square brackets (`[...]`, `［...］`, including the closing-bracket typo `[...】`) in the article label.
2. **Additional rule for `新・判例解説Watch`** (when no square-bracket candidate exists): Extract a trailing parenthesized citation `(...)` if it is a citation candidate (e.g., `...(名古屋高裁平成28年8月2日決定)`).
3. **Additional rules for `最高裁判所判例解説（法曹時報）`** (when no square-bracket candidate exists): After stripping trailing commentary-series notes (including nested parentheses such as ` (最高裁判所判例解説(...))` / ` (最髙裁判所判例解説...)`), check in order:
   - Leading citation at the start of the body (including lenticular-bracket form `【最高裁判決平成7.4.19三小判】`, `民事関係 平成14.1.22,3小判 ...`, `民事関係 平成15年7.11,2小判 ...`, `民事関係 平成18・7・21,2小判 ...`, `民事関係 平成20.1.24小判 ...`, `民事関係 平成13.2.13、1.三小判 ...`, `最高裁判決平成6.2.22 ...`, `民事関係 平成12.12.14 第一小法廷判決 ...`)
   - Parenthesized citation `(...)` in the body (using the last match if multiple)
   - Unclosed trailing parenthesis `(...` resulting from NDL title-length truncation
4. **Additional rules for `最高裁時の判例（ジュリスト）`** (when no square-bracket candidate exists): Check in order:
   - Trailing segment after `--` when it is a Supreme Court citation candidate (e.g., `--最二小判平成16.11.5`, `--(最高裁判決平成9.11.28)`, `--最高裁第二小法廷判決平成11.10.22`)
   - Colon-delimited ` : ` segment containing `最高裁` + date + bench/type (optionally followed by case number and reporter citation, e.g., ` : 最高裁平成26年2月14日第二小法廷判決 平成23年(受)第603号,...`), extracting only the decision citation portion
   - Parenthesized citation `(...)` (last match)
   - Unbracketed trailing Supreme Court citation (e.g., `... 最高裁決定平成11.2.17`)

`toc_heading` is produced by removing only the following spans and trimming surrounding whitespace and residual delimiters (`--`, ` : `), while preserving all other parenthetical text (such as statutory amendment notes):

- Recognized citation span(s) (and trailing case number/reporter details in colon-delimited Jurist entries)
- Confirmed trailing book/section suffixes (`判例百選` and `私法判例リマークス`)
- Trailing commentary-series notes in `最高裁判所判例解説（法曹時報）` (including nested parentheses)
- Leading corner prefixes (including numbered forms such as `民事関係(24)`, `刑事関係(1)`, `最高裁判所判例解説(平成11年2月分)刑事関係(2)`, `: 平成22年3月分 刑事関係` in Hoso Jiho, and `最高裁時の判例 民事` etc. in Jurist) and trailing division suffixes ` : 民事` / ` : 刑事` in Jurist

Articles containing at least one citation candidate are included in the primary sheet of the intermediate Excel workbook. Recognition and parsing are separate; unparseable candidates are retained. Direct table-of-contents items without article IDs are retained in the reference sheet.

Multiple candidates are joined in original order with ` / `. Multiple candidates (including multiple dates within a single bracket) leave structured fields blank and record a warning without arbitrarily picking one.

### 4.4 Parsing decision and related information

Only on the analysis copy, full-width digits, full-width periods and full-width slashes are converted to ASCII, consecutive Unicode whitespace is collapsed to a single ASCII space, and leading/trailing whitespace is stripped. Spaces and boundary punctuation (commas, ideographic commas, extraneous dots) between authority, date, bench, division and decision type are tolerated. Internal spaces inside authority names are preserved, and original text fields are never modified.

Distinguished from multi-case ` / ` (surrounded by spaces), any leading `non-whitespace/` prefix (e.g., `判決/最高裁判所第一小法廷平成22.6.17`, `排除措置命令・課徴金納付命令/公正取引委員会令和6.10.31`, `公表文/公正取引委員会令和1.10.25`) is unconditionally split into a prefix-type candidate and the authority/date remainder regardless of whether the left side is a known decision type. Known types are adopted; unknown prefixes leave `decision_type` blank with `種別未判定` and are never concatenated into `authority`.

#### Decision date

Meiji, Taisho, Showa, Heisei and Reiwa (and their one-character abbreviations `明`, `大`, `昭`, `平`, `令`) with `元` or an integer year, or a four-digit Gregorian year with month and day, are parsed. Dual notations such as `令和1(2019).6.28` or `2019(令和1).12.16` are parsed using the primary year notation. Accepted date formats include dot-separated, kanji 年月日, middle-dot-separated (`平成18・7・21`), mixed 年+dot (`平成15年7.11`, `平成元年.12.15`), double-dot (`平成21..4.24`), and an extraneous `日` immediately following a dot-separated day (`令和4.3.10日判決`). `元` equals 1.

| Era | Offset added to era year |
|---|---:|
| 明治 (Meiji) | 1867 |
| 大正 (Taisho) | 1911 |
| 昭和 (Showa) | 1925 |
| 平成 (Heisei) | 1988 |
| 令和 (Reiwa) | 2018 |

Gregorian-only dates leave `era` and `era_year` blank.

Calendar validity and era date boundaries are checked; invalid dates retain source-derived values and record a warning. Meiji dates earlier than Meiji 6 (1873) are flagged as unverified calendar. Era start dates are Taisho `1912-07-30`, Showa `1926-12-25`, Heisei `1989-01-08` and Reiwa `2019-05-01`.

For a recognized single citation where the typo `平和` immediately precedes a complete Japanese-era date, `平和` is corrected to `平成` only during parsing and `元号補正（平和→平成）` is recorded alongside any other warnings. Multiple citations and other typos are not corrected.

#### Courts and authorities

Supreme Court (`最高裁判所` / `最高裁`), Great Court of Judicature (`大審院`), District/High/Family/Summary Courts and their abbreviations and branch notations (including `知財高裁` / `知的財産高裁`) are recognized.

For searchability and alignment with Japan's Courts website, structured `court` and `authority` values are mechanically normalized to formal names (while preserving raw text verbatim in `ndl_toc_raw` and `toc_case_info`):

- Courts: `最高裁` → `最高裁判所`, `知財高裁` / `知的財産高裁` → `知的財産高等裁判所`, and abbreviated stems `地裁` → `地方裁判所`, `高裁` → `高等裁判所`, `家裁` → `家庭裁判所`, `簡裁` → `簡易裁判所` (retaining branch names, e.g., `静岡地裁浜松支部` → `静岡地方裁判所浜松支部`; `大審院` unchanged)
- Non-court authorities: `公取委` → `公正取引委員会`, `裁判官弾劾裁` → `裁判官弾劾裁判所`

The following abbreviations are split into formal court name, bench (where applicable) and decision type:

- Supreme Court abbreviations: `最判`, `最決`, `最大判`, `最大決`, `最一小判`–`最三小判`, `最一小決`–`最三小決`, `最1小判`–`最3小判`, `最1小決`–`最3小決`, `最小判`, `最小決`, `大判`, `大決`, `一小判`–`三小判`, `一小決`–`三小決`, `1小判`–`3小判`, `1小決`–`3小決`, `小判`, `小決` (including prefixed forms such as `最高裁二小判` and stray leading item numbers such as `1.三小判`)
- Lower court abbreviations: `[place][高地家簡][判決]` (e.g., `東京高判` → `東京高等裁判所` + `判決`, `大阪地決` → `大阪地方裁判所` + `決定`)

Forms where decision type precedes the date (`最高裁判決平成8.8.28`, `最高裁第二小法廷判決平成11.10.22`) and date-first forms (`平成14.3.28最高裁判決`, `平成14.1.22,3小判`) are also parsed.

Supreme Court benches (`大法廷`, `第一小法廷`, `第二小法廷`, `第三小法廷` and their Arabic-numeral/abbreviated variants) are normalized and placed in `chamber` whether they appear before or after the date. When the court name is omitted and only a Supreme Court-specific bench is given, or when the court name is omitted in the two Research Official commentary series (`最高裁判所判例解説（法曹時報）`, `最高裁時の判例（ジュリスト）`), `court` is filled with `最高裁判所`. When the bench is omitted under the `最高裁大法廷時の判例` corner (with or without spaces), `chamber` is filled with `大法廷`.

Fair Trade Commission, Environmental Dispute Coordination Commission, National Tax Tribunal, explicit commissions/commissioners/agencies/tribunals (`委員会`, `委員`, `庁`, `審判所`) and the Judge Impeachment Court are stored in `authority`. Unknown names are not guessed and record a warning. Missing authority names also record a warning.

#### Decision or related matter type

The following 22 types are recognized:

- Courts: `判決`, `決定`, `中間判決`, `命令`, `審判`, `和解`, `判定`
- Administrative agencies, etc.: `裁決`, `勧告審決`, `審判審決`, `排除措置命令`, `排除措置命令・課徴金納付命令`, `同意審決`, `勧告`, `確約認定`, `審決`, `課徴金納付命令`, `責任裁定`, `審査結果`, `事前相談`, `確約計画の認定`, `事件審査`

Notations representing publication acts rather than procedural/review types (`公表`, `公表文`, `発表`, etc.) are not adopted; `decision_type` is left blank with `種別未判定`.

The following four minor notation variations are parsed as their canonical decision types (preserving original text):

1. Single-character abbreviation `判` / `決` immediately following a Supreme Court bench (e.g., `令和4.4.28第一小法廷判` → `判決`)
2. Space-separated outcome word `棄却` immediately following a decision type (e.g., `平成10.3.24最高裁第三小法廷判決 棄却` → `判決`)
3. Stray trailing closing parenthesis `)` after a decision type (e.g., `令和4.7.19第三小法廷判決)` → `判決`)
4. Extraneous `日` immediately following a dot-separated day (e.g., `判決/大阪地方裁判所令和4.3.10日判決` → `判決`)

Explicit civil/criminal division names of lower courts and the Great Court of Judicature are stripped from `decision_type` while preserving original text. Conflicts between prefixed, abbreviated and trailing types, unknown types, or missing types leave `decision_type` blank and record a warning. Trailing standalone `他` is separated and flagged.

#### Decision and related information supplemented from publisher websites

Short-form decision strings follow `[abbreviated court/authority][era][year][・ or .][month][・ or .][day]`, supporting Supreme Court (`最一小`, `最二小`, `最三小`, `最大` → `最高裁判所` + bench), Great Court of Judicature (`大`, `大一〜五民/刑`, `大民連` → `大審院`), IP High Court (`知財高` → `知的財産高等裁判所`), lower courts (`地`/`高`/`家`/`簡` and branches, e.g., `名古屋高金沢支判` → `名古屋高等裁判所金沢支部` + `判決`, `東京家八王子支審` → `東京家庭裁判所八王子支部` + `審判`), trailing `判`/`決`/`審` → `判決`/`決定`/`審判`, and Fair Trade Commission (`公取委` → `公正取引委員会`) categories (`排除措置命令`, `課徴金納付命令`, `審判審決`, `勧告審決`, `確約認定`, `相談事例`, `企業結合事例`, flagging `裁判所以外の機関`), normalizing all court and authority names to formal names. Months 1–12, days 1–31 and calendar/era consistency are checked; unknown formats stop processing.

#### Parsing result

Clean parsing without warnings yields `解析成功（警告なし）`. Unparseable syntax leaves all structured fields blank with `書式未判定`. Multiple candidates, undetermined or missing courts/authorities/types, non-court authorities, invalid calendar dates or era-period mismatches, presence of other decisions, and era typo corrections are displayed in the parsing result column. Multiple warnings are joined with full-width semicolons (`；`).

Clean parsing does not guarantee the substantive accuracy of table-of-contents information or `hanrei_id` mappings. Structured fields derived from NDL Search for single decisions are preserved from the intermediate Excel workbook through the final Excel and JSON outputs.

### 4.5 Intermediate Excel workbook

Formatted NDL Search results across all five series are generated as `ndl-toc-list-intermediate.xlsx`.

| Sheet name | Contents |
|---|---|
| 判例解説刊行物目次リスト | Formatted target articles containing decision/matter information (21 columns) |
| 参考_書籍・号一覧 | Publications/issues per series and identification bases (10 columns) |
| 参考_目次・記事一覧 | TOC information for all in-scope articles (8 columns) |
| 参考_親書誌一覧 | Original metadata of in-scope parent bibliographic records (9 columns) |
| 参考_親書誌と記事の対応 | Parent-article reference edges, original reference order and volume comments (5 columns) |
| 参考_直接目次 | Direct table-of-contents entries without article identifiers (6 columns) |

All in-scope references and original text are preserved without splitting rows even when individual decisions are abbreviated. Articles are identified by their NDL Search article index URL (`ndl_search_article_url`). No explanation sheet is included; acquisition procedures are documented in this specification and input hashes are managed in the input lock file.

The intermediate Excel workbook is a build artifact and must not be hand-edited. It is excluded from Releases.

## 5. Data generation

### 5.1 Development environment

Use Python and the dependencies listed in `requirements.txt`.

Development and build environment: Python 3.14, openpyxl 3.1.5, et_xmlfile 2.0.0. Record the exact Python version, OS, and zlib build and runtime versions at release build time.

For text file I/O (such as RDF and JSON) in source and test code, specify UTF-8 explicitly rather than relying on OS or locale defaults. Use `utf-8-sig` when reading RDF so that UTF-8 with BOM is also handled. Binary I/O preserves raw bytes.

```sh
python -m venv .venv
```

Activate the virtual environment:

- Windows PowerShell: `.venv\Scripts\Activate.ps1`
- macOS/Linux: `source .venv/bin/activate`

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

### 5.2 Build

Save any existing outputs elsewhere, prepare an empty `dist/` directory, and run in the following order. The six current inputs and input lock obtained from Git can be used as-is.

```sh
python -c "from pathlib import Path; Path('dist').mkdir(exist_ok=True)"
python build_ndl.py --inputs inputs dist/ndl-toc-list-intermediate.xlsx
python generate.py
python verify.py
```

| Script | Processing |
|---|---|
| `build_ndl.py` | Generates the intermediate Excel workbook from the five series `.rdf.gz` files |
| `generate.py` | Verifies the input lock and every cell of the intermediate Excel workbook against fresh RDF parsing, then merges the actual intermediate Excel workbook with `supplement.json` to generate distribution outputs |
| `verify.py` | Independently verifies inputs and generated outputs |
| `verify_ndl.py` | Used for independent verification of NDL Search-derived data |

Stage 1 can be executed even if `supplement.json` is incomplete. Stage 2 requires only the six input files and input lock in this repository; neither network access nor external release files (such as `jftc-shinketsu-db`) are required for regeneration.

When running `generate.py`, only the intermediate Excel workbook may exist in the output directory. Existing outputs are never overwritten. The completed `dist/` contains four files.

The output directory can be changed with `--output`. Save any existing `repeat/` directory elsewhere and ensure it is empty before running.

```sh
python -c "from pathlib import Path; Path('repeat').mkdir(exist_ok=True)"
python build_ndl.py --inputs inputs repeat/ndl-toc-list-intermediate.xlsx
python generate.py --output repeat
python verify.py --output dist --reproduce-with repeat
```

For reproducibility verification, specify `dist/` and `repeat/` freshly generated in the same environment. Do not overwrite existing published artifacts; store them separately.

Placement of output files requires an environment that supports creating hard links within the same filesystem. Execution stops in environments that do not support this.
## 6. Data updates

### 6.1 Obtaining original data from NDL Search

Export from National Diet Library holdings using **uncollapsed search results (without applying the "雑誌記事等" material-type filter)** in **DC-NDL (RDF) version 3 format with max records set to 5000**. Confirm that total hits are below 5,000 so no records are truncated.

| Series | Detail-search criteria | Destination (losslessly gzip-compressed) |
|---|---|---|
| `判例百選` | Library: NDL; Call number: `Z2-56` | `inputs/ndl-hyakusen.rdf.gz` |
| `新・判例解説Watch` | Library: NDL; Call number: `Z71-V916` | `inputs/ndl-watch.rdf.gz` |
| `私法判例リマークス` | Library: NDL; Call number: `Z2-1852` | `inputs/ndl-remarks.rdf.gz` |
| `最高裁判所判例解説（法曹時報）` | Library: NDL; Call number: `Z2-95` | `inputs/ndl-hoso-jiho.rdf.gz` |
| `最高裁時の判例（ジュリスト）` | Library: NDL; Call number: `Z2-55` | `inputs/ndl-jurist.rdf.gz` |

Compress each unmodified `.rdf` export deterministically with `gzip.compress(..., compresslevel=9, mtime=0)`:

```sh
python -c "import gzip, sys; from pathlib import Path; Path(sys.argv[2]).write_bytes(gzip.compress(Path(sys.argv[1]).read_bytes(), compresslevel=9, mtime=0))" raw.rdf inputs/ndl-hyakusen.rdf.gz
```

Only NDL-authored bibliographic records (`R100000002`) and periodical article index records (`R000000004`) are used in distribution outputs; third-party metadata (such as JPRO) is not incorporated into distribution outputs. Record the NDL data retrieval date in each Release. Automated API calls and scraping of publisher websites are not performed by scripts in this repository.

### 6.2 Updating supplementary data

For newly added issues and articles, verify missing TOC items (Hyakusen), entry numbers, individual decision details, Courts website Case Law Search mappings (`hanrei_id` and `court_detail_section`), and JFTC Decisions Database mappings (`jftc_document_key` and `jftc_pdf_url`), and update `inputs/supplement.json` as a cumulative master retaining previously confirmed entries (historical raw data and supplementary JSON snapshots are managed via Git commits and tags). For JFTC Decisions Database matching, verify each entry by substantive content against the official JFTC website or the public dataset [piccoripico/jftc-shinketsu-db](https://github.com/piccoripico/jftc-shinketsu-db), and record the referenced release version in the Release notes.

When a previously supplemented article is later indexed in NDL Search, confirm that it is the same article, set `ndl_search_article_url`, set `toc` to `null`, and remove the obsolete supplemented fields.

Independently verify newly added primary-sheet articles in the intermediate Excel workbook, adoption of reference articles, publisher TOC editions, entry numbers, `hanrei_id` assignments and parsing results of any new citation formats. Do not apply unverified mappings, automatic merges based on ambiguous title matching, or unreviewed reuse of prior verification results.

### 6.3 Input lock and version numbers

After modifying input data, verify the contents and update `inputs.lock.json`.

Byte sizes and SHA-256 digests can be checked with the following command:

```sh
python -c "import hashlib; from pathlib import Path; files=['ndl-hyakusen.rdf.gz','ndl-watch.rdf.gz','ndl-remarks.rdf.gz','ndl-hoso-jiho.rdf.gz','ndl-jurist.rdf.gz','supplement.json']; print([(p.name, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()) for p in (Path('inputs')/f for f in files)])"
```

Repository and release versions are managed uniformly with Semantic Versioning Git tags (`vMAJOR.MINOR.PATCH`, e.g., `v3.0.0`):

- `MAJOR`: incompatible data structure changes that increment `schema_version`, or major overhauls of coverage policy or naming
- `MINOR`: periodic data updates (such as adding new issues or articles) or feature additions
- `PATCH`: bug fixes, minor corrections to existing data, or updates to documentation or helper scripts

Increment `data_version` when the decompressed distribution JSON content (including metadata of the data itself) changes, and increment `schema_version` when the data structure changes. Do not increment `data_version` solely for changes in compression representation, Excel internal container differences, or resulting Manifest byte size/hash changes.

### 6.4 Git and Releases

Track the six current input files, input lock, source code, tests, documentation and configuration in Git.

Commit the six input files and input lock together in the same commit, and do not perform line-ending conversion on input files.

Manage historical input files through Git history (the commit and tag of each release), and do not store duplicate versioned archive folders inside the repository.

Do not track `dist/`, working files, local-only helper tools, caches, credentials or research materials in Git.

Do not modify already published tags or distribution files. Publish the three verified distribution files on a new GitHub Release, including both the tag and release date in the Release title (e.g., `v3.0.0 (2026-12-24)`). Document covered series/issues, supplementation status, counts, changes, the NDL source data retrieval date and the build environment (Python, OS and zlib versions) in the Release notes. Present sources (including notice that NDL data was processed by this project) and licenses (PDL1.0, CC BY 4.0, MIT) separately in accordance with the README. Software is provided under the MIT License.

## 7. Verification

### 7.1 Generation consistency

`verify.py` and `verify_ndl.py` do not import the generators (`build_ndl.py`, `generate.py`) and independently verify the following items:

- Byte sizes and SHA-256 digests of the six input files, and single-member gzip integrity of the five `.rdf.gz` files
- RDF input contracts, scope filters, parent bibliographic records, articles, reference edges and direct TOC entries per Section 4.1
- Headers, covered sets, every cell (including blanks), types and row ordering of all six sheets in the intermediate Excel workbook per Sections 4.1–4.5
- Structure, entry slots, IDs and source consistency of `supplement.json`
- Fields (including `series_catalog`), types, values, ordering and duplicates in the distribution JSON
- Exact match of every cell between the final Excel workbook and distribution JSON, as well as sheet structure and filters
- Consistency with JSON metadata and Manifest, canonical JSON/Manifest formatting per Section 2.7, and gzip structure and integrity

Expected values for the intermediate Excel workbook are derived solely from the five original `.rdf.gz` files without using the intermediate Excel workbook itself, distribution outputs or generator outputs. Identification bases for books and TOC entries, original text, structured fields, warnings and display order are also verified. Invalid calendar dates and similar defects originating in the source text are warned per Section 4.4 without altering values. Downstream stages are verified only after intermediate Excel verification succeeds.

For gzip files, the verifier checks the Section 2.7 header, decompresses the single-member DEFLATE stream, and confirms valid CRC32, ISIZE, stream termination and absence of trailing bytes. Header fields alone cannot prove that compression level 9 was used. Standard generation consistency verification does not require re-compression byte equality in the verification environment; the compression-level contract and compressed byte reproducibility are verified in Section 7.3. Authenticity of published artifacts is verified against trusted publication-time SHA-256 digests; internal consistency between a distribution file and its bundled Manifest alone does not prove publication-time authenticity.

### 7.2 Content review

`GO_GENERATION_ONLY` indicates that the structure of locked inputs, mechanical derivation from original RDF files and fixed supplementary JSON, and consistency of distribution outputs have been confirmed. For entry ordering, generation consistency verification confirms agreement with the fixed supplementary JSON.

Substantive accuracy of supplemented information, its structured fields, entry numbers and ordering, and `hanrei_id` mappings—as well as completeness within the defined scope—must be confirmed by independent content review against primary sources and fixed expected values. Agreement between the fixed supplementary JSON and outputs does not guarantee substantive correctness. When reusing prior content review results, confirm the correspondence between their evidence and the current inputs.

### 7.3 Acceptance and reproducibility

Fix targets, inputs, expected values and pass/fail criteria before verification and do not alter them. Run negative tests in a separate directory without modifying originals, and count a test as passing only when the positive control passes and the injected fault is rejected for the intended reason.

Run two independent builds into separate empty output directories in the same build environment and execute `python verify.py --output dist --reproduce-with repeat` to verify generation consistency of both outputs. Compare the first output's gzip byte-for-byte against re-compressing the decompressed canonical JSON with `gzip.compress(..., compresslevel=9, mtime=0)` in the same environment, confirm byte-for-byte identity of `hanrei-publications-toc-list.json.gz` and `manifest.json` across both outputs, and confirm exact match of cell values, types, row/column counts, sheet structure, visibility, frozen headers, filters and table ranges for both intermediate and final Excel workbooks. Emit `GO_REPRODUCIBILITY` when all conditions hold. Internal ZIP timestamps and similar container metadata inside Excel files are not required to match. Compressed byte identity across different OS, Python or zlib environments is not guaranteed. This verification does not by itself prove provenance that two builds were executed independently.

When updating the build environment without changing data contents, independently confirm that the decompressed JSON raw bytes, every cell and structure of the intermediate and final Excel workbooks, and `data_version` match between the previously published release and the newly generated build.

Formal adoption is permitted only when content review, real-input verification, all required regression tests and reproducibility verification of the three distribution files all succeed. Do not formally adopt or distribute outputs if there is any specification non-conformance, verification failure, unverified item or indeterminate result.
