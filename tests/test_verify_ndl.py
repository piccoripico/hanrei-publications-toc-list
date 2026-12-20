"""Independent verification tests for verify_ndl (schema v5 rev.2, 5-series)."""
import ast
from pathlib import Path
import tempfile
import unittest
from openpyxl import load_workbook

import build_ndl
import verify_ndl
from test_build_ndl import make_five_series_inputs

ROOT = Path(__file__).resolve().parents[1]


class VerifierIndependenceTests(unittest.TestCase):
    def test_verify_ndl_does_not_import_builder(self):
        tree = ast.parse((ROOT / 'verify_ndl.py').read_text(encoding='utf-8'))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split('.')[0])
        self.assertNotIn('build_ndl', imported)
        self.assertNotIn('generate', imported)

    def test_control_passes_and_mutations_fail_for_intended_reasons(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = make_five_series_inputs(root)
            wb_path = root / 'ndl-toc-list-intermediate.xlsx'
            build_ndl.build(inputs, wb_path)

            sheets, per_series = verify_ndl.verify_ndl(wb_path, inputs)
            self.assertEqual(len(sheets['判例解説刊行物目次リスト']) - 1, 17)
            self.assertEqual(len(per_series), 5)

            tampered = root / 'tampered.xlsx'
            wb = load_workbook(wb_path)
            wb['判例解説刊行物目次リスト']['I2'] = '改ざん見出し'
            wb.save(tampered)
            wb.close()
            with self.assertRaisesRegex(verify_ndl.VerificationError, 'main derivation'):
                verify_ndl.verify_ndl(tampered, inputs)

            formula_wb = root / 'formula.xlsx'
            wb = load_workbook(wb_path)
            wb['判例解説刊行物目次リスト']['I2'] = '=1+1'
            wb.save(formula_wb)
            wb.close()
            with self.assertRaisesRegex(verify_ndl.VerificationError, '数式混入'):
                verify_ndl.verify_ndl(formula_wb, inputs)

            unfrozen = root / 'unfrozen.xlsx'
            wb = load_workbook(wb_path)
            wb['判例解説刊行物目次リスト'].freeze_panes = None
            wb.save(unfrozen)
            wb.close()
            with self.assertRaisesRegex(verify_ndl.VerificationError, 'ヘッダー固定不正'):
                verify_ndl.verify_ndl(unfrozen, inputs)

            bad_inputs = root / 'bad_inputs'
            bad_inputs.mkdir()
            for f in inputs.iterdir():
                (bad_inputs / f.name).write_bytes(f.read_bytes())
            target_gz = bad_inputs / 'ndl-remarks.rdf.gz'
            target_gz.write_bytes(target_gz.read_bytes() + b'X')
            with self.assertRaisesRegex(verify_ndl.VerificationError, 'gzip trailing bytes'):
                verify_ndl.verify_ndl(wb_path, bad_inputs)


    def test_independent_verifier_nen_dot_mixed_date(self):
        raw = '不作為の因果関係[最高裁平成元年.12.15第三小法廷決定] (刑法判例百選(1)第9版 総論 ; 不作為犯)'
        cit, heading = verify_ndl.independent_extract('判例百選', raw, '刑法判例百選(1)第9版 総論')
        self.assertEqual(cit, '最高裁平成元年.12.15第三小法廷決定')
        self.assertEqual(heading, '不作為の因果関係')
        self.assertEqual(
            verify_ndl.independent_parse(cit),
            ['最高裁判所', None, '平成', 1, 1989, 12, 15, '第三小法廷', '決定', '解析成功（警告なし）'],
        )
        self.assertFalse(verify_ndl.is_cit_cand('平成11年・10・11月分'))

    def test_reproducibility_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = make_five_series_inputs(root)
            out_a = root / 'a.xlsx'
            out_b = root / 'b.xlsx'
            build_ndl.build(inputs, out_a)
            build_ndl.build(inputs, out_b)
            verify_ndl.verify_intermediate_reproducibility(out_a, out_b, inputs)


if __name__ == '__main__':
    unittest.main()
