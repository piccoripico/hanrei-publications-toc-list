# Hyakusen Case Law Table of Contents

[日本語](README.md) | English

This dataset formats and supplements bibliographic and periodical article index data from the National Diet Library Search (NDL Search) and uses `hanrei_id` to indicate the corresponding cases listed in the case law search service (裁判例検索) on Japan's Courts website.

It can be used to search the contents of the Hyakusen case law collections and integrate them with case law databases. It does not include the text of individual Hyakusen articles (case commentaries).

## Download

The files are available from [Releases](https://github.com/piccoripico/hyakusen-toc-list/releases).

| File | Contents |
|---|---|
| `hyakusen-toc-list.xlsx` | Table of contents for browsing and searching |
| `hyakusen-toc-list.json.gz` | Table of contents for machine use |
| `manifest.json` | JSON version numbers, size and SHA-256 |

## Data structure

The data obtained from NDL Search is processed and supplemented as follows:

- Formatting bibliographic and table-of-contents information
- Separating information into fields such as court, decision date and decision type
- Supplementing table-of-contents information by referring to Yuhikaku Online
- Assigning entry numbers
- Assigning `hanrei_id` by matching entries with the case law search service on Japan's Courts website

The books covered and the extent to which their tables of contents have been supplemented are described in each Release.

## Sources of table-of-contents information

The following two URL fields distinguish whether the table-of-contents information for each article comes from NDL Search or has been supplemented by referring to Yuhikaku Online.

| NDL table-of-contents URL (NDL目次URL) | Yuhikaku Online table-of-contents URL (有斐閣Online目次URL) | Source of table-of-contents information |
|---|---|---|
| Present | Absent | NDL Search |
| Absent | Present | Yuhikaku Online |
| Present | Present | NDL Search (partially supplemented using Yuhikaku Online) |

The field "NDL table of contents (original text)" (NDL目次（原文）) contains the original table-of-contents text obtained from NDL Search.

A blank `hanrei_id` means that there is no match with the case law search service.

## Regeneration

The distribution data can be regenerated from `inputs/ndl.rdf` and `inputs/supplement.json` included in the repository.

See [SPEC.en.md](docs/SPEC.en.md) for the data specification and the generation, update and verification procedures.

## Sources

- [National Diet Library Search (NDL Search)](https://ndlsearch.ndl.go.jp/): bibliographic and periodical article index data
- [Yuhikaku Online](https://yuhikaku.com/): supplementation of table-of-contents information
- [Japan's Courts website — Case Law Search](https://www.courts.go.jp/hanrei/search2/index.html): matching of `hanrei_id`

## Licenses

| Material | Terms of use |
|---|---|
| Data obtained from NDL Search | [National Diet Library terms of use](https://www.ndl.go.jp/data/data_service/quickguide) |
| Processing and supplementation carried out by this project | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Software | [MIT License](LICENSE) |

## Notes on use

Consult the original sources as necessary to confirm the accuracy of the information.
