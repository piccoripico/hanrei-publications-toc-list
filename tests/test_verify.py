"""Independent verification tests for verify.py (schema v6, 5-series)."""
import ast
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from openpyxl import load_workbook

import build_ndl
import generate
import verify
from test_generate import build_stage1_and_lock

ROOT = Path(__file__).resolve().parents[1]


class VerifyIndependenceAndNegativeTests(unittest.TestCase):
    def test_verify_does_not_import_builders(self):
        tree = ast.parse((ROOT / 'verify.py').read_text(encoding='utf-8'))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(a.name.split('.')[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split('.')[0])
        self.assertNotIn('build_ndl', imported)
        self.assertNotIn('generate', imported)

    def test_control_passes_and_mutations_rejected_for_intended_reasons(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs, lock_path, dist = build_stage1_and_lock(root)
            generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)

            status = verify.verify_all(inputs_dir=inputs, lock_path=lock_path, output_dir=dist)
            self.assertEqual(status, 'GO_GENERATION_ONLY')

            repeat = root / 'repeat'
            repeat.mkdir()
            build_ndl.build(inputs, repeat / 'ndl-toc-list-intermediate.xlsx')
            generate.generate(inputs_dir=inputs, lock_path=lock_path, output_dir=repeat)
            rep_status = verify.verify_all(
                inputs_dir=inputs, lock_path=lock_path, output_dir=dist, reproduce_dir=repeat,
            )
            self.assertEqual(rep_status, 'GO_REPRODUCIBILITY')

            # Negative 1: tamper distribution Excel cell
            bad_dist1 = root / 'bad_dist1'
            bad_dist1.mkdir()
            for f in dist.iterdir():
                (bad_dist1 / f.name).write_bytes(f.read_bytes())
            wb = load_workbook(bad_dist1 / 'hanrei-publications-toc-list.xlsx')
            wb['判例解説刊行物目次リスト']['H2'] = '改ざん見出し'
            wb.save(bad_dist1 / 'hanrei-publications-toc-list.xlsx')
            wb.close()
            with self.assertRaisesRegex(verify.VerificationError, 'Excel'):
                verify.verify_all(inputs_dir=inputs, lock_path=lock_path, output_dir=bad_dist1)

            # Negative 2: tamper manifest sha256
            bad_dist2 = root / 'bad_dist2'
            bad_dist2.mkdir()
            for f in dist.iterdir():
                (bad_dist2 / f.name).write_bytes(f.read_bytes())
            mp = bad_dist2 / 'manifest.json'
            m = json.loads(mp.read_text(encoding='utf-8'))
            m['payload']['sha256'] = '0' * 64
            mp.write_text(json.dumps(m, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
            with self.assertRaisesRegex(verify.VerificationError, 'manifest'):
                verify.verify_all(inputs_dir=inputs, lock_path=lock_path, output_dir=bad_dist2)

            # Negative 3: trailing byte on distribution json.gz
            bad_dist3 = root / 'bad_dist3'
            bad_dist3.mkdir()
            for f in dist.iterdir():
                (bad_dist3 / f.name).write_bytes(f.read_bytes())
            gzp = bad_dist3 / 'hanrei-publications-toc-list.json.gz'
            gzp.write_bytes(gzp.read_bytes() + b'X')
            with self.assertRaisesRegex(verify.VerificationError, 'gzip'):
                verify.verify_all(inputs_dir=inputs, lock_path=lock_path, output_dir=bad_dist3)

            # Negative 4: tamper court_detail_url inside json.gz (with re-signed manifest)
            bad_dist4 = root / 'bad_dist4'
            bad_dist4.mkdir()
            for f in dist.iterdir():
                (bad_dist4 / f.name).write_bytes(f.read_bytes())
            gzp4 = bad_dist4 / 'hanrei-publications-toc-list.json.gz'
            payload = json.loads(gzip.decompress(gzp4.read_bytes()).decode('utf-8'))
            for r in payload['rows']:
                if r['hanrei_id'] is not None:
                    r['court_detail_url'] = 'https://www.courts.go.jp/hanrei/999999/detail2/index.html'
                    break
            raw4 = (json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
            gz4 = gzip.compress(raw4, compresslevel=9, mtime=0)
            gzp4.write_bytes(gz4)
            mp4 = bad_dist4 / 'manifest.json'
            m4 = json.loads(mp4.read_text(encoding='utf-8'))
            m4['payload']['gzip_bytes'] = len(gz4)
            m4['payload']['json_bytes'] = len(raw4)
            m4['payload']['sha256'] = hashlib.sha256(gz4).hexdigest()
            mp4.write_text(json.dumps(m4, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
            with self.assertRaisesRegex(verify.VerificationError, 'court_detail_url'):
                verify.verify_all(inputs_dir=inputs, lock_path=lock_path, output_dir=bad_dist4)

            # Negative 5: tamper Excel native hyperlink target URL
            bad_dist5 = root / 'bad_dist5'
            bad_dist5.mkdir()
            for f in dist.iterdir():
                (bad_dist5 / f.name).write_bytes(f.read_bytes())
            wb5 = load_workbook(bad_dist5 / 'hanrei-publications-toc-list.xlsx')
            wb5['判例解説刊行物目次リスト']['V2'].hyperlink = 'https://example.com/tampered'
            wb5.save(bad_dist5 / 'hanrei-publications-toc-list.xlsx')
            wb5.close()
            with self.assertRaisesRegex(verify.VerificationError, 'hyperlinks'):
                verify.verify_all(inputs_dir=inputs, lock_path=lock_path, output_dir=bad_dist5)


if __name__ == '__main__':
    unittest.main()
