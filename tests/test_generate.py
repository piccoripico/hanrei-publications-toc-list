"""Unit and integration tests for generate.py (schema v6, 5-series Option 1 full listing)."""
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import build_ndl
import generate
from test_build_ndl import URL, make_five_series_inputs


def _make_case(entry_no, toc_case_info=None, hanrei_id=None, court_detail_section=None, jftc_document_key=None, jftc_pdf_url=None):
    return {
        'entry_no': entry_no,
        'toc_case_info': toc_case_info,
        'hanrei_id': hanrei_id,
        'court_detail_section': court_detail_section,
        'jftc_document_key': jftc_document_key,
        'jftc_pdf_url': jftc_pdf_url,
    }


def build_stage1_and_lock(root, data_version=1, extra_entries=(), drop_urls=(), mutator=None):
    inputs = make_five_series_inputs(root)
    dist = root / 'dist'
    dist.mkdir(parents=True, exist_ok=True)
    inter = dist / 'ndl-toc-list-intermediate.xlsx'
    build_ndl.build(inputs, inter)

    sources = build_ndl.read_all_sources(inputs)
    master = build_ndl.build_master(sources)

    entries = []
    hyak_seq = 0
    for row in master.main:
        series, _, _, _, _, _, _, _, _, court, _, _, _, _, _, _, _, _, _, book_url, toc_url = row
        if toc_url in drop_urls:
            continue
        if series == '判例百選':
            hyak_seq += 1
            eno = str(hyak_seq)
            hid, sec = ('52877', 2) if court == '最高裁判所' else (None, None)
        else:
            eno = None
            hid, sec = ('80447', 2) if (series == '新・判例解説Watch' and court == '最高裁判所') else (None, None)
        entries.append({
            'series': series,
            'ndl_search_bib_url': book_url,
            'ndl_search_article_url': toc_url,
            'entry_no': eno,
            'toc': None,
            'publisher_toc_url': None,
            'cases': [_make_case(eno, None, hid, sec, None, None)],
        })

    hyak_book_url = URL + 'R100000002-I000000021418-i1'
    entries.insert(2, {
        'series': '判例百選',
        'ndl_search_bib_url': hyak_book_url,
        'ndl_search_article_url': None,
        'entry_no': '3①②',
        'toc': {'toc_heading': '補完見出しテスト'},
        'publisher_toc_url': 'https://yuhikaku.com/list/lawlibrary/B0278',
        'cases': [
            _make_case('3①', '最一小判昭和33・6・19', '52877', 2, None, None),
            _make_case('3②', '名古屋高金沢支判平成20・3・26', None, None, None, None),
        ],
    })
    entries.extend(extra_entries)

    supp = {'data_version': data_version, 'entries': entries}
    if mutator:
        mutator(supp)

    supp_path = inputs / 'supplement.json'
    supp_path.write_bytes((json.dumps(supp, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

    lock = {}
    for role, fname in [
        ('rdf_hyakusen', 'ndl-hyakusen.rdf.gz'),
        ('rdf_watch', 'ndl-watch.rdf.gz'),
        ('rdf_remarks', 'ndl-remarks.rdf.gz'),
        ('rdf_hoso_jiho', 'ndl-hoso-jiho.rdf.gz'),
        ('rdf_jurist', 'ndl-jurist.rdf.gz'),
        ('supplement', 'supplement.json'),
    ]:
        b = (inputs / fname).read_bytes()
        lock[role] = {'file': fname, 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()}
    lock_path = root / 'inputs.lock.json'
    lock_path.write_bytes((json.dumps(lock, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    return inputs, lock_path, dist


class ShortCaseInfoTests(unittest.TestCase):
    def test_parse_short_case_info_formal_names(self):
        self.assertEqual(
            generate.parse_supplement_case_info('最一小判昭和33・6・19'),
            ['最高裁判所', None, '昭和', 33, 1958, 6, 19, '第一小法廷', '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('最大決平成28・12・19'),
            ['最高裁判所', None, '平成', 28, 2016, 12, 19, '大法廷', '決定', '解析成功（警告なし）'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('大四民判昭和15・2・21'),
            ['大審院', None, '昭和', 15, 1940, 2, 21, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('大民連判大正13・10・7'),
            ['大審院', None, '大正', 13, 1924, 10, 7, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('知財高判平成19・6・13'),
            ['知的財産高等裁判所', None, '平成', 19, 2007, 6, 13, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('名古屋高金沢支判平成20・3・26'),
            ['名古屋高等裁判所金沢支部', None, '平成', 20, 2008, 3, 26, None, '判決', '解析成功（警告なし）'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('東京家八王子支審平成6・1・31'),
            ['東京家庭裁判所八王子支部', None, '平成', 6, 1994, 1, 31, None, '審判', '解析成功（警告なし）'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('公取委排除措置命令平成27・1・16'),
            [None, '公正取引委員会', '平成', 27, 2015, 1, 16, None, '排除措置命令', '裁判所以外の機関'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('公取委確約認定令和2・9・10'),
            [None, '公正取引委員会', '令和', 2, 2020, 9, 10, None, '確約認定', '裁判所以外の機関'],
        )
        self.assertEqual(
            generate.parse_supplement_case_info('公取委企業結合事例令和2・8・4'),
            [None, '公正取引委員会', '令和', 2, 2020, 8, 4, None, '企業結合事例', '裁判所以外の機関'],
        )
        with self.assertRaises(generate.GenerationError):
            generate.parse_supplement_case_info('不明形式平成20・1・1')


class GenerateIntegrationTests(unittest.TestCase):
    def test_generate_five_series_distribution_outputs_and_jftc_multi_row(self):
        def mutate(supp):
            for e in supp['entries']:
                if e['ndl_search_article_url'] == URL + 'R000000004-Iw1':
                    e['cases'] = [
                        _make_case(
                            None, '東京高判令和3・3・3', '80447', 4,
                            'R030303H31G09000013_', 'https://snk.jftc.go.jp/pdf/R030303H31G09000013_/set%20210303%20hanketu.pdf',
                        ),
                        _make_case(
                            None, '東京高判令和3・3・3', '80447', 4,
                            'R030303H31G09000014_', None,
                        ),
                    ]
                    break

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate)
            generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

            json_gz = dist / 'hanrei-publications-toc-list.json.gz'
            xlsx = dist / 'hanrei-publications-toc-list.xlsx'
            manifest_p = dist / 'manifest.json'
            self.assertTrue(json_gz.is_file() and xlsx.is_file() and manifest_p.is_file())
            self.assertEqual(len(list(dist.iterdir())), 4)

            gz_bytes = json_gz.read_bytes()
            self.assertEqual(gz_bytes[:10], bytes.fromhex('1f8b08000000000002ff'))
            raw_json = gzip.decompress(gz_bytes)
            self.assertTrue(raw_json.endswith(b'\n'))
            payload = json.loads(raw_json.decode('utf-8'))
            self.assertEqual(payload['schema_version'], 6)
            self.assertEqual(payload['data_version'], 1)
            self.assertEqual(payload['creator'], 'piccoripico')
            self.assertEqual(len(payload['series_catalog']), 5)
            self.assertEqual(len(payload['sources']), 4)
            self.assertEqual(payload['sources'][0]['terms_url'], 'https://www.ndl.go.jp/sitepolicy/terms')
            self.assertEqual(payload['sources'][3]['terms_url'], 'https://www.jftc.go.jp/kiyaku/')
            self.assertEqual(len(payload['rows']), 20)
            self.assertEqual(len(payload['rows'][0]), 30)

            split_rows = [r for r in payload['rows'] if r['ndl_search_article_url'] == URL + 'R000000004-Iw1']
            self.assertEqual(len(split_rows), 2)
            self.assertEqual(split_rows[0]['case_info_source'], 'NDL原文補正')
            self.assertEqual(split_rows[0]['court_detail_url'], 'https://www.courts.go.jp/hanrei/80447/detail4/index.html')
            self.assertEqual(split_rows[0]['court_full_text_pdf_url'], 'https://www.courts.go.jp/assets/hanrei/hanrei-pdf-80447.pdf')
            self.assertEqual(split_rows[0]['jftc_detail_url'], 'https://snk.jftc.go.jp/DC005/R030303H31G09000013_')
            self.assertIsNone(split_rows[1]['jftc_pdf_url'])

            manifest = json.loads(manifest_p.read_text(encoding='utf-8'))
            self.assertEqual(manifest['schema_version'], 6)
            self.assertEqual(manifest['payload']['file'], 'hanrei-publications-toc-list.json.gz')
            self.assertEqual(manifest['payload']['gzip_bytes'], len(gz_bytes))
            self.assertEqual(manifest['payload']['json_bytes'], len(raw_json))
            self.assertEqual(manifest['payload']['sha256'], hashlib.sha256(gz_bytes).hexdigest())

    def test_option1_rejects_unrecorded_primary_sheet_article(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drop_url = URL + 'R000000004-Iw1'
            inputs, lock_path, dist = build_stage1_and_lock(root, drop_urls={drop_url})
            with self.assertRaises(generate.GenerationError):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_rejects_extra_files_in_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root)
            (dist / 'stale.txt').write_text('x', encoding='utf-8')
            with self.assertRaises(generate.GenerationError):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_rejects_lock_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root)
            lock = json.loads(lock_path.read_text(encoding='utf-8'))
            lock['supplement']['sha256'] = '0' * 64
            lock_path.write_text(json.dumps(lock) + '\n', encoding='utf-8')
            with self.assertRaises(generate.GenerationError):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_rejects_multiple_hanrei_ids_in_same_slot(self):
        def mutate(supp):
            for e in supp['entries']:
                if e['ndl_search_article_url'] == URL + 'R000000004-Iw1':
                    e['cases'] = [
                        _make_case(None, None, '80447', 4, 'R030303H31G09000013_', None),
                        _make_case(None, None, '80448', 5, 'R030303H31G09000014_', None),
                    ]
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate)
            with self.assertRaisesRegex(generate.GenerationError, 'hanrei_id複数不可'):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_rejects_multi_row_slot_with_null_jftc_document_key(self):
        def mutate(supp):
            for e in supp['entries']:
                if e['ndl_search_article_url'] == URL + 'R000000004-Iw1':
                    e['cases'] = [
                        _make_case(None, None, '80447', 2, 'R030303H31G09000013_', None),
                        _make_case(None, None, '80447', 2, None, None),
                    ]
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate)
            with self.assertRaisesRegex(generate.GenerationError, 'jftc_document_key必須'):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_rejects_cross_row_section_or_jftc_pdf_conflict(self):
        def mutate_sec_conflict(supp):
            for e in supp['entries']:
                if e['ndl_search_article_url'] == URL + 'R000000004-Iw1':
                    e['cases'] = [_make_case(None, None, '52877', 5, None, None)]
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate_sec_conflict)
            with self.assertRaisesRegex(generate.GenerationError, 'court_detail_section不整合'):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

        def mutate_jftc_conflict(supp):
            hits = 0
            for e in supp['entries']:
                if e['ndl_search_article_url'] in (URL + 'R000000004-Iw1', URL + 'R000000004-Ir1'):
                    pdf = 'https://snk.jftc.go.jp/pdf/R030303H31G09000013_/a.pdf' if hits == 0 else None
                    e['cases'] = [_make_case(None, None, None, None, 'R030303H31G09000013_', pdf)]
                    hits += 1
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate_jftc_conflict)
            with self.assertRaisesRegex(generate.GenerationError, 'jftc_pdf_url不整合'):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_rejects_court_detail_section_mismatch_and_both_urls_null(self):
        def mutate_sec(supp):
            for e in supp['entries']:
                if e['ndl_search_article_url'] == URL + 'R000000004-Iw1':
                    e['cases'] = [_make_case(None, None, None, 4, None, None)]
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate_sec)
            with self.assertRaises(generate.GenerationError):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

        def mutate_urls(supp):
            for e in supp['entries']:
                if e['ndl_search_article_url'] is None:
                    e['publisher_toc_url'] = None
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate_urls)
            with self.assertRaises(generate.GenerationError):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_allows_percent_encoded_jftc_document_key(self):
        def mutate(supp):
            for e in supp['entries']:
                if e['ndl_search_article_url'] == URL + 'R000000004-Iw1':
                    e['cases'] = [_make_case(None, None, '80447', 2, 'R011112R0%EF%BC%91G05000626K', None)]
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate)
            generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)


if __name__ == '__main__':
    unittest.main()
