# 判例百選目次リスト

日本語 | [English](README.en.md)

国立国会図書館サーチ（NDLサーチ）の書誌・雑誌記事索引データを整形・補完し、裁判所ウェブサイトの「裁判例検索」に掲載されている裁判例との対応関係を `hanrei_id` で示したデータです。

判例百選の掲載情報の検索や、裁判例データベースとの連携に利用できます。判例百選の各記事の本文（判例解説）は収録していません。

## ダウンロード

[Releases](https://github.com/piccoripico/hyakusen-toc-list/releases) から取得できます。

| ファイル | 内容 |
|---|---|
| `hyakusen-toc-list.xlsx` | 閲覧・検索用の目次リスト |
| `hyakusen-toc-list.json.gz` | 機械利用用の目次リスト |
| `manifest.json` | JSONの版番号・容量・SHA-256 |

## データの構成

NDLサーチから取得したデータに、次の加工・補完を行っています。

- 書誌・目次情報の整形
- 裁判所、裁判年月日、裁判等種別などの項目への分離
- 有斐閣Onlineを参照した目次情報の補完
- 掲載番号の付与
- 裁判所ウェブサイトの「裁判例検索」と対応付けた `hanrei_id` の付与

収録対象の書籍と目次情報の補完状況は、各Releaseに記載しています。

## 目次情報の出典

各記事の目次情報がNDLサーチに由来するものか、有斐閣Onlineを参照して補完したものかは、次の2つのURL欄で区別できます。

| NDL目次URL | 有斐閣Online目次URL | 目次情報の出典 |
|---|---|---|
| あり | なし | NDLサーチ |
| なし | あり | 有斐閣Online |
| あり | あり | NDLサーチ（一部を有斐閣Onlineで補完） |

「NDL目次（原文）」には、NDLサーチから取得した目次の原文を収録しています。

`hanrei_id` が空欄の場合は、「裁判例検索」との対応付けがありません。

## 再生成

リポジトリに含まれる `inputs/ndl.rdf` と `inputs/supplement.json` から配布データを再生成できます。

データ仕様、生成・更新・検証方法は [SPEC.md](docs/SPEC.md) を参照してください。

## 出典

- [国立国会図書館サーチ（NDLサーチ）](https://ndlsearch.ndl.go.jp/)：書誌・雑誌記事索引データ
- [有斐閣Online](https://yuhikaku.com/)：目次情報の補完
- [裁判所ウェブサイト「裁判例検索」](https://www.courts.go.jp/hanrei/search2/index.html)：`hanrei_id` の対応付け

## ライセンス

| 対象 | 利用条件 |
|---|---|
| NDLサーチから取得したデータ | [国立国会図書館の利用条件](https://www.ndl.go.jp/data/data_service/quickguide) |
| 本プロジェクトによる加工・補完部分 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| ソフトウェア | [MIT License](LICENSE) |

## 利用上の注意

情報の正確性については、必要に応じて原典をご確認ください。
