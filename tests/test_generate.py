"""Unit and integration tests for generate.py (schema v5, 5-series Option 1 full listing)."""
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import build_ndl
import generate
from test_build_ndl import URL, make_five_series_inputs


def build_stage1_and_lock(root, data_version=1, extra_entries=(), drop_urls=(), mutator=None):
    inputs = make_five_series_inputs(root)
    dist = root / 'dist'
    dist.mkdir(parents=True, exist_ok=True)
    inter = dist / 'ndl-toc-list-intermediate.xlsx'
    build_ndl.build(inputs, inter)

    sources = build_ndl.read_all_sources(inputs)
    master = build_ndl.build_master(sources)

    # Build Option 1 full-listing supplement.json from primary sheet
    entries = []
    hyak_seq = 0
    for row in master.main:
        series, _, _, _, _, _, book_url, _, _, _, court, _, _, _, _, _, _, _, _, _, toc_url = row
        if toc_url in drop_urls:
            continue
        if series == '判例百選':
            hyak_seq += 1
            eno = str(hyak_seq)
            hid = '52877' if court == '最高裁判所' else None
        else:
            eno = None
            hid = '80447' if (series == '新・判例解説Watch' and court == '最高裁判所') else None
        entries.append({
            'series': series,
            'ndl_book_url': book_url,
            'ndl_toc_url': toc_url,
            'entry_no': eno,
            'toc': None,
            'publisher_toc_url': None,
            'cases': [{'entry_no': eno, 'toc_case_info': None, 'hanrei_id': hid}],
        })

    # Add a publisher-added Hyakusen entry (Yuhikaku-only) to test §2.4 & short-form parsing
    hyak_book_url = URL + 'R100000002-I000000021418-i1'
    entries.insert(2, {
        'series': '判例百選',
        'ndl_book_url': hyak_book_url,
        'ndl_toc_url': None,
        'entry_no': '3①②',
        'toc': {'toc_heading': '補完見出しテスト'},
        'publisher_toc_url': 'https://yuhikaku.com/list/lawlibrary/B0278',
        'cases': [
            {'entry_no': '3①', 'toc_case_info': '最一小判昭和33・6・19', 'hanrei_id': '52877'},
            {'entry_no': '3②', 'toc_case_info': '名古屋高金沢支判平成20・3・26', 'hanrei_id': None},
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
            generate.parse_supplement_case_info('公取委企業結合事例令和2・8・4'),
            [None, '公正取引委員会', '令和', 2, 2020, 8, 4, None, '企業結合事例', '裁判所以外の機関'],
        )
        with self.assertRaises(generate.GenerationError):
            generate.parse_supplement_case_info('不明形式平成20・1・1')


class GenerateIntegrationTests(unittest.TestCase):
    def test_generate_five_series_distribution_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root)
            generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

            json_gz = dist / 'hanrei-publications-toc-list.json.gz'
            xlsx = dist / 'hanrei-publications-toc-list.xlsx'
            manifest_p = dist / 'manifest.json'
            self.assertTrue(json_gz.is_file() and xlsx.is_file() and manifest_p.is_file())
            self.assertEqual(len(list(dist.iterdir())), 4)

            # Check canonical gzip header & JSON payload
            gz_bytes = json_gz.read_bytes()
            self.assertEqual(gz_bytes[:10], bytes.fromhex('1f8b08000000000002ff'))
            raw_json = gzip.decompress(gz_bytes)
            self.assertTrue(raw_json.endswith(b'\n'))
            payload = json.loads(raw_json.decode('utf-8'))
            self.assertEqual(payload['schema_version'], 5)
            self.assertEqual(payload['data_version'], 1)
            self.assertEqual(payload['creator'], 'piccoripico')
            self.assertEqual(len(payload['series_catalog']), 5)
            self.assertEqual(len(payload['rows']), 19)  # 17 NDL + 2 publisher-added slots
            self.assertEqual(len(payload['rows'][0]), 24)

            manifest = json.loads(manifest_p.read_text(encoding='utf-8'))
            self.assertEqual(manifest['schema_version'], 5)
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

    def test_rejects_mixed_null_and_id_in_same_slot(self):
        def mutate(supp):
            for e in supp['entries']:
                if e['ndl_toc_url'] == URL + 'R000000004-Iw1':
                    e['cases'] = [
                        {'entry_no': None, 'toc_case_info': None, 'hanrei_id': '80447'},
                        {'entry_no': None, 'toc_case_info': None, 'hanrei_id': None},
                    ]
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate)
            with self.assertRaises(generate.GenerationError):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

    def test_rejects_both_urls_null(self):
        def mutate(supp):
            for e in supp['entries']:
                if e['ndl_toc_url'] is None:
                    e['publisher_toc_url'] = None
                    break
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root, mutator=mutate)
            with self.assertRaises(generate.GenerationError):
                generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)


if __name__ == '__main__':
    unittest.main()
