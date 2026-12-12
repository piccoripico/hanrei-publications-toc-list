import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_build_ndl import rdf_record
from build_ndl import build as build_ndl
import generate
import verify

BOOK = 'https://ndlsearch.ndl.go.jp/books/issue-1'
CITATION = '最二小判平成元・10・26'
TOC_URL = 'https://yuhikaku.com/list/lawlibrary/B0269'
NDL = 'https://ndlsearch.ndl.go.jp/books/'

def case(number, citation, cid):
    return {'entry_no':number, 'toc_case_info':citation, 'hanrei_id':cid}


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'inputs').mkdir()
        self.dist = self.root / 'dist'
        self.dist.mkdir()
        self.rdf = self.root / 'inputs/ndl.rdf'
        refs = [('a1', '61(1)=269:2025.2', '記事[最判平成7.12.15] (試験判例百選)')]
        self.rdf.write_text(rdf_record('issue-1', '61巻1号(通号269) 2025年2月', refs), encoding='utf-8')
        self.supplement = {
            'data_version': 2,
            'entries': [
                {'ndl_book_url': BOOK, 'ndl_toc_url': NDL+'a1', 'entry_no': '1',
                 'cases': [case('1',None,'12')], 'toc': None, 'yuhikaku_toc_url': None},
                {'ndl_book_url': BOOK, 'ndl_toc_url': None, 'entry_no': 'Appendix 1',
                 'cases': [case('Appendix 1',CITATION,'12'),case('Appendix 1',CITATION,'34')],
                 'toc': {'toc_heading':'別の記事'},
                 'yuhikaku_toc_url':TOC_URL},
            ],
        }
        self.prepare()
        # The first stage must not require any research material or supplement.
        build_ndl(self.rdf, self.dist / 'ndl-toc-list-intermediate.xlsx')

    def prepare(self):
        (self.root / 'inputs/supplement.json').write_text(json.dumps(self.supplement, ensure_ascii=False), encoding='utf-8')
        lock = {}
        for role, filename in [('rdf', 'ndl.rdf'), ('supplement', 'supplement.json')]:
            data = (self.root / 'inputs' / filename).read_bytes()
            lock[role] = {'file': filename, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        (self.root / 'inputs.lock.json').write_text(json.dumps(lock), encoding='utf-8')

    def test_two_input_build_and_verify(self):
        generate.build(self.root, self.dist)
        self.assertEqual({p.name for p in self.dist.iterdir()}, {
            'manifest.json', 'hyakusen-toc-list.json.gz', 'hyakusen-toc-list.xlsx',
            'ndl-toc-list-intermediate.xlsx'})
        verify.verify(self.root, self.dist)
        import gzip
        data = json.loads(gzip.decompress((self.dist / generate.FILE).read_bytes()))
        self.assertEqual(data['data_version'], 2)
        self.assertEqual(data['schema_version'], 4)
        self.assertEqual(data['sources'][2]['provider'], '裁判所')
        self.assertEqual(data['sources'][2]['title'], '裁判例検索')
        self.assertNotIn('extraction_status', data['rows'][0])
        self.assertEqual(data['rows'][1]['year'], 1989)
        self.assertEqual(data['rows'][1]['chamber'], '第二小法廷')
        self.assertEqual([row['hanrei_id'] for row in data['rows'][1:]], ['12', '34'])
        self.assertEqual(data['rows'][0]['ndl_book_url'], BOOK)
        self.assertTrue(all(row['case_info_parse_status'] == '解析成功（警告なし）' for row in data['rows']))
        self.assertEqual(generate.HEADERS[18], '裁判等情報の解析結果')

    def test_lock_rejects_modified_supplement(self):
        with (self.root / 'inputs/supplement.json').open('a', encoding='utf-8') as stream:
            stream.write(' ')
        with self.assertRaisesRegex(ValueError, 'input hash'):
            generate.build(self.root, self.dist)

    def test_main_row_cannot_be_lost(self):
        self.supplement['entries'].pop(0)
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'coverage'):
            generate.build(self.root, self.dist)

    def test_reference_cannot_be_reused(self):
        self.supplement['entries'].append(copy.deepcopy(self.supplement['entries'][0]))
        self.supplement['entries'][-1]['entry_no'] = '2'
        self.supplement['entries'][-1]['cases'][0]['entry_no'] = '2'
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            generate.build(self.root, self.dist)

    def test_unknown_citation_rejected(self):
        entry = self.supplement['entries'][1]
        for item in entry['cases']:
            item['toc_case_info'] = '謎平成元・10・26'

        self.prepare()
        with self.assertRaisesRegex(ValueError, 'citation'):
            generate.build(self.root, self.dist)

    def test_changed_intermediate_rejected(self):
        from openpyxl import load_workbook
        path = self.dist / 'ndl-toc-list-intermediate.xlsx'
        book = load_workbook(path)
        book['判例百選目次リスト']['H2'] = '改変'
        book.save(path)
        book.close()
        with self.assertRaisesRegex(ValueError, 'intermediate'):
            generate.build(self.root, self.dist)

    def test_excel_change_detected(self):
        generate.build(self.root, self.dist)
        from openpyxl import load_workbook
        path = self.dist / 'hyakusen-toc-list.xlsx'
        book = load_workbook(path)
        book['判例百選目次リスト']['V2'] = '999'
        book.save(path)
        book.close()
        with self.assertRaises((ValueError, AssertionError)):
            verify.verify(self.root, self.dist)

    def test_multiple_rows_individual_dates(self):
        entry = self.supplement['entries'][1]
        entry['entry_no'] = 'Appendix 1①②'
        citation = '東京家八王子支審平成6・1・31'

        entry['cases'] = [case('Appendix 1①', CITATION,'12'), case('Appendix 1②',citation,None)]
        self.prepare()
        generate.build(self.root, self.dist)
        import gzip
        rows = json.loads(gzip.decompress((self.dist / generate.FILE).read_bytes()))['rows'][1:]
        self.assertEqual([r['year'] for r in rows], [1989,1994])
        self.assertEqual([r['hanrei_id'] for r in rows], ['12',None])
        self.assertEqual(rows[1]['court'], '東京家裁八王子支部')
        self.assertIsNone(rows[0]['ndl_toc_raw'])
        self.assertIsNone(rows[1]['ndl_toc_raw'])
        verify.verify(self.root, self.dist)

    def test_all_null_same_citation_slots_preserved(self):
        entry = self.supplement['entries'][1]
        entry['entry_no'] = 'Appendix 1①②③'

        entry['cases'] = [case('Appendix 1'+n,CITATION,None) for n in '①②③']
        self.prepare()
        generate.build(self.root,self.dist)
        import gzip
        rows = json.loads(gzip.decompress((self.dist / generate.FILE).read_bytes()))['rows'][1:]
        self.assertEqual([(r['entry_no'],r['hanrei_id']) for r in rows],[("Appendix 1"+n,None) for n in '①②③'])
        verify.verify(self.root,self.dist)

    def test_null_before_linked_slot_preserved(self):
        entry = self.supplement['entries'][1]
        entry['entry_no'] = 'Appendix 1①②'

        entry['cases'] = [case('Appendix 1①',CITATION,None),case('Appendix 1②',CITATION,'34')]
        self.prepare()
        generate.build(self.root,self.dist)
        import gzip
        rows = json.loads(gzip.decompress((self.dist / generate.FILE).read_bytes()))['rows'][1:]
        self.assertEqual([(r['entry_no'],r['hanrei_id']) for r in rows], [('Appendix 1①',None),('Appendix 1②','34')])
        verify.verify(self.root,self.dist)

    def test_ndl_omitted_case_two_urls(self):
        entry = self.supplement['entries'][0]
        (self.dist / 'ndl-toc-list-intermediate.xlsx').unlink()
        self.rdf.write_text(rdf_record('issue-1','61巻1号(通号269) 2025年2月',[
            ('a1','61(1)=269:2025.2','記事[最高裁平成7.12.15判決 他] (試験判例百選)')]), encoding='utf-8')
        entry.update(entry_no='1①②',yuhikaku_toc_url=TOC_URL,
                     cases=[case('1①','最一小判平成7・12・15','12'),case('1②',CITATION,'34')])
        self.prepare()
        build_ndl(self.rdf,self.dist/'ndl-toc-list-intermediate.xlsx')
        generate.build(self.root,self.dist)
        import gzip
        rows=json.loads(gzip.decompress((self.dist/generate.FILE).read_bytes()))['rows'][:2]
        self.assertEqual([r['ndl_toc_url'] for r in rows],[NDL+'a1']*2)
        self.assertEqual([r['yuhikaku_toc_url'] for r in rows],[TOC_URL]*2)
        self.assertEqual([r['year'] for r in rows],[1995,1989])
        verify.verify(self.root,self.dist)

    def test_invalid_slot_contracts(self):
        baseline=copy.deepcopy(self.supplement['entries'][1])
        for cases in [[case('Appendix 1①',CITATION,'12')],
                      [case('Appendix 1②',CITATION,'12'),case('Appendix 1①',CITATION,'34')],
                      [case('Appendix 1①',CITATION,'12'),case('Appendix 1②',CITATION,'12')],
                      [case('Appendix 1①',CITATION,None),case('Appendix 1①',CITATION,'12'),case('Appendix 1②',CITATION,'34')],
                      [case('Appendix 1①',None,'12'),case('Appendix 1②',CITATION,'34')]]:
            with self.subTest(cases=cases):
                entry=copy.deepcopy(baseline)
                entry.update(entry_no='Appendix 1①②',cases=cases)

                self.supplement['entries'][1]=entry
                self.prepare()
                with self.assertRaises(ValueError):generate.build(self.root,self.dist)

    def test_manifest_boolean_rejected(self):
        generate.build(self.root, self.dist)
        path = self.dist / 'manifest.json'
        value = json.loads(path.read_bytes())
        value['schema_version'] = True
        path.write_text(json.dumps(value), encoding='utf-8')
        with self.assertRaises((ValueError, AssertionError)):
            verify.verify(self.root, self.dist)

    def test_source_unknown_field_rejected(self):
        self.supplement['entries'][0]['private_note'] = 'not for release'
        self.prepare()
        with self.assertRaises(ValueError):
            generate.build(self.root, self.dist)

    def test_duplicate_entry_number_rejected(self):
        self.supplement['entries'][1]['entry_no'] = '1'
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'duplicate article'):
            generate.build(self.root, self.dist)

    def test_unknown_book_rejected(self):
        self.supplement['entries'][1]['ndl_book_url'] = BOOK+'-unknown'
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'missing NDL book'):
            generate.build(self.root, self.dist)

    def test_unknown_article_rejected(self):
        self.supplement['entries'][0]['ndl_toc_url'] = NDL+'orphan'
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'unknown NDL article'):
            generate.build(self.root, self.dist)

    def test_reference_selection_and_new_ndl_promotion(self):
        # Explicit reviewed key, no automatic title matching.
        (self.dist / 'ndl-toc-list-intermediate.xlsx').unlink()
        refs = [
            ('a1','61(1)=269:2025.2','記事[最判平成7.12.15] (試験判例百選)'),
            ('a2','61(1)=269:2025.2','別の記事[最高裁平成元.10.26第二小法廷判決] (試験判例百選 ; 分類)'),
        ]
        self.rdf.write_text(rdf_record('issue-1','61巻1号(通号269) 2025年2月',refs), encoding='utf-8')
        self.supplement['entries'][1].update(ndl_toc_url=NDL+'a2',toc=None,yuhikaku_toc_url=None)
        for item in self.supplement['entries'][1]['cases']:item['toc_case_info']=None
        self.prepare()
        build_ndl(self.rdf, self.dist / 'ndl-toc-list-intermediate.xlsx')
        generate.build(self.root,self.dist)
        import gzip
        row = json.loads(gzip.decompress((self.dist / generate.FILE).read_bytes()))['rows'][1]
        self.assertEqual(row['toc_heading'], '別の記事')
        self.assertEqual(row['ndl_toc_url'], NDL+'a2')
        self.assertIsNone(row['yuhikaku_toc_url'])
        verify.verify(self.root,self.dist)

    def test_reference_missing_citation_requires_supplement(self):
        (self.dist/'ndl-toc-list-intermediate.xlsx').unlink()
        self.rdf.write_text(rdf_record('issue-1','61巻1号(通号269) 2025年2月',[
            ('a1','61(1)=269:2025.2','記事[最判平成7.12.15] (試験判例百選)'),
            ('a2','61(1)=269:2025.2','別の記事 (試験判例百選 ; 分類)')]), encoding='utf-8')
        entry=self.supplement['entries'][1]
        entry.update(ndl_toc_url=NDL+'a2',toc=None,yuhikaku_toc_url=None)
        for item in entry['cases']:item['toc_case_info']=None
        self.prepare()
        build_ndl(self.rdf,self.dist/'ndl-toc-list-intermediate.xlsx')
        with self.assertRaisesRegex(ValueError,'missing individual citation'):
            generate.build(self.root,self.dist)
        entry['yuhikaku_toc_url']=TOC_URL
        for item in entry['cases']:item['toc_case_info']=CITATION
        self.prepare()
        generate.build(self.root,self.dist)
        verify.verify(self.root,self.dist)

    def test_existing_output_protected(self):
        generate.build(self.root,self.dist)
        before = {p.name:p.read_bytes() for p in self.dist.iterdir()}
        with self.assertRaisesRegex(ValueError, 'output must contain only'):
            generate.build(self.root,self.dist)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.dist.iterdir()})

    def test_supplement_version_type(self):
        self.supplement['data_version'] = True
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'data_version type'):
            generate.build(self.root,self.dist)

    def test_no_description_sheet(self):
        from openpyxl import load_workbook
        with self.subTest(stage='intermediate'):
            book = load_workbook(self.dist / generate.INTERMEDIATE, read_only=True)
            try:
                self.assertEqual(len(book.sheetnames), 6)
                self.assertNotIn('説明', book.sheetnames)
                self.assertEqual(book.worksheets[0]['F1'].value, 'NDL目次（原文）')
            finally:
                book.close()

    def test_source_distinction(self):
        self.prepare()
        generate.build(self.root, self.dist)
        import gzip
        data = json.loads(gzip.decompress((self.dist / generate.FILE).read_bytes()))
        self.assertEqual(data['schema_version'], 4)
        self.assertEqual(data['creator'], 'piccoripico')
        self.assertEqual(data['license']['id'], 'CC-BY-4.0')
        self.assertEqual(data['sources'][2]['provider'], '裁判所')
        self.assertEqual(data['rows'][0]['ndl_toc_raw'], '記事[最判平成7.12.15] (試験判例百選)')
        self.assertIsNone(data['rows'][1]['ndl_toc_raw'])
        self.assertNotIn('toc_raw', data['rows'][0])
        verify.verify(self.root, self.dist)

    def test_legacy_raw_rejected(self):
        self.supplement['entries'][1]['toc']['toc_raw'] = '別の記事 —最二小判平成元・10・26'
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'supplement TOC fields'):
            generate.build(self.root, self.dist)
