import unittest
from build_ndl import parse, article_name, MAIN_HEADER, include_article
class SpecificationTests(unittest.TestCase):
    def test_include_single_article_with_court_info(self):
        self.assertTrue(include_article('最高裁昭和40.6.30大法廷決定'))
    def test_exclude_no_court_info(self):
        self.assertFalse(include_article(''))
    def test_keep_unparsed_court_info(self):
        self.assertTrue(include_article('昭和40年6月30日'))
    def test_keep_other_agency(self):
        self.assertTrue(include_article('公取委平成1.1.8勧告審決'))
    def test_columns(self):
        self.assertEqual(MAIN_HEADER[8:13], ['裁判所','機関（裁判所以外）','年（和暦1）','年（和暦2）','年（西暦）'])
        self.assertNotIn('年', MAIN_HEADER)
        self.assertEqual(MAIN_HEADER[17], '裁判等情報の解析結果')
    def test_era(self):
        self.assertEqual(parse('最高裁昭和40.6.30大法廷決定')[:9], ['最高裁',None,'昭和',40,1965,6,30,'大法廷','決定'])
    def test_first_year(self):
        self.assertEqual(parse('東京地裁令和元.6.29判決')[:9], ['東京地裁',None,'令和',1,2019,6,29,None,'判決'])
    def test_gregorian(self):
        self.assertEqual(parse('最高裁1959.12.16大法廷判決')[:9], ['最高裁',None,None,None,1959,12,16,'大法廷','判決'])
    def test_other(self):
        self.assertEqual(parse('公取委平成1.1.8勧告審決')[:5], [None,'公取委','平成',1,1989])
    def test_blank(self):
        self.assertEqual(parse('')[:9], [None]*9)
    def test_invalid(self):
        self.assertIn('暦日不正',parse('最高裁昭和40.2.30判決')[-1])
    def test_title(self):
        self.assertEqual(article_name('法律上の争訟[最高裁昭和55.1.11第三小法廷判決] (民事訴訟法判例百選 第6版 ; 民事訴訟の対象)','民事訴訟法判例百選 第6版','最高裁昭和55.1.11第三小法廷判決'),'法律上の争訟')

class ReviewRegressionTests(unittest.TestCase):
    def test_candidate_recognition_not_parse(self):
        from build_ndl import case_candidates
        self.assertEqual(case_candidates('記事[最高裁平和7.12.15第三小法廷判決]'), ['最高裁平和7.12.15第三小法廷判決'])
        self.assertEqual(case_candidates('書名[第2版][含 総索引]'), [])
        self.assertEqual(case_candidates('記事[昭和40年6月30日]'), ['昭和40年6月30日'])
    def test_abbreviated_court(self):
        self.assertEqual(parse('広島地判平成23.9.14')[:9], ['広島地裁',None,'平成',23,2011,9,14,None,'判決'])
        self.assertEqual(parse('最決平成元.3.1')[:9], ['最高裁',None,'平成',1,1989,3,1,None,'決定'])
    def test_full_supreme_court(self):
        self.assertEqual(parse('最高裁判所平成3.12.17第三小法廷判決')[7:9], ['第三小法廷','判決'])
    def test_non_court(self):
        self.assertEqual(parse('仲裁委員会平成1.1.8審決')[:2], [None,'仲裁委員会'])
        self.assertEqual(parse('裁判官弾劾裁令和6.4.3判決')[:2], [None,'裁判官弾劾裁'])
    def test_unknown_kind(self):
        self.assertIsNone(parse('最高裁平成3.12.17謎の文字列')[8])
        self.assertIn('種別未判定',parse('最高裁平成3.12.17謎の文字列')[-1])
    def test_era_period(self):
        self.assertIn('元号期間不正',parse('最高裁令和元.1.1判決')[-1])
    def test_multiple(self):
        result=parse('最高裁平成3.12.17判決 / 東京高裁平成2.2.1判決')
        self.assertEqual(result[:9],[None]*9)
        self.assertIn('複数',result[-1])

from pathlib import Path
from tempfile import TemporaryDirectory
from xml.sax.saxutils import quoteattr, escape


def rdf_record(key, volume, refs):
    parts = ''.join(f'<d:hasPart r:resource="https://ndlsearch.ndl.go.jp/books/{article}" s:comment={quoteattr(comment)} s:label={quoteattr(title)}/>' for article,comment,title in refs)
    return (f'<r:RDF xmlns:r="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
            f'xmlns:n="http://ndl.go.jp/dcndl/terms/" xmlns:d="http://purl.org/dc/terms/" '
            f'xmlns:s="http://www.w3.org/2000/01/rdf-schema#">'
            f'<n:BibResource><d:title>別冊jurist {escape(volume)}</d:title>'
            f'<n:volume><r:Description><r:value>{escape(volume)}</r:value></r:Description></n:volume>'
            f'<d:issued>2025</d:issued>{parts}</n:BibResource>'
            f'<n:BibAdminResource r:about="https://ndlsearch.ndl.go.jp/books/{key}"/></r:RDF>')


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'raw.rdf'
        self.single = '61巻1号(通号269) 2025年2月'
        self.comment = '61(1)=269:2025.2'
        self.article = ('article-1',self.comment,'記事[最高裁平和7.12.15第三小法廷判決] (試験判例百選)')

    def read(self, *records):
        from build_ndl import read_rdf
        self.path.write_text(''.join(records),encoding='utf-8')
        return read_rdf(self.path)

    def test_one_article_end_to_end(self):
        from build_ndl import build
        from verify_ndl import read_sheets
        self.read(rdf_record('issue-1',self.single,[self.article]))
        output=Path(self.temp.name)/'out.xlsx'
        build(self.path,output)
        sheets=read_sheets(output)
        row=sheets['判例百選目次リスト'][1]
        self.assertEqual(row['S'],'https://ndlsearch.ndl.go.jp/books/article-1')
        self.assertEqual(row['D'],'試験判例百選')
        self.assertEqual(row['E'],'https://ndlsearch.ndl.go.jp/books/issue-1')
        self.assertEqual(row['G'],'記事')
        self.assertEqual(row['H'],'最高裁平和7.12.15第三小法廷判決')
        self.assertEqual(row['R'],'元号補正（平和→平成）')
        self.assertEqual([row.get(c) for c in 'IJKLMNOPQ'], ['最高裁',None,'平成',7,1995,12,15,'第三小法廷','判決'])
        self.assertEqual(len(sheets['判例百選目次リスト']),2)

    def test_no_title_inference(self):
        from build_ndl import build_master
        source=self.read(rdf_record('issue-1',self.single,[('article-1',self.comment,'記事[最判平成7.12.15]')]))
        self.assertEqual(build_master(source).main[0][3],'')

    def test_alias_and_duplicate_parent_link(self):
        from build_ndl import build_master
        alias=('article-2','61(1) (通号 269) 2025.02','別の記事[最決平成7.12.15] (試験判例百選)')
        source=self.read(rdf_record('issue-1',self.single,[self.article,alias]),
                         rdf_record('bound-1','合冊',[self.article]))
        master=build_master(source)
        self.assertEqual(len(master.books),1)
        self.assertEqual(len(master.articles),2)
        self.assertEqual(len(source.edges),3)
        self.assertEqual({r[4] for r in master.main},{'https://ndlsearch.ndl.go.jp/books/issue-1'})
        self.assertEqual(source.edges[1][3],alias[1])

    def test_conflicting_duplicate_rejected(self):
        from build_ndl import DataError
        with self.assertRaisesRegex(DataError,'同一記事の原文矛盾'):
            self.read(rdf_record('issue-1',self.single,[self.article]),
                      rdf_record('bound-1','合冊',[('article-1',self.comment,'異なる記事')]))

    def test_parent_ambiguous_rejected(self):
        from build_ndl import build_master,DataError
        source=self.read(rdf_record('issue-1',self.single,[self.article]),rdf_record('issue-2',self.single,[self.article]))
        with self.assertRaisesRegex(DataError,'単号親書誌が一意でない'):
            build_master(source)

    def test_parent_conflict_rejected_for_case(self):
        from build_ndl import build_master,DataError
        source=self.read(rdf_record('issue-1','61巻1号(通号269) 2025年3月',[self.article]))
        with self.assertRaisesRegex(DataError,'巻号・刊行年月不一致'):
            build_master(source)

    def test_reference_conflict_kept(self):
        from build_ndl import build_master
        source=self.read(rdf_record('issue-1','61巻1号(通号269) 2025年3月',[('article-1',self.comment,'書籍')]))
        master=build_master(source)
        self.assertEqual(master.main,[])
        self.assertEqual(master.books[0][2],'2025-02')
        self.assertIn('不一致',master.books[0][6])
        self.assertEqual(len(master.reference_warnings),1)

    def test_missing_required_data(self):
        from build_ndl import DataError
        with self.assertRaisesRegex(DataError,'欠落'):
            self.read(rdf_record('issue-1',self.single,[('article-1','','記事')]))

    def test_bound_issue_does_not_supply_number(self):
        from build_ndl import build_master
        source=self.read(rdf_record('bound-1','(通号 46/47) (_L) 1974/1975.12/3',[('article-1','11(1) 1975.03','書籍')]))
        master=build_master(source)
        self.assertIsNone(master.books[0][1])
        self.assertEqual(master.books[0][6],'未確定')

    def test_issue_number_not_prefix_of_range(self):
        from build_ndl import issue_numbers
        self.assertEqual(issue_numbers('(通号 46/47)'),set())
        self.assertEqual(issue_numbers('11(1) (通号 47) 1975.03'),{47})

    def test_protected_output(self):
        from build_ndl import build,DataError
        self.read(rdf_record('issue-1',self.single,[self.article]))
        before=self.path.read_bytes()
        with self.assertRaisesRegex(DataError,'原本と同一'):
            build(self.path,self.path)
        self.assertEqual(before,self.path.read_bytes())
        output=Path(self.temp.name)/'old.xlsx';output.write_bytes(b'old')
        with self.assertRaisesRegex(DataError,'上書きしない'):
            build(self.path,output)
        self.assertEqual(output.read_bytes(),b'old')

    def test_preserve_noncase_parentheses(self):
        self.assertEqual(article_name('記事[第2版][最高裁平成3.12.17判決] (本) 説明 (注釈)','本','最高裁平成3.12.17判決'),'記事[第2版] (本) 説明 (注釈)')

    def test_word_date(self):
        self.assertEqual(parse('最高裁平成元年10月6日判決')[2:9],['平成',1,1989,10,6,None,'判決'])

    def test_unknown_authority(self):
        result=parse('名称不明平成3.12.17判決')
        self.assertEqual(result[:2],[None,None])
        self.assertIn('機関名未判定',result[-1])

    def test_abbreviation_conflict(self):
        result=parse('最判平成3.12.17決定')
        self.assertIsNone(result[8])
        self.assertIn('裁判種別矛盾',result[-1])

    def test_unknown_gregorian_width(self):
        self.assertEqual(parse('最高裁12345.1.1判決')[-1],'書式未判定')

    def test_old_calendar(self):
        self.assertIn('暦法未検証',parse('大審院明治4.2.30判決')[-1])


class QualityRegressionTests(unittest.TestCase):
    def test_fullwidth_date_candidate_preserves_original(self):
        from build_ndl import case_candidates
        value = '最高裁平成３．１２．１７判決'
        self.assertEqual(case_candidates('記事［'+value+'］'), [value])
        self.assertEqual(article_name('記事［'+value+'］ (本)', '本', value), '記事')
        self.assertEqual(parse(value), parse('最高裁平成3.12.17判決'))

    def test_spaces_around_date_and_kind(self):
        self.assertEqual(parse('東京地裁　平成 3 . 12 . 17 判決'), parse('東京地裁平成3.12.17判決'))
        self.assertEqual(parse('最高裁 平成 元 年 10 月 6 日 第三小法廷 判決 他'), parse('最高裁平成元年10月6日第三小法廷判決 他'))

    def test_unknown_era_preserved_after_normalization(self):
        from build_ndl import case_candidates
        value = '最高裁平威７．１２．１５判決'
        self.assertEqual(case_candidates('記事['+value+']'), [value])
        self.assertEqual(parse(value)[-1], '書式未判定')

    def test_era_typo_corrected_in_analysis_only(self):
        from build_ndl import case_candidates
        for value in ('最高裁平和７．１２．１５第三小法廷判決', '最高裁平和 7 年 12 月 15 日 第三小法廷判決'):
            with self.subTest(value=value):
                self.assertEqual(case_candidates('平和に関する記事['+value+']'), [value])
                self.assertEqual(article_name('平和に関する記事['+value+']', '', value), '平和に関する記事')
                self.assertEqual(parse(value), ['最高裁',None,'平成',7,1995,12,15,'第三小法廷','判決','元号補正（平和→平成）'])

    def test_era_typo_scope_and_other_warnings(self):
        self.assertEqual(parse('平和地裁平成7.12.15判決'), ['平和地裁',None,'平成',7,1995,12,15,None,'判決','解析成功（警告なし）'])
        self.assertEqual(parse('最高裁平和7.12.15判決 / 東京地裁平成7.12.15判決'), [None]*9+['複数裁判情報（原文参照）'])
        self.assertIn('暦日不正（原文維持）', parse('最高裁平和7.2.31判決')[-1])
        self.assertIn('元号補正（平和→平成）', parse('最高裁平和7.2.31判決')[-1])

    def test_independent_era_correction_verifier(self):
        from verify_ndl import verify_era_correction, VerificationError
        row = dict(zip('HIJKLMNOPQR', ['最高裁平和7.12.15第三小法廷判決','最高裁',None,'平成',7,1995,12,15,'第三小法廷','判決','元号補正（平和→平成）']))
        verify_era_correction(row)
        for field, value in [('K','昭和'),('M',1996),('R','解析成功（警告なし）'),('H','最高裁平成7.12.15第三小法廷判決')]:
            with self.subTest(field=field):
                with self.assertRaises(VerificationError):
                    verify_era_correction(dict(row, **{field:value}))

    def test_multiple_normalized_dates(self):
        self.assertEqual(parse('最高裁平成３．１２．１７判決 / 東京地裁 平成 2 . 2 . 1 判決')[-1], '複数裁判情報（原文参照）')
        self.assertEqual(parse('最高裁平成３．１２．１７判決、東京地裁 平成 2 . 2 . 1 判決')[-1], '複数裁判情報（原文参照）')

    def test_other_without_kind(self):
        result = parse('最高裁平成3.12.17　他')
        self.assertIsNone(result[8])
        self.assertEqual(result[-1], '他の裁判等あり（原文参照）；種別なし')

    def test_general_court_name_syntax(self):
        self.assertEqual(parse('架空地裁平成3.12.17判決')[0], '架空地裁')
        self.assertEqual(parse('架空地裁平成3.12.17判決')[-1], '解析成功（警告なし）')

    def test_no_preview_api(self):
        import inspect
        from build_ndl import build, write_excel
        self.assertNotIn('preview', inspect.signature(build).parameters)
        self.assertNotIn('preview', inspect.signature(write_excel).parameters)

    def test_non_hyakusen_is_included_and_raw_preserved(self):
        from build_ndl import read_rdf, build_master
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'input.rdf'
            title = '記事[東京地裁　平成３．１２．１７判決] (別の特集)'
            path.write_text(rdf_record('issue-1','61巻1号(通号269) 2025年2月', [('article-1','61(1)=269:2025.2',title)]),encoding='utf-8')
            row = build_master(read_rdf(path)).main[0]
            self.assertEqual(row[3:4], ['別の特集'])
            self.assertEqual(row[5:9], [title,'記事','東京地裁　平成３．１２．１７判決','東京地裁'])


class FinalQualityTests(unittest.TestCase):
    def test_formula_like_source_is_literal(self):
        from build_ndl import build
        from verify_ndl import read_sheets
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'input.rdf'
            output = Path(tmp)/'out.xlsx'
            title = '=1+2[最高裁平成3.12.17判決] (本)'
            source.write_text(rdf_record('issue-1','61巻1号(通号269) 2025年2月', [('article-1','61(1)=269:2025.2',title)]),encoding='utf-8')
            build(source, output)
            row = read_sheets(output)['判例百選目次リスト'][1]
            self.assertEqual(row['F'], title)
            self.assertEqual(row['G'], '=1+2')

    def test_apostrophe_literal_preserved(self):
        from build_ndl import build
        from verify_ndl import read_sheets
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'input.rdf'
            output = Path(tmp)/'out.xlsx'
            title = "'=1+2[最高裁平成3.12.17判決] (本)"
            source.write_text(rdf_record('issue-1','61巻1号(通号269) 2025年2月', [('article-1','61(1)=269:2025.2',title)]),encoding='utf-8')
            build(source, output)
            row = read_sheets(output)['判例百選目次リスト'][1]
            self.assertEqual(row['F'], title)
            self.assertEqual(row['G'], "'=1+2")

    def test_main_filter_and_freeze(self):
        from build_ndl import build
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'input.rdf'
            output = Path(tmp)/'out.xlsx'
            source.write_text(rdf_record('issue-1','61巻1号(通号269) 2025年2月', [('article-1','61(1)=269:2025.2','記事[最判平成3.12.17] (本)')]),encoding='utf-8')
            build(source, output)
            import zipfile
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(output) as archive:
                table = ET.fromstring(archive.read('xl/tables/table1.xml'))
                self.assertIsNotNone(table.find('{*}autoFilter'), '主シートのフィルターが無効')
            from verify_ndl import verify_layout
            verify_layout(output, 1)
            # Actual file mutations are limited to a disposable workbook.
            from openpyxl import load_workbook
            from verify_ndl import VerificationError
            book = load_workbook(output)
            main = book['判例百選目次リスト']
            main.tables['MainContents'].autoFilter = None
            # openpyxl may recreate the filter on save, so disable the range explicitly.
            from openpyxl.worksheet.filters import AutoFilter
            main.tables['MainContents'].autoFilter = AutoFilter(ref='A1:A2')
            modified = Path(tmp)/'filter.xlsx'
            book.save(modified)
            with self.assertRaises(VerificationError):
                verify_layout(modified, 1)
            main.tables['MainContents'].autoFilter = AutoFilter(ref='A1:S2')
            main.freeze_panes = None
            modified = Path(tmp)/'freeze.xlsx'
            book.save(modified)
            book.close()
            with self.assertRaises(VerificationError):
                verify_layout(modified, 1)


if __name__=='__main__':
    unittest.main()
