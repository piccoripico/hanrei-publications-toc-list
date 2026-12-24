"""Unit and integration tests for build_ndl (schema v6, 5-series NDL builder)."""
import gzip
from pathlib import Path
import tempfile
import unittest
from xml.sax.saxutils import escape, quoteattr

import build_ndl

URL = 'https://ndlsearch.ndl.go.jp/books/'
RDF_OPEN = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
    'xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#" '
    'xmlns:dcterms="http://purl.org/dc/terms/" '
    'xmlns:dcndl="http://ndl.go.jp/dcndl/terms/">'
)


def rdf_record(
    parent_id, bib_id, title, volume, issued, parts=(), contents=(),
    rights='https://creativecommons.org/licenses/by/4.0/',
):
    part_xml = ''.join(
        f'<dcterms:hasPart rdf:resource={quoteattr(URL + aid)} '
        f'rdfs:comment={quoteattr(comment)} rdfs:label={quoteattr(label)}/>'
        for aid, comment, label in parts
    )
    toc_xml = ''.join(
        f'<dcterms:tableOfContents><rdf:Description><dcterms:title>{escape(c)}</dcterms:title></rdf:Description></dcterms:tableOfContents>'
        for c in contents
    )
    vol_xml = (
        f'<dcndl:volume><rdf:Description><rdf:value>{escape(volume)}</rdf:value></rdf:Description></dcndl:volume>'
        if volume else ''
    )
    rights_xml = f'<dcndl:rights rdf:resource={quoteattr(rights)}/>' if rights else ''
    return (
        f'{RDF_OPEN}'
        f'<dcndl:BibAdminResource rdf:about={quoteattr(URL + parent_id)}>{rights_xml}</dcndl:BibAdminResource>'
        f'<dcndl:BibResource rdf:about={quoteattr(URL + parent_id + "#material")}>'
        f'<dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NDLBibID">{escape(bib_id)}</dcterms:identifier>'
        f'<dcterms:title>{escape(title)}</dcterms:title>'
        f'{vol_xml}'
        f'<dcterms:issued>{escape(issued)}</dcterms:issued>'
        f'{part_xml}{toc_xml}'
        f'</dcndl:BibResource></rdf:RDF>'
    )


def write_gz(path, xml_text):
    path.write_bytes(gzip.compress(xml_text.encode('utf-8'), compresslevel=9, mtime=0))


def make_five_series_inputs(root):
    inputs = root / 'inputs'
    inputs.mkdir(parents=True, exist_ok=True)

    # 1. Hyakusen
    hyak = rdf_record(
        'R100000002-I000000021418-i1', '000000021418',
        '別冊jurist 62巻3号(通号278) 2026年11月', '62巻3号(通号278) 2026年11月', '2026',
        parts=[
            ('R000000004-Ih1', '62(3)=278:2026.11', 'はしがき (刑法判例百選(1)第9版 総論)'),
            ('R000000004-Ih2', '62(3)=278:2026.11', '因果関係の錯誤[大審院大正12.4.30第二刑事部判決] (刑法判例百選(1)第9版 総論 ; 因果関係)'),
            ('R000000004-Ih3', '62(3)=278:2026.11', '指紋押捺制度の合憲性[最高裁平和7.12.15第三小法廷判決] (刑法判例百選(1)第9版 総論 ; テスト)'),
        ],
    )
    write_gz(inputs / 'ndl-hyakusen.rdf.gz', hyak)

    # 2. Watch (includes slash-prefix known/unknown, paren fallback)
    watch = rdf_record(
        'R100000002-I025298002-i1', '025298002',
        '新・判例解説watch : 速報判例解説 37巻 2025年10月', '37巻 2025年10月', '2025',
        parts=[
            ('R000000004-Iw1', '37:2025.10', '措置入院と適正手続[判決/最高裁判所第一小法廷平成22.6.17]'),
            ('R000000004-Iw2', '37:2025.10', '企業結合審査[審査結果/公正取引委員会令和6.1.31]'),
            ('R000000004-Iw3', '37:2025.10', '確約認定事例[公表文/公正取引委員会令和1.10.25]'),
            ('R000000004-Iw4', '37:2025.10', '法定管轄裁判所での審理(名古屋高裁平成28年8月2日決定)'),
        ],
    )
    write_gz(inputs / 'ndl-watch.rdf.gz', watch)

    # 3. Remarks
    remarks = rdf_record(
        'R100000002-I000000074346-i1', '000000074346',
        '私法判例リマークス : 判例評論 (64):2022.上', '(64):2022.上', '2022',
        parts=[
            ('R000000004-Ir1', '(64):2022.上', '時効中断の効力[最高裁第三小法廷令和2.12.15判決] (民法 ; 総則)'),
        ],
    ) + rdf_record(
        'R100000002-I000000074346-i2', '000000074346',
        '私法判例リマークス : 判例評論 (63):2021.下', '(63):2021.下', '2021',
        parts=[
            ('R000000004-Ir2', '(63):2021.下', '検索結果の削除請求[東京高裁令和元.7.19決定] (民法 ; 総則)'),
        ],
    )
    write_gz(inputs / 'ndl-remarks.rdf.gz', remarks)

    # 4. Hoso Jiho (1980-2001 paren/lenticular, 1984 bound fallback, nested series note, middle-dot date, mismatched bracket)
    hoso = rdf_record(
        'R100000002-I000000021780-i1', '000000021780',
        '法曹時報 78巻6号 2026年6月', '78巻6号 2026年6月', '2026',
        parts=[
            ('R000000004-Iho0', '78(6):2026.6', '一般論説タイトル'),
            ('R000000004-Iho1', '78(6):2026.6', '民事関係 動画配信と特許法[令和7.3.3第二小法廷判決] (最髙裁判所判例解説 : 令和7年3月分)'),
        ],
    ) + rdf_record(
        'R100000002-I000000021780-i2', '000000021780',
        '法曹時報 57巻4号 2005年4月', '57巻4号 2005年4月', '2005',
        parts=[
            ('R000000004-Iho2', '57(4) 2005.4', '最高裁判所判例解説--平成14年1月分'),
            ('R000000004-Iho3', '57(4) 2005.4', '民事関係 平成18・7・21,2小判 外国国家の民事裁判権 (最高裁判所判例解説--平成18年7月分)'),
            ('R000000004-Iho4', '57(4) 2005.4', '民事関係 適合性原則違反と不法行為[平成17.7.14第一小法廷判決】 (最高裁判所判例解説(平成17年7月分))'),
        ],
    ) + rdf_record(
        'R100000002-I000000021780-i3', '000000021780',
        '法曹時報 48巻3号 1996年3月', '48巻3号 1996年3月', '1996',
        parts=[
            ('R000000004-Iho5', '48(3) 1996.03', '【最高裁判決平成7.4.19三小判】社会福祉法人の理事の退任登記と民法112条'),
            ('R000000004-Iho6', '48(3) 1996.03', '入学選抜試験の答案と事実証明に関する文書(最高裁判決平成6.11.29)'),
        ],
    ) + rdf_record(
        'R100000002-I000000021780-i4', '000000021780',
        '法曹時報 36(5)-36(8) 19840500-19840800', '36(5)-36(8) 19840500-19840800', '1984',
        parts=[
            ('R000000004-Iho7', '36(8) 1984.08', '仮換地と権利の濫用(最判昭和56.12.4)'),
        ],
    )
    write_gz(inputs / 'ndl-hoso-jiho.rdf.gz', hoso)

    # 5. Jurist (colon format, trailing : 民事, 大法廷時の判例, 下級審/近時の判例/単行本 exclusion)
    jur = rdf_record(
        'R100000002-I000000011053-i1', '000000011053',
        'ジュリスト = Monthly jurist 1595号 2024年4月', '1595号 2024年4月', '2024',
        parts=[
            ('R000000004-Ij0', '(1595):2024.4', '基調報告 背任罪に関する近時の判例と学説'),
            ('R000000004-Ij1', '(1595):2024.4', '最高裁大法廷時の判例 民事 参議院議員定数配分規定の合憲性[令和5.10.18判決]'),
            ('R000000004-Ij2', '(1595):2024.4', '最高裁時の判例 地方自治法の解釈 : 民事[令和5.9.4第一小法廷判決]'),
        ],
    ) + rdf_record(
        'R100000002-I000000011053-i2', '000000011053',
        'ジュリスト = Monthly jurist 1519号 2018年5月', '1519号 2018年5月', '2018',
        parts=[
            ('R000000004-Ij3', '(1519):2018.5', '最高裁時の判例 民事 遺産確認の訴えの当事者適格 : 最高裁平成26年2月14日第二小法廷判決 平成23年(受)第603号,遺産確認事件/民集68巻2号113頁'),
            ('R000000004-Ij4', '(1519):2018.5', '下級審・時の判例 自治体の損害賠償責任(東京地裁判決平成11.3.16)'),
        ],
    ) + rdf_record(
        'R100000002-I999999999-i1', '999999999',
        '最高裁時の判例 単行本', '', '2020',
        parts=[
            ('R000000004-Ij9', '(1):2020.1', '時の判例 単行本混入テスト[令和元.5.1判決]'),
        ],
    )
    write_gz(inputs / 'ndl-jurist.rdf.gz', jur)
    return inputs


class SpecificationTests(unittest.TestCase):
    def test_series_catalog_and_headers(self):
        self.assertEqual(len(build_ndl.SERIES_CATALOG), 5)
        self.assertEqual(
            [s.series for s in build_ndl.SERIES_CATALOG],
            ['判例百選', '新・判例解説Watch', '私法判例リマークス', '最高裁判所判例解説（法曹時報）', '最高裁時の判例（ジュリスト）'],
        )
        self.assertEqual(len(build_ndl.MAIN_HEADER), 21)
        self.assertEqual(build_ndl.MAIN_HEADER[:6], ['シリーズ名', '解説種別', '巻号表記（原文・キー）', '通号', '刊行時期', '掲載誌・書籍名'])
        self.assertEqual(build_ndl.MAIN_HEADER[-3:], ['裁判等情報の解析結果', 'NDLサーチ書誌URL', 'NDLサーチ雑誌記事索引URL'])

    def test_no_dead_legacy_symbols(self):
        self.assertFalse(hasattr(build_ndl, 'case_candidates'))
        self.assertFalse(hasattr(build_ndl, 'SERIES_BY_NAME'))
        self.assertFalse(hasattr(build_ndl, 'include_article'))

    def test_formal_name_normalization(self):
        self.assertEqual(
            build_ndl.parse('最高裁昭和40.6.30大法廷決定'),
            ['最高裁判所', None, '昭和', 40, 1965, 6, 30, '大法廷', '決定', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('知財高裁平成20.7.17判決'),
            ['知的財産高等裁判所', None, '平成', 20, 2008, 7, 17, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('知的財産高裁平成25.1.1判決'),
            ['知的財産高等裁判所', None, '平成', 25, 2013, 1, 1, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('静岡地裁浜松支部平成27.12.2判決'),
            ['静岡地方裁判所浜松支部', None, '平成', 27, 2015, 12, 2, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('東京高判令3.11.9'),
            ['東京高等裁判所', None, '令和', 3, 2021, 11, 9, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('大審院大正12.4.30第二刑事部判決'),
            ['大審院', None, '大正', 12, 1923, 4, 30, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('公取委昭和47.9.18勧告審決'),
            [None, '公正取引委員会', '昭和', 47, 1972, 9, 18, None, '勧告審決', '裁判所以外の機関'],
        )
        self.assertEqual(
            build_ndl.parse('裁判官弾劾裁令和6.4.3判決'),
            [None, '裁判官弾劾裁判所', '令和', 6, 2024, 4, 3, None, '判決', '裁判所以外の機関'],
        )

    def test_slash_prefix_unconditional_split_prevents_authority_contamination(self):
        self.assertEqual(
            build_ndl.parse('審査結果/公正取引委員会令和6.1.31'),
            [None, '公正取引委員会', '令和', 6, 2024, 1, 31, None, '審査結果', '裁判所以外の機関'],
        )
        self.assertEqual(
            build_ndl.parse('確約計画の認定/公正取引委員会令和4.3.16'),
            [None, '公正取引委員会', '令和', 4, 2022, 3, 16, None, '確約計画の認定', '裁判所以外の機関'],
        )
        self.assertEqual(
            build_ndl.parse('事件審査/公正取引委員会令和3.9.2'),
            [None, '公正取引委員会', '令和', 3, 2021, 9, 2, None, '事件審査', '裁判所以外の機関'],
        )
        self.assertEqual(
            build_ndl.parse('公害等調整委員会平成24.5.11責任裁定'),
            [None, '公害等調整委員会', '平成', 24, 2012, 5, 11, None, '責任裁定', '裁判所以外の機関'],
        )
        self.assertEqual(
            build_ndl.parse('公取委平成22.10.18事前相談'),
            [None, '公正取引委員会', '平成', 22, 2010, 10, 18, None, '事前相談', '裁判所以外の機関'],
        )
        self.assertEqual(
            build_ndl.parse('公表文/公正取引委員会令和1.10.25'),
            [None, '公正取引委員会', '令和', 1, 2019, 10, 25, None, None, '裁判所以外の機関；種別未判定'],
        )
        self.assertEqual(
            build_ndl.parse('公正取引委員会平成29.6.1公表'),
            [None, '公正取引委員会', '平成', 29, 2017, 6, 1, None, None, '裁判所以外の機関；種別未判定'],
        )

    def test_minor_decision_variations_and_recovered_date_formats(self):
        self.assertEqual(
            build_ndl.parse('令和4.4.28第一小法廷判', default_court='最高裁判所'),
            ['最高裁判所', None, '令和', 4, 2022, 4, 28, '第一小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('平成10.3.24最高裁第三小法廷判決 棄却', default_court='最高裁判所'),
            ['最高裁判所', None, '平成', 10, 1998, 3, 24, '第三小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('令和4.7.19第三小法廷判決)', default_court='最高裁判所'),
            ['最高裁判所', None, '令和', 4, 2022, 7, 19, '第三小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('判決/大阪地方裁判所令和4.3.10日判決'),
            ['大阪地方裁判所', None, '令和', 4, 2022, 3, 10, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('平成15年7.11,2小判', default_court='最高裁判所'),
            ['最高裁判所', None, '平成', 15, 2003, 7, 11, '第二小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('平成18・7・21,2小判', default_court='最高裁判所'),
            ['最高裁判所', None, '平成', 18, 2006, 7, 21, '第二小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('平成20.1.24小判', default_court='最高裁判所'),
            ['最高裁判所', None, '平成', 20, 2008, 1, 24, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('平成13.2.13、1.三小判', default_court='最高裁判所'),
            ['最高裁判所', None, '平成', 13, 2001, 2, 13, '第三小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('平成21..4.24判決', default_court='最高裁判所'),
            ['最高裁判所', None, '平成', 21, 2009, 4, 24, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('最高裁判決平成7.4.19三小判', default_court='最高裁判所'),
            ['最高裁判所', None, '平成', 7, 1995, 4, 19, '第三小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('判決/熊本地方裁判所令和1(2019).6.28'),
            ['熊本地方裁判所', None, '令和', 1, 2019, 6, 28, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            build_ndl.parse('判決/東京地方裁判所2019(令和1).12.16'),
            ['東京地方裁判所', None, None, None, 2019, 12, 16, None, '判決', '解析成功（警告なし）'],
        )

    def test_parse_warnings_and_era_correction(self):
        self.assertEqual(
            build_ndl.parse('最高裁平和7.12.15第三小法廷判決'),
            ['最高裁判所', None, '平成', 7, 1995, 12, 15, '第三小法廷', '判決', '元号補正（平和→平成）'],
        )
        self.assertEqual(build_ndl.parse('最高裁昭和40.2.30判決')[-1], '暦日不正（原文維持）')
        self.assertEqual(build_ndl.parse('最高裁平成31.5.1判決')[-1], '元号期間不正（原文維持）')
        self.assertEqual(build_ndl.parse('最高裁明治5.1.1判決')[-1], '暦法未検証（原文維持）')
        self.assertEqual(build_ndl.parse('東京地裁平成25.1.1判決 / 東京地裁平成25.1.2判決')[-1], '複数裁判情報（原文参照）')
        self.assertEqual(build_ndl.parse('判決/最高裁昭和50.1.1決定')[-1], '裁判種別矛盾（原文参照）')
        self.assertEqual(build_ndl.parse('最高裁平成21.9.11第二小法廷判決 他')[-1], '他の裁判等あり（原文参照）')

    def test_extract_citation_and_heading_cleaning(self):
        cit, hd = build_ndl.extract_citation_and_heading(
            '最高裁判所判例解説（法曹時報）',
            '最高裁判所判例解説(平成11年2月分)刑事関係(2)警察官によるけん銃の発砲(平成11.2.17第一小法廷決定) (最高裁判所判例解説(平成一〇年二月分))',
        )
        self.assertEqual(cit, '平成11.2.17第一小法廷決定')
        self.assertEqual(hd, '警察官によるけん銃の発砲')

        cit, hd = build_ndl.extract_citation_and_heading(
            '最高裁判所判例解説（法曹時報）',
            '最高裁判所判例解説 : 平成22年3月分 刑事関係 街頭募金詐欺について[平成22.3.17第二小法廷決定]',
        )
        self.assertEqual(cit, '平成22.3.17第二小法廷決定')
        self.assertEqual(hd, '街頭募金詐欺について')

        cit, hd = build_ndl.extract_citation_and_heading(
            '最高裁判所判例解説（法曹時報）',
            '【最高裁判決平成7.4.19三小判】社会福祉法人の理事の退任登記',
        )
        self.assertEqual(cit, '最高裁判決平成7.4.19三小判')
        self.assertEqual(hd, '社会福祉法人の理事の退任登記')

        cit, hd = build_ndl.extract_citation_and_heading(
            '最高裁判所判例解説（法曹時報）',
            '民事関係 適合性原則違反と不法行為[平成17.7.14第一小法廷判決】 (最高裁判所判例解説--平成17年7月分)',
        )
        self.assertEqual(cit, '平成17.7.14第一小法廷判決')
        self.assertEqual(hd, '適合性原則違反と不法行為')

        cit, hd = build_ndl.extract_citation_and_heading(
            '最高裁時の判例（ジュリスト）',
            '最高裁時の判例 民事 遺産確認の訴えの当事者適格 : 最高裁平成26年2月14日第二小法廷判決 平成23年(受)第603号,遺産確認事件/民集68巻2号113頁',
        )
        self.assertEqual(cit, '最高裁平成26年2月14日第二小法廷判決')
        self.assertEqual(hd, '遺産確認の訴えの当事者適格')

        cit, hd = build_ndl.extract_citation_and_heading(
            '最高裁時の判例（ジュリスト）',
            '最高裁時の判例 被用者の求償の可否 : 民事[令和2.2.28第二小法廷判決]',
        )
        self.assertEqual(cit, '令和2.2.28第二小法廷判決')
        self.assertEqual(hd, '被用者の求償の可否')

        # Monthly header with middle-dot month list must NOT be recognized as a case citation
        cit, hd = build_ndl.extract_citation_and_heading(
            '最高裁判所判例解説（法曹時報）',
            '最高裁判所判例解説(平成9年2・3・6・11月分)',
        )
        self.assertEqual(cit, '')

        cit, hd = build_ndl.extract_citation_and_heading(
            '新・判例解説Watch',
            '法定管轄裁判所での審理(名古屋高裁平成28年8月2日決定)',
        )
        self.assertEqual(cit, '名古屋高裁平成28年8月2日決定')
        self.assertEqual(hd, '法定管轄裁判所での審理')


class BuildIntegrationTests(unittest.TestCase):
    def test_five_series_build_bound_fallback_and_cleaning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = make_five_series_inputs(root)
            out = root / 'ndl-toc-list-intermediate.xlsx'
            build_ndl.build(inputs, out)
            self.assertTrue(out.exists())
            sources = build_ndl.read_all_sources(inputs)
            master = build_ndl.build_master(sources)
            series_counts = {}
            for row in master.main:
                series_counts[row[0]] = series_counts.get(row[0], 0) + 1
            self.assertEqual(series_counts, {
                '判例百選': 2,
                '新・判例解説Watch': 4,
                '私法判例リマークス': 2,
                '最高裁判所判例解説（法曹時報）': 6,
                '最高裁時の判例（ジュリスト）': 3,
            })
            w_rows = {r[7]: r for r in master.main if r[0] == '新・判例解説Watch'}
            self.assertEqual(w_rows['確約認定事例'][10], '公正取引委員会')
            self.assertEqual(w_rows['確約認定事例'][17], None)
            self.assertEqual(w_rows['確約認定事例'][18], '裁判所以外の機関；種別未判定')
            self.assertEqual(w_rows['法定管轄裁判所での審理'][9], '名古屋高等裁判所')

            hoso_rows = {r[7]: r for r in master.main if r[0] == '最高裁判所判例解説（法曹時報）'}
            r84 = hoso_rows['仮換地と権利の濫用']
            self.assertEqual(r84[4], '1984-08')
            self.assertEqual(r84[5], '法曹時報 36巻8号')
            self.assertEqual(r84[19], URL + 'R100000002-I000000021780-i4')
            self.assertEqual(r84[9], '最高裁判所')
            self.assertEqual(r84[18], '解析成功（警告なし）')

            jur_rows = {r[7]: r for r in master.main if r[0] == '最高裁時の判例（ジュリスト）'}
            self.assertIn('地方自治法の解釈', jur_rows)
            self.assertIn('遺産確認の訴えの当事者適格', jur_rows)
            self.assertEqual(jur_rows['参議院議員定数配分規定の合憲性'][9], '最高裁判所')
            self.assertEqual(jur_rows['参議院議員定数配分規定の合憲性'][16], '大法廷')

    def test_bound_fallback_rejects_out_of_range_comment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = make_five_series_inputs(root)
            bad_hoso = rdf_record(
                'R100000002-I000000021780-ibad', '000000021780',
                '法曹時報 36(5)-36(8) 19840500-19840800', '36(5)-36(8) 19840500-19840800', '1984',
                parts=[('R000000004-Ibad1', '36(9) 1984.09', '範囲外コメントテスト(最判昭和56.12.4)')],
            )
            write_gz(inputs / 'ndl-hoso-jiho.rdf.gz', bad_hoso)
            with self.assertRaises(build_ndl.DataError):
                build_ndl.build(inputs, root / 'out.xlsx')

    def test_bound_fallback_rejects_ambiguous_multiple_bound_parents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = make_five_series_inputs(root)
            part = ('R000000004-Iamb1', '36(6) 1984.06', '重複合冊テスト(最判昭和56.12.4)')
            bad_hoso = rdf_record(
                'R100000002-I000000021780-ib1', '000000021780',
                '法曹時報 36(1)-36(6) 19840100-19840600', '36(1)-36(6) 19840100-19840600', '1984',
                parts=[part],
            ) + rdf_record(
                'R100000002-I000000021780-ib2', '000000021780',
                '法曹時報 36(6)-36(12) 19840600-19841200', '36(6)-36(12) 19840600-19841200', '1984',
                parts=[part],
            )
            write_gz(inputs / 'ndl-hoso-jiho.rdf.gz', bad_hoso)
            with self.assertRaises(build_ndl.DataError):
                build_ndl.build(inputs, root / 'out.xlsx')

    def test_reject_corrupt_gzip_trailing_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = make_five_series_inputs(root)
            p = inputs / 'ndl-watch.rdf.gz'
            p.write_bytes(p.read_bytes() + b'\x00')
            with self.assertRaises(build_ndl.DataError):
                build_ndl.build(inputs, root / 'out.xlsx')


    def test_nen_dot_mixed_date_format(self):
        # Phase 0: 刑法判例百選(1)第9版 総論の「平成元年.12.15」形式を抽出・解析できること
        raw = '不作為の因果関係[最高裁平成元年.12.15第三小法廷決定] (刑法判例百選(1)第9版 総論 ; 不作為犯)'
        cit, heading = build_ndl.extract_citation_and_heading('判例百選', raw, '刑法判例百選(1)第9版 総論')
        self.assertEqual(cit, '最高裁平成元年.12.15第三小法廷決定')
        self.assertEqual(heading, '不作為の因果関係')
        self.assertEqual(
            build_ndl.parse(cit),
            ['最高裁判所', None, '平成', 1, 1989, 12, 15, '第三小法廷', '決定', '解析成功（警告なし）'],
        )
        # 昭和60年.1.2 形式も許容
        self.assertEqual(
            build_ndl.parse('東京高裁昭和60年.1.2判決'),
            ['東京高等裁判所', None, '昭和', 60, 1985, 1, 2, None, '判決', '解析成功（警告なし）'],
        )
        # 負例: 月分見出し「平成11年・10・11月分」は裁判等情報候補にしない
        self.assertFalse(build_ndl.is_case_candidate('平成11年・10・11月分'))

    def test_reject_overwrite_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = make_five_series_inputs(root)
            out = root / 'exists.xlsx'
            out.write_bytes(b'already')
            with self.assertRaises(build_ndl.DataError):
                build_ndl.build(inputs, out)


if __name__ == '__main__':
    unittest.main()
