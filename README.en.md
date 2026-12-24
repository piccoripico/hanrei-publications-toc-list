# Table of Contents List of Japanese Case Commentary Publications

[日本語](README.md) | English

This dataset formats and supplements bibliographic and periodical article index data from the National Diet Library Search (NDL Search), adding mappings to the case law search service (裁判例検索) on Japan's Courts website (`hanrei_id`, detail URL, full-text PDF URL) and to the Japan Fair Trade Commission (JFTC) Decisions Database (審決等データベース) (`jftc_document_key`, detail URL, PDF URL).

It can be used to search publication listings of case law commentary collections and Supreme Court Research Official (調査官) case commentaries, and to integrate them with case law and JFTC decision databases. It does not include the text of individual articles (case commentaries).

## Covered series

| Series (`series`) | Commentary type (`commentary_type`) | Source publication | Publisher |
|---|---|---|---|
| `判例百選` | `判例評釈` (Case commentary) | Bessatsu Jurist (別冊ジュリスト) | Yuhikaku |
| `新・判例解説Watch` | `判例評釈` (Case commentary) | Shin Hanrei Kaisetsu Watch (新・判例解説Watch) | Nippon Hyoronsha |
| `私法判例リマークス` | `判例評釈` (Case commentary) | Shiho Hanrei Remarks (私法判例リマークス) | Nippon Hyoronsha |
| `最高裁判所判例解説（法曹時報）` | `調査官解説` (Supreme Court Research Official commentary) | Hoso Jiho (法曹時報) | Hosokai |
| `最高裁時の判例（ジュリスト）` | `調査官解説` (Supreme Court Research Official commentary) | Jurist (ジュリスト) | Yuhikaku |

The issues covered and the extent to which their tables of contents have been supplemented are described in each Release.

## Download

The files are available from [Releases](https://github.com/piccoripico/hanrei-publications-toc-list/releases).

| File | Contents |
|---|---|
| `hanrei-publications-toc-list.xlsx` | Table of contents for browsing and searching (single sheet, 30 columns) |
| `hanrei-publications-toc-list.json.gz` | Table of contents for machine use |
| `manifest.json` | JSON version numbers, size and SHA-256 |

## Data structure

The data obtained from NDL Search across the five series is processed and supplemented as follows:

- Formatting bibliographic and table-of-contents information and assigning series and commentary type
- Separating information into fields such as court, decision date, Supreme Court bench and decision type
- Supplementing missing Hyakusen table-of-contents information by referring to the publisher website (Yuhikaku Online)
- Assigning entry numbers (for Hyakusen, etc.) and source classification of case information (`case_info_source`)
- Assigning `hanrei_id`, detail URL and full-text PDF URL by matching entries with the case law search service on Japan's Courts website
- Assigning `jftc_document_key`, detail URL and PDF URL by matching entries with the JFTC Decisions Database

## Sources of table-of-contents information

The following two URL fields distinguish whether the table-of-contents information for each article comes from NDL Search or has been supplemented by referring to a publisher website.

| NDL Search article index URL (NDLサーチ雑誌記事索引URL) | Publisher table-of-contents URL (出版社目次URL) | Source of table-of-contents information |
|---|---|---|
| Present | Absent | NDL Search |
| Absent | Present | Publisher website |
| Present | Present | NDL Search (partially supplemented using publisher website) |

The field "NDL table of contents (original text)" (NDL目次（原文）) contains the original table-of-contents text obtained from NDL Search. Whether case information comes verbatim from NDL Search or was corrected, split or supplemented from a publisher website is indicated by `case_info_source`.

A blank `hanrei_id` or `jftc_document_key` means that there is no match with the respective database. Data is provided in a flat one-row-per-(listed decision, `hanrei_id`, `jftc_document_key`) format. When the exact same decision is registered across multiple sections on the Courts website, it is consolidated to a single record following priority order (Supreme Court -> IP High Court -> High Court -> Lower Courts -> Administrative -> Labor -> IP). When a single article covers multiple distinct JFTC decisions, orders or court rulings, separate rows are emitted per `jftc_document_key`. Rationale for matched, unmatched and corrected entries is not included in the distribution data itself.

## Regeneration

The distribution data can be regenerated offline solely from `inputs/ndl-*.rdf.gz` (five files), `inputs/supplement.json`, and `inputs.lock.json` included in the repository. Because verified JFTC Decisions Database mappings are recorded inside `inputs/supplement.json`, regenerating the distribution files does not require downloading release files from external projects (such as `jftc-shinketsu-db`).

See [SPEC.en.md](docs/SPEC.en.md) for the data specification and the generation, update and verification procedures.

## Sources

This dataset is created by processing and supplementing bibliographic and periodical article index data from National Diet Library Search and records from the Japan Fair Trade Commission Decisions Database (the retrieval date of the source data for each release is recorded in the Release notes; this dataset is not an official publication of the National Diet Library or the Japan Fair Trade Commission).

- [National Diet Library Search (NDL Search)](https://ndlsearch.ndl.go.jp/): bibliographic and periodical article index data
- [Yuhikaku Online](https://yuhikaku.com/): referred to for supplementing missing Hyakusen table-of-contents entries
- [Japan's Courts website — Case Law Search](https://www.courts.go.jp/hanrei/search2/index.html): referred to for matching `hanrei_id`, detail URLs and full-text PDF URLs
- [JFTC Decisions Database](https://snk.jftc.go.jp/): referred to for matching `jftc_document_key`, detail URLs and PDF URLs
- [piccoripico/jftc-shinketsu-db](https://github.com/piccoripico/jftc-shinketsu-db): public processed dataset (underlying source: JFTC Decisions Database) referred to when matching and verifying JFTC entries

## Licenses

| Material | Terms of use |
|---|---|
| Bibliographic and periodical article index data from NDL Search | [National Diet Library Website Terms of Use](https://www.ndl.go.jp/sitepolicy/terms) (based on Public Data License v1.0) |
| Data from the JFTC Decisions Database | [Japan Fair Trade Commission Website Usage Guide](https://www.jftc.go.jp/kiyaku/) (based on Public Data License v1.0) |
| Processed and corrected portion of [piccoripico/jftc-shinketsu-db](https://github.com/piccoripico/jftc-shinketsu-db) referred to during matching | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Processing and supplementation carried out by this project | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Software | [MIT License](LICENSE) |

## Notes on use

Consult the original sources as necessary to confirm the accuracy of the information. Where a decision on the Courts website includes additional attachments (e.g., appendices), follow its detail URL (`court_detail_url`).
