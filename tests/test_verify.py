"""Independent schema checks use only small synthetic data."""
import copy
import gzip
import hashlib
import unittest

import verify


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.plain = b'{}\n'
        self.packed = gzip.compress(self.plain, mtime=0)
        self.manifest = {
            'schema_version': 4, 'data_version': 1,
            'payload': {'file': 'hyakusen-toc-list.json.gz', 'gzip_bytes': len(self.packed),
                        'json_bytes': len(self.plain), 'sha256': hashlib.sha256(self.packed).hexdigest()},
        }

    def test_valid_manifest(self):
        verify.validate_manifest(self.manifest, self.packed, self.plain, 1)

    def test_invalid_manifest(self):
        changes = [
            lambda m: m.__setitem__('schema_version', True),
            lambda m: m.__setitem__('schema_version', 2),
            lambda m: m.__setitem__('data_version', 1.0),
            lambda m: m['payload'].__setitem__('gzip_bytes', float(m['payload']['gzip_bytes'])),
            lambda m: m['payload'].__setitem__('json_bytes', str(m['payload']['json_bytes'])),
            lambda m: m['payload'].__setitem__('sha256', '0'*64),
            lambda m: m.__setitem__('unexpected', None),
            lambda m: m['payload'].__setitem__('unexpected', 'x'),
            lambda m: m['payload'].pop('sha256'),
        ]
        for change in changes:
            with self.subTest(change=change):
                manifest=copy.deepcopy(self.manifest); change(manifest)
                with self.assertRaises(AssertionError):
                    verify.validate_manifest(manifest, self.packed, self.plain, 1)


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.payload = {'schema_version':4, 'data_version':1, 'creator':'piccoripico', 'license':copy.deepcopy(verify.EXPECTED_LICENSE),
                        'sources':copy.deepcopy(verify.EXPECTED_SOURCES), 'rows':[]}

    def test_valid_metadata(self):
        verify.validate_metadata(self.payload, 1)

    def test_invalid_metadata(self):
        changes = [
            lambda d: d['sources'][0].__setitem__('private_note','internal'),
            lambda d: d['sources'][1].__setitem__('title','different'),
            lambda d: d['sources'][2].__setitem__('provider', 'piccoripico'),
            lambda d: d['sources'][0].pop('title'),
            lambda d: d.__setitem__('sources', {}),
            lambda d: d.__setitem__('private_note','internal'),
            lambda d: d.__setitem__('license','CC-BY-NC-4.0'),
            lambda d: d['license'].__setitem__('scope','all rights'),
            lambda d: d.__setitem__('creator','NDL'),
            lambda d: d.__setitem__('schema_version',True),
            lambda d: d.__setitem__('schema_version',2),
            lambda d: d['sources'][2].pop('provider', None),
        ]
        for change in changes:
            with self.subTest(change=change):
                payload=copy.deepcopy(self.payload); change(payload)
                with self.assertRaises(AssertionError): verify.validate_metadata(payload, 1)

    def test_previous_attribution_rejected(self):
        changes = [
            lambda d: d['sources'][0].__setitem__('title', '国立国会図書館 書誌・雑誌記事索引データ'),
            lambda d: d['sources'][1].__setitem__('title', '判例百選の同版公式目次'),
            lambda d: d['sources'][2].__setitem__('source_url', 'https://www.courts.go.jp/'),
            lambda d: d['license'].__setitem__('scope', '本プロジェクトが権利を有する範囲。NDL由来情報にはNDLの利用条件が適用され、第三者の著作物を再許諾しない。'),
        ]
        for change in changes:
            with self.subTest(change=change):
                payload = copy.deepcopy(self.payload)
                change(payload)
                with self.assertRaises(AssertionError):
                    verify.validate_metadata(payload, 1)

    def test_duplicate_and_nonfinite_json(self):
        for invalid in [b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":Infinity}']:
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError): verify.load(invalid)


if __name__=='__main__': unittest.main()
