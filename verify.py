"""Independent acceptance verification. Does not import the generator."""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path
import re
import zlib
from verify_ndl import verify_ndl, read_sheets, row_dict, equal_rows, indexed
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
FIELDS = (
    'volume_issue issue publication_month book_title ndl_book_url ndl_toc_raw toc_heading '
    'toc_case_info entry_no court authority era era_year year month day chamber '
    'decision_type case_info_parse_status ndl_toc_url yuhikaku_toc_url hanrei_id'
).split()
NUM = set('issue era_year year month day'.split())
REQUIRED = set('volume_issue issue publication_month book_title ndl_book_url toc_heading '
               'case_info_parse_status entry_no'.split())
STRUCTURE = 'court authority era era_year year month day chamber decision_type'.split()
NDL_FIELDS = FIELDS[:8] + FIELDS[9:20]
NAME = 'hyakusen-toc-list.json.gz'
INPUT_ROLES = {'rdf': 'ndl.rdf', 'supplement': 'supplement.json'}
INTERMEDIATE = 'ndl-toc-list-intermediate.xlsx'
EXCEL = 'hyakusen-toc-list.xlsx'
EXPECTED_LICENSE = {
    'id': 'CC-BY-4.0',
    'url': 'https://creativecommons.org/licenses/by/4.0/',
    'scope': '本プロジェクトによる加工・補完部分。NDLサーチから取得したデータには国立国会図書館の利用条件が適用される。',
}
EXPECTED_SOURCES = [
    {
        'title': '国立国会図書館サーチ（NDLサーチ）',
        'provider': '国立国会図書館',
        'source_url': 'https://ndlsearch.ndl.go.jp/',
        'terms_url': 'https://www.ndl.go.jp/data/data_service/quickguide',
        'transformations': '書誌・雑誌記事索引データの抽出・整形、裁判等情報の構造化。NDLサーチの記事ラベルの原文を保持。',
    },
    {
        'title': '有斐閣Online',
        'provider': '有斐閣',
        'source_url': 'https://yuhikaku.com/',
        'transformations': '不足する目次・個別裁判等情報の補完、掲載番号の調査・付与、補完元URLの付加。',
    },
    {
        'title': '裁判例検索',
        'provider': '裁判所',
        'source_url': 'https://www.courts.go.jp/hanrei/search2/index.html',
        'transformations': '裁判所ウェブサイトの「裁判例検索」と対応付けたhanrei_idの付与。',
    },
]
checks = collections.Counter()


def ck(ok, label, detail=None):
    if not ok:
        raise AssertionError(f'{label}: {detail!r}')
    checks[label] += 1


def sha(data):
    return hashlib.sha256(data).hexdigest()


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def bad_constant(value):
    raise ValueError(value)


def load(data):
    return json.loads(data, object_pairs_hook=strict_pairs, parse_constant=bad_constant)


def pins(root):
    lock = load((root / 'inputs.lock.json').read_bytes())
    ck(type(lock) is dict and set(lock) == set(INPUT_ROLES), 'input_lock_roles')
    paths = {}
    filenames = set()
    for role, record in lock.items():
        ck(type(record) is dict and set(record) == {'file', 'bytes', 'sha256'}, 'input_lock_fields', role)
        name = record['file']
        ck(name == INPUT_ROLES[role], 'input_lock_role_name', role)
        ck(type(name) is str and bool(name) and name not in {'.', '..'}
           and Path(name).name == name and '/' not in name and '\\' not in name and ':' not in name
           and name not in filenames, 'input_lock_name', role)
        ck(type(record['bytes']) is int and record['bytes'] > 0
           and type(record['sha256']) is str and re.fullmatch('[0-9a-f]{64}', record['sha256']),
           'input_lock_types', role)
        path = root / 'inputs' / name
        data = path.read_bytes()
        ck(len(data) == record['bytes'] and sha(data) == record['sha256'], 'fixed_input', role)
        paths[role] = path
        filenames.add(name)
    return paths


def exact_equal(actual, expected):
    """JSON equality with strict types (bool is not int; int is not float)."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(exact_equal(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(exact_equal(a, b) for a, b in zip(actual, expected))
    return actual == expected


def validate_manifest(manifest, data, plain, version):
    expected = {
        'schema_version': 4, 'data_version': version,
        'payload': {'file': NAME, 'gzip_bytes': len(data), 'json_bytes': len(plain), 'sha256': sha(data)},
    }
    ck(exact_equal(manifest, expected), 'manifest_contract')


def validate_metadata(payload, version):
    ck(type(payload) is dict and list(payload) == ['schema_version', 'data_version', 'creator', 'license', 'sources', 'rows']
       and type(payload['schema_version']) is int and type(payload['data_version']) is int
       and payload['schema_version'] == 4 and payload['data_version'] == version and payload['creator'] == 'piccoripico'
       and exact_equal(payload['license'], EXPECTED_LICENSE),
       'metadata_contract')
    ck(exact_equal(payload['sources'], EXPECTED_SOURCES), 'attribution_contract')


def canonical_json(value):
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def decompress_distribution(data):
    """Check the required header and exactly one complete gzip member."""
    ck(len(data) >= 18 and data[:10] == bytes.fromhex('1f8b08000000000002ff'), 'gzip_header')
    decoder = zlib.decompressobj(31)
    try:
        plain = decoder.decompress(data)
    except zlib.error as error:
        raise AssertionError(f'gzip_stream: {error}') from error
    ck(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail, 'gzip_stream')
    return plain


def validate_output(a, version):
    ck(set(x.name for x in a.iterdir()) == {'manifest.json', NAME, INTERMEDIATE, EXCEL},
       'distribution_files', str(a))
    data = (a / NAME).read_bytes()
    plain = decompress_distribution(data)
    manifest_bytes = (a / 'manifest.json').read_bytes()
    manifest = load(manifest_bytes)
    payload = load(plain)
    validate_manifest(manifest, data, plain, version)
    ck(plain == canonical_json(payload), 'json_canonical')
    ck(manifest_bytes == canonical_json(manifest), 'manifest_canonical')
    validate_metadata(payload, version)
    rows = payload['rows']
    ck(type(rows) is list and len(rows) > 0, 'row_population')
    seen = set()
    for index, row in enumerate(rows):
        ck(type(row) is dict and list(row) == FIELDS, 'exact_columns', index)
        for field, value in row.items():
            ck((value is None and field not in REQUIRED)
               or (type(value) is (int if field in NUM else str)
                   and (not isinstance(value, str) or bool(value.strip()))), 'field_type', (index, field))
        cid = row['hanrei_id']
        ck(cid is None or re.fullmatch('[1-9][0-9]*',cid), 'hanrei_id_value', index)
        key = (row['ndl_book_url'], row['entry_no'], cid)
        ck(key not in seen, 'public_key_unique', key)
        seen.add(key)
        ck(row['ndl_toc_url'] is not None or row['yuhikaku_toc_url'] is not None, 'source_url_present', key)
        ck((row['ndl_toc_url'] is None) == (row['ndl_toc_raw'] is None), 'NDL raw provenance', key)
        ck(row['ndl_book_url'].startswith('https://ndlsearch.ndl.go.jp/books/'), 'book_url', key)
        ck(row['ndl_toc_url'] is None or row['ndl_toc_url'].startswith('https://ndlsearch.ndl.go.jp/books/'),
           'NDL URL', key)
        ck(row['yuhikaku_toc_url'] is None or row['yuhikaku_toc_url'] ==
           f'https://yuhikaku.com/list/lawlibrary/B{row["issue"]:04}', 'publisher URL', key)
        ck(re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',row['publication_month']), 'publication month', key)
    return payload


def citation_fields(text):
    """Parse compact source coordinates independently, splitting rather than using builder regex."""
    eras = {'明治': 1867, '大正': 1911, '昭和': 1925, '平成': 1988, '令和': 2018}
    matches = [era for era in eras if era in text]
    ck(len(matches) == 1, 'citation era', text)
    era = matches[0]
    prefix, date_text = text.split(era)
    values = date_text.split('・')
    ck(len(values) == 3 and prefix, 'citation syntax', text)
    ck((values[0] == '元' or re.fullmatch('[1-9][0-9]*', values[0]))
       and all(re.fullmatch('[0-9]+', value) for value in values[1:]), 'citation numbers', text)
    year = 1 if values[0] == '元' else int(values[0])
    month, day = map(int, values[1:])
    ck(1 <= month <= 12 and 1 <= day <= 31, 'citation date', text)
    agency_types = ('排除措置命令','課徴金納付命令','審判審決','勧告審決','相談事例','企業結合事例')
    if prefix.startswith('公取委') and prefix[3:] in agency_types:
        return [None,'公取委',era,year,eras[era]+year,month,day,None,prefix[3:]]
    ck(prefix[-1] in '判決審', 'citation kind', text)
    kind = {'判': '判決', '決': '決定', '審': '審判'}[prefix[-1]]
    name = prefix[:-1]
    chamber = {'最一小': '第一小法廷', '最二小': '第二小法廷', '最三小': '第三小法廷', '最大': '大法廷'}.get(name)
    if chamber:
        court = '最高裁'
    elif name in {'大', '大民連', *('大'+n+k for n in '一二三四五' for k in '民刑')}:
        court = '大審院'
    else:
        match = re.fullmatch(r'(.+?)([高地家簡])(?:(.+)支)?', name)
        ck(match is not None, 'citation court', name)
        court = match[1] + match[2] + '裁' + (match[3]+'支部' if match[3] else '')
    return [court, None, era, year, eras[era]+year, month, day, chamber, kind]


def expected_slots(number):
    ck(type(number) is str and bool(number.strip()), 'number type')
    symbols = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'
    end = len(number)
    while end and number[end-1] in symbols:
        end -= 1
    suffix = number[end:]
    if not suffix:
        return [number]
    ck(end > 0 and suffix == symbols[:len(suffix)], 'number suffix')
    return [number[:end]+symbol for symbol in suffix]


def verify_rows(payload, supplement, ndl):
    sheets, raw_parents, raw_articles, edges = ndl
    main = indexed(sheets['判例百選目次リスト'][1:], 'main', 'S')
    references = indexed(sheets['参考_目次・記事一覧'][1:], 'reference', 'G')
    parents = {row[6]: key for key, row in raw_parents.items()}
    books = sheets['参考_書籍・号一覧'][1:]
    entries = supplement['entries']
    rows = payload['rows']
    ck(type(entries) is list and bool(entries), 'supplement population')
    used, article_keys = set(), set()
    row_index = 0
    ndl_count = 0
    for entry in entries:
        ck(type(entry) is dict and set(entry) == {
           'ndl_book_url','ndl_toc_url','entry_no','toc','yuhikaku_toc_url','cases'}, 'supplement entry fields')
        key = (entry['ndl_book_url'], entry['entry_no'])
        ck(key not in article_keys, 'article key unique', key)
        article_keys.add(key)
        parent_key = parents.get(entry['ndl_book_url'])
        ck(parent_key is not None, 'NDL book raw', key)
        parent = raw_parents[parent_key]
        candidates = [b for b in books if parent_key in b.get('I', '').split('; ')]
        ck(len(candidates) == 1, 'NDL book unique', key)
        b = candidates[0]
        base = dict(zip(FIELDS[:5], [b.get('A'),b.get('B'),b.get('C'),b.get('D'),parent[6]]))
        volume = re.search(r'\(通号\s*([0-9]+)\)\s*([0-9]{4})年([0-9]{1,2})月$', parent[2])
        ck(volume is not None and int(volume[1]) == base['issue'] and
           f'{int(volume[2]):04}-{int(volume[3]):02}' == base['publication_month'], 'book raw volume', key)
        url = entry['ndl_toc_url']
        if url is not None:
            article_key = url.rsplit('/',1)[-1]
            ck(entry['toc'] is None and url not in used and (parent_key,article_key) in edges,
               'NDL article parent', key)
            used.add(url)
            ck(article_key in raw_articles and raw_articles[article_key][2]==url, 'NDL article URL', key)
            if url in main:
                for j, field in enumerate(NDL_FIELDS):
                    value = main[url].get(chr(65+j))
                    ck(field not in base or exact_equal(value,base[field]), 'NDL book fields', (key,field))
                    base[field] = value
            else:
                ref = references[url]
                ck(ref.get('F') is None, 'reference no citation', key)
                raw_title = ref['E']
                title, sep, tail = raw_title.rpartition(' (')
                ck(bool(sep) and tail.startswith(base['book_title']+' ; ') and tail.endswith(')'),
                   'reference suffix', key)
                base.update(ndl_toc_raw=raw_title,toc_heading=title.strip(),toc_case_info=None,
                            case_info_parse_status='裁判情報候補なし',ndl_toc_url=url)
                base.update(dict.fromkeys(STRUCTURE))
            ck(base['ndl_toc_raw']==raw_articles[article_key][1], 'NDL raw title', key)
        else:
            toc = entry['toc']
            ck(type(toc) is dict and set(toc)=={'toc_heading'}
               and all(type(v) is str and v.strip() for v in toc.values()), 'supplement TOC', key)
            base.update(toc,ndl_toc_url=None,ndl_toc_raw=None)
        cases = entry['cases']
        ck(type(cases) is list and cases, 'case rows', key)
        slots = expected_slots(entry['entry_no'])
        values_by_slot = collections.defaultdict(list)
        ids = set()
        supplemental = any(case.get('toc_case_info') is not None for case in cases)
        ck(supplemental == (entry['yuhikaku_toc_url'] is not None), 'citation provenance', key)
        for case in cases:
            ck(type(case) is dict and set(case)=={'entry_no','toc_case_info','hanrei_id'}, 'case shape', key)
            number, citation, cid = case['entry_no'],case['toc_case_info'],case['hanrei_id']
            ck(number in slots and (citation is None or (type(citation) is str and citation.strip())),
               'case number and citation', key)
            ck(cid is None or (type(cid) is str and re.fullmatch('[1-9][0-9]*',cid) and cid not in ids),
               'case ID value', key)
            if cid is not None:ids.add(cid)
            values_by_slot[number].append((citation,cid))
            expected = base.copy()
            expected.update(entry_no=number,hanrei_id=cid,yuhikaku_toc_url=entry['yuhikaku_toc_url'])
            if citation is not None:
                parsed = citation_fields(citation)
                expected.update(dict(zip(STRUCTURE,parsed)))
                expected['toc_case_info']=citation
                expected['case_info_parse_status']='裁判所以外の機関' if parsed[1] else '解析成功（警告なし）'
            else:
                ck(url is not None and len(slots)==1 and not supplemental and base['toc_case_info'] is not None and
                   not any(v in base['case_info_parse_status'] for v in ('複数','他の裁判等あり')),
                   'individual citation mandatory', key)
            ck(row_index < len(rows), 'missing output row', key)
            row = rows[row_index]
            ck(set(expected)==set(FIELDS), 'expected field set', key)
            for field in FIELDS:
                ck(exact_equal(row[field],expected[field]), 'row field source match',(row_index,field))
            row_index += 1
            ndl_count += url is not None
        ck(list(values_by_slot)==slots, 'slot coverage', key)
        expected_sequence=[]
        for number in slots:
            values=values_by_slot[number]
            ck(len({c for c,_ in values})==1, 'same-slot citation', key)
            linked=[cid for _,cid in values]
            ck(linked==[None] or (None not in linked and linked==sorted(linked,key=int)), 'same-slot IDs', key)
            expected_sequence += [number]*len(values)
        ck([case['entry_no'] for case in cases]==expected_sequence, 'slot order', key)
    ck(row_index==len(rows), 'complete output population')
    ck(set(main)<=used, 'NDL main coverage')
    ck([r['issue'] for r in rows]==sorted(r['issue'] for r in rows), 'issue order')
    return ndl_count, len(used),len(entries)


def verify_excel(path, payload):
    sheets = read_sheets(path)
    ck(list(sheets) == ['判例百選目次リスト'], 'release workbook sheets')
    headers = [
        '巻号表記（原文・キー）','通号','刊行年月','書籍名','NDL書籍URL','NDL目次（原文）','目次（見出し）',
        '目次（裁判等情報）','掲載番号','裁判所','機関（裁判所以外）','年（和暦1）','年（和暦2）',
        '年（西暦）','月','日','法廷（最高裁）','裁判等種別','裁判等情報の解析結果','NDL目次URL',
        '有斐閣Online目次URL','hanrei_id（裁判所ウェブサイト）',
    ]
    rows=payload['rows']
    equal_rows(sheets['判例百選目次リスト'],[row_dict(headers)]+[row_dict([row[k] for k in FIELDS]) for row in rows],
               'release workbook values')
    checks['release_excel_cells'] += len(headers)*(len(rows)+1)
    workbook=load_workbook(path,data_only=False)
    try:
        sheet=workbook['判例百選目次リスト']
        ck(sheet.freeze_panes=='A2' and len(sheet.tables)==1,'release workbook layout')
        table=sheet.tables['Contents']
        ck(table.ref==f'A1:V{len(rows)+1}' and table.autoFilter is not None
           and table.autoFilter.ref==table.ref,'release workbook filter')
    finally:
        workbook.close()


def verify(root, output):
    checks.clear()
    paths = pins(root)
    supplement = load(paths['supplement'].read_bytes())
    ck(type(supplement) is dict and set(supplement)=={'data_version','entries'}, 'supplement shape')
    version = supplement['data_version']
    ck(type(version) is int and version>0, 'supplement version')
    ndl = verify_ndl(output / INTERMEDIATE, paths['rdf'])
    payload = validate_output(output, version)
    ndl_count, ndl_articles, article_count = verify_rows(payload, supplement, ndl)
    verify_excel(output / EXCEL, payload)
    pins(root)
    report = {'rows':len(payload['rows']), 'ndl':ndl_count,
              'supplement':len(payload['rows'])-ndl_count, 'articles':article_count, 'ndl_articles':ndl_articles,
              'relations':sum(r['hanrei_id'] is not None for r in payload['rows']),
              'unique_ids':len({r['hanrei_id'] for r in payload['rows'] if r['hanrei_id'] is not None}),
              'checks':dict(sorted(checks.items())), 'check_count':sum(checks.values()),
              'result':'GO_GENERATION_ONLY'}
    return report


def workbook_signature(path):
    workbook = load_workbook(path, data_only=False)
    try:
        return [(sheet.title, sheet.sheet_state, sheet.max_row, sheet.max_column,
                 sheet.freeze_panes, sheet.auto_filter.ref,
                 sorted((table.name, table.ref, table.autoFilter.ref if table.autoFilter else None)
                        for table in sheet.tables.values()),
                 tuple(tuple((type(cell.value), cell.value, cell.data_type) for cell in row)
                       for row in sheet.iter_rows())) for sheet in workbook]
    finally:
        workbook.close()


def verify_reproducibility(root, first, second):
    """Compare two independently generated outputs from the same environment."""
    ck(first.resolve() != second.resolve(), 'reproduction_distinct')
    reports = [verify(root, path) for path in (first, second)]
    data = (first / NAME).read_bytes()
    ck(data == gzip.compress(gzip.decompress(data), compresslevel=9, mtime=0)
       and data == (second / NAME).read_bytes(), 'reproduction_gzip')
    ck((first / 'manifest.json').read_bytes() == (second / 'manifest.json').read_bytes(),
       'reproduction_manifest')
    for name in (INTERMEDIATE, EXCEL):
        ck(workbook_signature(first / name) == workbook_signature(second / name),
           'reproduction_workbook', name)
    return {'result': 'GO_REPRODUCIBILITY', 'generation': reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    parser.add_argument('--reproduce-with', type=Path, help='second independent build from the same environment')
    args = parser.parse_args()
    report = (verify_reproducibility(ROOT, args.output, args.reproduce_with)
              if args.reproduce_with is not None else verify(ROOT, args.output))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
