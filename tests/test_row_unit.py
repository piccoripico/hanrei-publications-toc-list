import unittest
import generate
import build_ndl

class RowUnitTests(unittest.TestCase):
    def test_public_columns(self):
        self.assertEqual(len(generate.COLUMNS),22)
        self.assertNotIn('ndl_article_key',generate.COLUMNS)
        self.assertNotIn('case_ids',generate.COLUMNS)
        self.assertEqual(generate.COLUMNS[-1],'hanrei_id')
        self.assertEqual(generate.COLUMNS[8:10],('entry_no','court'))
        self.assertEqual(generate.COLUMNS[18], 'case_info_parse_status')
        self.assertNotIn('extraction_status', generate.COLUMNS)

    def test_intermediate_columns(self):
        self.assertNotIn('NDL記事キー',build_ndl.MAIN_HEADER)
        self.assertIn('目次（裁判等情報）',build_ndl.MAIN_HEADER)

    def test_individual_citation(self):
        parsed=generate.short_citation('公取委相談事例平成14・3・29')
        self.assertEqual(parsed['authority'],'公取委')
        self.assertEqual(parsed['decision_type'],'相談事例')
        self.assertEqual(parsed['year'],2002)

    def test_slot_numbers(self):
        self.assertEqual(generate.slot_numbers('Appendix 33①②'),['Appendix 33①','Appendix 33②'])
        self.assertEqual(generate.slot_numbers('35'),['35'])
