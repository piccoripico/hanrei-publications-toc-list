"""Contract tests verifying SPEC/code/schema alignment across all 5 series."""
import json
from pathlib import Path
import unittest

import build_ndl
import generate
import verify

ROOT = Path(__file__).resolve().parents[1]


class ContractTests(unittest.TestCase):
    def test_schema_v6_columns_and_series_catalog_match(self):
        self.assertEqual(len(generate.DIST_COLUMNS), 30)
        self.assertEqual(len(generate.DIST_HEADERS), 30)
        self.assertEqual(len(verify.DIST_COLUMNS), 30)
        self.assertEqual(generate.DIST_COLUMNS, verify.DIST_COLUMNS)
        self.assertEqual(generate.DIST_HEADERS, verify.DIST_HEADERS)
        self.assertEqual(generate.SCHEMA_VERSION, 6)
        self.assertEqual(verify.SCHEMA_VERSION, 6)
        self.assertEqual(len(build_ndl.SERIES_CATALOG), 5)

    def test_docs_headings_and_lf_contract(self):
        spec_ja = (ROOT / 'docs' / 'SPEC.md').read_bytes()
        spec_en = (ROOT / 'docs' / 'SPEC.en.md').read_bytes()
        self.assertNotIn(b'\r', spec_ja)
        self.assertNotIn(b'\r', spec_en)
        ja_h = [l.split(' ')[0] for l in spec_ja.decode('utf-8').splitlines() if l.startswith('#')]
        en_h = [l.split(' ')[0] for l in spec_en.decode('utf-8').splitlines() if l.startswith('#')]
        self.assertEqual(ja_h, en_h)

    def test_inputs_lock_has_six_roles(self):
        lock_path = ROOT / 'inputs.lock.json'
        if lock_path.is_file():
            lock = json.loads(lock_path.read_text(encoding='utf-8'))
            self.assertEqual(
                set(lock.keys()),
                {'rdf_hyakusen', 'rdf_watch', 'rdf_remarks', 'rdf_hoso_jiho', 'rdf_jurist', 'supplement'},
            )



    def test_core_scripts_do_not_import_tools(self):
        import ast
        forbidden = {'tools'} | {p.stem for p in (ROOT / 'tools').glob('*.py')}
        for script in ('build_ndl.py', 'generate.py', 'verify.py', 'verify_ndl.py'):
            tree = ast.parse((ROOT / script).read_text(encoding='utf-8'))
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(a.name.split('.')[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split('.')[0])
            self.assertEqual(imported & forbidden, set(), f'{script} must not import tools')

if __name__ == '__main__':
    unittest.main()
