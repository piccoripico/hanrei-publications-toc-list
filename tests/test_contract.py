"""Fast tests: synthetic records, no research data or network required."""
import copy
import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import generate


def sample_row():
    row = dict.fromkeys(generate.COLUMNS)
    row.update({
        'volume_issue': 'vol 1', 'issue': 1, 'publication_month': '2020-01',
        'book_title': 'Book', 'ndl_book_url': 'https://ndlsearch.ndl.go.jp/books/book',
        'ndl_toc_raw': None, 'toc_heading': 'Title',
        'case_info_parse_status': '解析成功（警告なし）', 'entry_no': '1',
        'yuhikaku_toc_url': 'https://yuhikaku.com/list/lawlibrary/B0001',
        'hanrei_id': '1',
    })
    return row


class RowTests(unittest.TestCase):
    def test_valid_row(self):
        generate.validate_rows([sample_row()])

    def test_invalid_rows(self):
        changes = {
            'wrong_type': {'issue': '1'}, 'boolean_integer': {'issue': True},
            'extra_field': {'private_note': 'internal'},
            'missing_book': {'ndl_book_url': None},
            'synthetic_raw': {'ndl_toc_raw': 'synthetic'},
            'missing_raw': {'ndl_toc_url': 'https://ndlsearch.ndl.go.jp/books/article'},
            'missing_urls': {'yuhikaku_toc_url': None},
            'wrong_publisher_url': {'yuhikaku_toc_url': 'https://example.com/'},
            'legacy_array': {'hanrei_id': ['1', '2']},
            'numeric_id': {'hanrei_id': 1},
            'empty_id': {'hanrei_id': ''},
            'negative_id': {'hanrei_id': '-1'},
        }
        for name, change in changes.items():
            with self.subTest(name=name):
                row = sample_row(); row.update(change)
                with self.assertRaises(ValueError):
                    generate.validate_rows([row])

    def test_duplicate_article(self):
        with self.assertRaisesRegex(ValueError, 'duplicate article'):
            generate.validate_rows([sample_row(), sample_row()])

    def test_nonempty_output(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp); (path/'keep').write_bytes(b'protected')
            with self.assertRaises(ValueError):
                generate.write_payload([sample_row()], 1, path)
            self.assertEqual((path/'keep').read_bytes(), b'protected')

    def test_deterministic_payload(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for temp in [a, b]:
                generate.write_payload([sample_row()], 1, Path(temp))
            for name in ['manifest.json', generate.FILE]:
                self.assertEqual((Path(a)/name).read_bytes(), (Path(b)/name).read_bytes())
            packed = (Path(a)/generate.FILE).read_bytes()
            plain = gzip.decompress(packed)
            manifest = json.loads((Path(a)/'manifest.json').read_bytes())
            self.assertEqual(json.loads(plain)['rows'], [sample_row()])
            self.assertEqual(manifest['payload'], {
                'file': generate.FILE, 'gzip_bytes': len(packed), 'json_bytes': len(plain),
                'sha256': hashlib.sha256(packed).hexdigest(),
            })


class AttributionTests(unittest.TestCase):
    def test_public_attribution(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            generate.write_payload([sample_row()], 5, path)
            data = json.loads(gzip.decompress((path / generate.FILE).read_bytes()))
        self.assertEqual(data['schema_version'], 4)
        self.assertEqual(data['data_version'], 5)
        self.assertEqual(data['creator'], 'piccoripico')
        self.assertEqual(data['license'], {
            'id': 'CC-BY-4.0', 'url': 'https://creativecommons.org/licenses/by/4.0/',
            'scope': '本プロジェクトによる加工・補完部分。NDLサーチから取得したデータには国立国会図書館の利用条件が適用される。',
        })
        self.assertEqual(data['sources'], [
            {'title': '国立国会図書館サーチ（NDLサーチ）', 'provider': '国立国会図書館',
             'source_url': 'https://ndlsearch.ndl.go.jp/',
             'terms_url': 'https://www.ndl.go.jp/data/data_service/quickguide',
             'transformations': '書誌・雑誌記事索引データの抽出・整形、裁判等情報の構造化。NDLサーチの記事ラベルの原文を保持。'},
            {'title': '有斐閣Online', 'provider': '有斐閣', 'source_url': 'https://yuhikaku.com/',
             'transformations': '不足する目次・個別裁判等情報の補完、掲載番号の調査・付与、補完元URLの付加。'},
            {'title': '裁判例検索', 'provider': '裁判所',
             'source_url': 'https://www.courts.go.jp/hanrei/search2/index.html',
             'transformations': '裁判所ウェブサイトの「裁判例検索」と対応付けたhanrei_idの付与。'},
        ])


class InputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'inputs').mkdir()
        self.pins = {}
        for role in generate.INPUT_ROLES:
            data = role.encode()
            name = generate.INPUT_ROLES[role]
            (self.root/'inputs'/name).write_bytes(data)
            self.pins[role] = {'file': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        self.write_lock()

    def write_lock(self):
        (self.root/'inputs.lock.json').write_text(json.dumps(self.pins), encoding='utf-8')

    def test_verified_inputs(self):
        self.assertEqual(set(generate.verify_inputs(self.root)), set(generate.INPUT_ROLES))

    def test_missing_input(self):
        (self.root/'inputs/ndl.rdf').unlink()
        with self.assertRaises((ValueError, FileNotFoundError)):
            generate.verify_inputs(self.root)

    def test_tampered_input(self):
        (self.root/'inputs/supplement.json').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'input hash'):
            generate.verify_inputs(self.root)

    def test_bad_lock(self):
        for change in [
            lambda p: p.pop('supplement'),
            lambda p: p['rdf'].__setitem__('file', '../workbook.test'),
            lambda p: p['rdf'].__setitem__('bytes', True),
            lambda p: p['rdf'].__setitem__('private_note', 'x'),
            lambda p: p['rdf'].__setitem__('file', p['supplement']['file']),
        ]:
            with self.subTest(change=change):
                old = copy.deepcopy(self.pins)
                change(self.pins); self.write_lock()
                with self.assertRaises(ValueError): generate.verify_inputs(self.root)
                self.pins = old; self.write_lock()

    def test_build_checks_inputs_before_conversion(self):
        (self.root/'inputs/supplement.json').write_bytes(b'changed')
        with patch.object(generate, 'build_rows') as build:
            with self.assertRaisesRegex(ValueError, 'input hash'):
                generate.build(self.root, self.root/'dist')
            build.assert_not_called()
            self.assertFalse((self.root/'dist').exists())


if __name__ == '__main__':
    unittest.main()
