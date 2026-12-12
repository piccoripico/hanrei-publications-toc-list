"""Generate the approved flat TOC list from fixed source inputs."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import os
import tempfile
import build_ndl
from openpyxl import load_workbook

COLUMNS = (
    'volume_issue', 'issue', 'publication_month', 'book_title', 'ndl_book_url',
    'ndl_toc_raw', 'toc_heading', 'toc_case_info', 'entry_no', 'court', 'authority',
    'era', 'era_year', 'year', 'month', 'day', 'chamber', 'decision_type',
    'case_info_parse_status', 'ndl_toc_url', 'yuhikaku_toc_url', 'hanrei_id',
)
HEADERS = (
    '巻号表記（原文・キー）', '通号', '刊行年月', '書籍名', 'NDL書籍URL',
    'NDL目次（原文）', '目次（見出し）', '目次（裁判等情報）', '掲載番号', '裁判所',
    '機関（裁判所以外）', '年（和暦1）', '年（和暦2）', '年（西暦）', '月', '日',
    '法廷（最高裁）', '裁判等種別', '裁判等情報の解析結果', 'NDL目次URL', '有斐閣Online目次URL',
    'hanrei_id（裁判所ウェブサイト）',
)
NDL_FIELDS = COLUMNS[:8] + COLUMNS[9:20]
NDL_HEADERS = HEADERS[:8] + HEADERS[9:20]
BOOK_FIELDS = COLUMNS[:5]
NUMBER_FIELDS = {'issue', 'era_year', 'year', 'month', 'day'}
REQUIRED = set(BOOK_FIELDS) | {'toc_heading', 'entry_no', 'case_info_parse_status'}
CASE_FIELDS = COLUMNS[9:18]
FILE = 'hyakusen-toc-list.json.gz'
ROOT = Path(__file__).resolve().parent
INPUT_ROLES = {'rdf': 'ndl.rdf', 'supplement': 'supplement.json'}
INTERMEDIATE = 'ndl-toc-list-intermediate.xlsx'
EXCEL = 'hyakusen-toc-list.xlsx'
DISTRIBUTION = {FILE, EXCEL, 'manifest.json'}
ENTRY_FIELDS = {'ndl_book_url', 'ndl_toc_url', 'entry_no', 'toc', 'yuhikaku_toc_url', 'cases'}
TOC_FIELDS = {'toc_heading'}
ROW_FIELDS = {'entry_no', 'toc_case_info', 'hanrei_id'}
NDL_PREFIX = 'https://ndlsearch.ndl.go.jp/books/'
ORDINALS = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'
AGENCY_KINDS = {'排除措置命令', '課徴金納付命令', '審判審決', '勧告審決', '相談事例', '企業結合事例'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'duplicate JSON key: {key}')
        result[key] = value
    return result


def verify_inputs(root):
    """Verify the approved input set before any generation."""
    pins = load_json(root / 'inputs.lock.json')
    require(type(pins) is dict and set(pins) == set(INPUT_ROLES), 'input lock roles')
    paths = {}
    names = set()
    for role in INPUT_ROLES:
        pin = pins[role]
        require(type(pin) is dict and set(pin) == {'file', 'bytes', 'sha256'}, f'input lock fields: {role}')
        name = pin['file']
        require(name == INPUT_ROLES[role], f'input lock name: {role}')
        require(
            type(name) is str and bool(name) and name not in {'.', '..'}
            and not any(char in name for char in '/\\:') and name not in names,
            f'input lock filename: {role}',
        )
        require(type(pin['bytes']) is int and pin['bytes'] > 0, f'input lock size: {role}')
        require(type(pin['sha256']) is str and re.fullmatch('[0-9a-f]{64}', pin['sha256']),
                f'input lock hash: {role}')
        path = root / 'inputs' / name
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        require(path.stat().st_size == pin['bytes'] and digest == pin['sha256'], f'input hash: {role}')
        names.add(name)
        paths[role] = path
    return paths


def load_json(path):
    def reject_constant(value):
        raise ValueError(f'non-finite JSON number: {value}')
    return json.loads(path.read_bytes(), object_pairs_hook=strict_pairs, parse_constant=reject_constant)


def unique_map(rows, key):
    result = {}
    for row in rows:
        value = row[key]
        require(value not in result, f'duplicate source key: {value}')
        result[value] = row
    return result


def table(workbook, name):
    sheet = workbook[name]
    sheet.reset_dimensions()
    rows = iter(sheet.values)
    header = next(rows)
    require(len(header) == len(set(header)), f'duplicate column: {name}')
    return header, [dict(zip(header, tuple(row) + (None,) * (len(header)-len(row)), strict=True))
                    for row in rows]


def read_workbook(path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        header, main = table(workbook, '判例百選目次リスト')
        require(header == NDL_HEADERS, 'main worksheet headers')
        _, references = table(workbook, '参考_目次・記事一覧')
        _, books = table(workbook, '参考_書籍・号一覧')
        _, parents = table(workbook, '参考_親書誌一覧')
        _, edges = table(workbook, '参考_親書誌と記事の対応')
        return (unique_map(main, 'NDL目次URL'), unique_map(references, 'NDL目次URL'), books,
                unique_map(parents, 'NDL親書誌キー'),
                {(edge['NDL親書誌キー'], edge['NDL目次URL']) for edge in edges})
    finally:
        workbook.close()


def book_fields(books, parents, urls):
    result = {}
    for book in books:
        for parent_key in book['親書誌キー'].split('; '):
            parent = parents[parent_key]
            url = parent['NDL親書誌URL']
            if url not in urls:
                continue
            require(url not in result, f'duplicate NDL book: {url}')
            issue = book['通号']
            # The requested parent must actually be a single issue, not a bound volume.
            match = build_ndl.SINGLE_ISSUE.fullmatch(parent['巻号（原文）'] or '')
            require(match and int(match[1]) == issue and
                    f'{int(match[2]):04}-{int(match[3]):02}' == book['刊行年月'],
                    f'NDL book volume mismatch: {url}')
            values = (book['巻号表記（原文・キー）'], issue, book['刊行年月'], book['書籍名'], url)
            result[url] = dict(zip(BOOK_FIELDS, values, strict=True))
    require(set(result) == urls, 'missing NDL book')
    return result


def court_fields(value):
    chambers = {'最一小': '第一小法廷', '最二小': '第二小法廷', '最三小': '第三小法廷', '最大': '大法廷'}
    if value in chambers:
        return '最高裁', chambers[value]
    if re.fullmatch('大(?:[一二三四五][民刑]|民連)?', value):
        return '大審院', None
    match = re.fullmatch(r'(.+?)(高|地|家|簡)(?:(.+)支)?', value)
    require(match is not None, f'unknown court abbreviation: {value}')
    return match[1]+match[2]+'裁'+(match[3]+'支部' if match[3] else ''), None


def short_citation(text):
    match = re.fullmatch(r'(.+?)(明治|大正|昭和|平成|令和)(元|[1-9][0-9]*)・([0-9]+)・([0-9]+)', text)
    require(match is not None, f'unknown citation: {text}')
    prefix, era, number, month, day = match.groups()
    authority = None
    if prefix.startswith('公取委') and prefix[3:] in AGENCY_KINDS:
        court, authority, chamber, kind = None, '公取委', None, prefix[3:]
    else:
        require(prefix[-1] in '判決審', f'unknown citation kind: {text}')
        court, chamber = court_fields(prefix[:-1])
        kind = {'判':'判決','決':'決定','審':'審判'}[prefix[-1]]
    era_year = 1 if number == '元' else int(number)
    month, day = int(month), int(day)
    year = build_ndl.ERA_BASE[era] + era_year
    require(1 <= month <= 12 and 1 <= day <= 31, f'citation date: {text}')
    return dict(zip(CASE_FIELDS, (court, authority, era, era_year, year,
                                 month, day, chamber, kind), strict=True))


def slot_numbers(number):
    require(type(number) is str and number.strip(), 'entry number')
    match = re.fullmatch(r'(.+?)([' + ORDINALS + r']+)', number)
    if match is None:
        return [number]
    base, suffix = match.groups()
    require(suffix == ORDINALS[:len(suffix)], f'entry number sequence: {number}')
    return [base+symbol for symbol in suffix]


def case_rows(entry, row):
    cases = entry['cases']
    require(type(cases) is list and cases, 'case rows')
    slots = slot_numbers(entry['entry_no'])
    seen = set()
    groups = {}
    for case in cases:
        require(type(case) is dict and set(case) == ROW_FIELDS, 'case row fields')
        number, citation, cid = (case[k] for k in ('entry_no', 'toc_case_info', 'hanrei_id'))
        require(number in slots, f'unknown slot: {number}')
        require(cid is None or (type(cid) is str and re.fullmatch('[1-9][0-9]*', cid)), 'hanrei_id type')
        require(cid is None or cid not in seen, 'duplicate hanrei_id within article')
        if cid is not None:
            seen.add(cid)
        require(citation is None or (type(citation) is str and citation.strip()), 'citation type')
        require(citation is not None or (row['ndl_toc_url'] and len(slots)==1), 'missing individual citation')
        groups.setdefault(number, []).append((citation, cid))
    require(list(groups) == slots and [case['entry_no'] for case in cases] ==
            [number for number in slots for _ in groups[number]], 'missing or unordered slots')
    for values in groups.values():
        require(len({c for c,_ in values}) == 1, 'conflicting same-slot citation')
        ids = [cid for _,cid in values]
        require(ids == [None] or (None not in ids and ids == sorted(ids,key=int)), 'same-slot ID order or null')
    supplemental = any(case['toc_case_info'] is not None for case in cases)
    require(supplemental == (entry['yuhikaku_toc_url'] is not None), 'citation provenance')
    if supplemental:
        require(all(case['toc_case_info'] is not None for case in cases), 'mixed individual citation source')
        require(entry['yuhikaku_toc_url'] == f'https://yuhikaku.com/list/lawlibrary/B{row["issue"]:04}',
                'supplement URL')
    for case in cases:
        result = row.copy()
        result.update(entry_no=case['entry_no'], hanrei_id=case['hanrei_id'],
                      yuhikaku_toc_url=entry['yuhikaku_toc_url'])
        citation = case['toc_case_info']
        if citation is not None:
            result['toc_case_info'] = citation
            result.update(short_citation(citation))
            result['case_info_parse_status'] = '裁判所以外の機関' if result['authority'] else '解析成功（警告なし）'
        else:
            require(result['toc_case_info'] is not None and
                    not any(word in result['case_info_parse_status'] for word in ('複数','他の裁判等あり')),
                    'missing individual citation')
        yield result


def build_rows(workbook, supplement):
    require(type(supplement) is dict and set(supplement) == {'data_version', 'entries'}, 'supplement fields')
    require(type(supplement['data_version']) is int and supplement['data_version'] > 0, 'data_version type')
    entries = supplement['entries']
    require(type(entries) is list and entries, 'supplement entries')
    for entry in entries:
        require(type(entry) is dict and set(entry) == ENTRY_FIELDS, 'supplement entry fields')
        require(type(entry['ndl_book_url']) is str and type(entry['entry_no']) is str, 'supplement key types')
        require(entry['ndl_toc_url'] is None or type(entry['ndl_toc_url']) is str, 'NDL URL type')
    main, references, books, parents, edges = read_workbook(workbook)
    bookmap = book_fields(books, parents, {entry['ndl_book_url'] for entry in entries})
    used = set()
    articles = set()
    rows = []
    for entry in entries:
        url, book_url = entry['ndl_toc_url'], entry['ndl_book_url']
        article = (book_url,entry['entry_no'])
        require(article not in articles, 'duplicate article')
        articles.add(article)
        row = dict.fromkeys(COLUMNS)
        row.update(bookmap[book_url])
        if url is not None:
            require(url not in used, f'duplicate NDL URL: {url}')
            require(entry['toc'] is None and url in references, f'unknown NDL article: {url}')
            require((book_url.rsplit('/',1)[-1], url) in edges, f'NDL parent mismatch: {url}')
            if url in main:
                raw = main[url]
                fields = dict(zip(NDL_FIELDS, (raw[h] for h in NDL_HEADERS), strict=True))
                require(all(fields[k] == row[k] for k in BOOK_FIELDS), f'NDL book mismatch: {url}')
                row.update(fields)
            else:
                raw = references[url]
                require(not raw['目次（裁判等情報）'], f'reference has citation: {url}')
                for dst, src in zip(NDL_FIELDS, NDL_HEADERS, strict=True):
                    if src in raw:
                        require(dst not in BOOK_FIELDS or row[dst] == raw[src], f'reference book mismatch: {url}')
                        row[dst] = raw[src]
                suffix = re.search(r' \('+re.escape(raw['書籍名'])+r' ; [^()]+\)$', row['ndl_toc_raw'])
                require(suffix is not None, f'reference title suffix: {url}')
                row['toc_heading'] = row['ndl_toc_raw'][:suffix.start()].strip()
                row['case_info_parse_status'] = '裁判情報候補なし'
            used.add(url)
        else:
            toc = entry['toc']
            require(type(toc) is dict and set(toc) == TOC_FIELDS, 'supplement TOC fields')
            require(all(type(v) is str and v.strip() for v in toc.values()), 'supplement TOC types')
            row.update(toc)
        rows.extend(case_rows(entry, row))
    require(set(main) <= used, 'NDL main coverage')
    require([r['issue'] for r in rows] == sorted(r['issue'] for r in rows), 'issue order')
    validate_rows(rows)
    return rows


def validate_rows(rows):
    require(bool(rows), 'empty TOC')
    seen = set()
    for row in rows:
        require(tuple(row) == COLUMNS, 'column contract')
        for name, value in row.items():
            if value is None:
                require(name not in REQUIRED, f'missing required: {name}')
            else:
                require(type(value) is (int if name in NUMBER_FIELDS else str), f'invalid type: {name}')
                require(not isinstance(value, str) or bool(value.strip()), f'empty string: {name}')
        key = (row['ndl_book_url'], row['entry_no'], row['hanrei_id'])
        require(key not in seen, f'duplicate article/ID: {key}')
        seen.add(key)
        require(row['ndl_book_url'].startswith(NDL_PREFIX), 'invalid book URL')
        require(re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', row['publication_month']), 'invalid publication month')
        ndl, toc = row['ndl_toc_url'], row['yuhikaku_toc_url']
        require(ndl or toc, 'missing article URL')
        require((ndl is None) == (row['ndl_toc_raw'] is None), 'NDL raw provenance')
        require(ndl is None or ndl.startswith(NDL_PREFIX), 'invalid NDL URL')
        require(toc is None or toc == f'https://yuhikaku.com/list/lawlibrary/B{row["issue"]:04}', 'supplement URL')
        cid = row['hanrei_id']
        require(cid is None or re.fullmatch('[1-9][0-9]*', cid), 'hanrei_id value')


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def write_payload(rows, data_version, output):
    validate_rows(rows)
    output.mkdir(parents=True, exist_ok=True)
    require(not any(output.iterdir()), 'output directory must be empty')
    payload = {
        'schema_version': 4,
        'data_version': data_version,
        'creator': 'piccoripico',
        'license': {
            'id': 'CC-BY-4.0',
            'url': 'https://creativecommons.org/licenses/by/4.0/',
            'scope': '本プロジェクトによる加工・補完部分。NDLサーチから取得したデータには国立国会図書館の利用条件が適用される。',
        },
        'sources': [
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
        ],
        'rows': rows,
    }
    raw = json_bytes(payload)
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    manifest = {
        'schema_version': 4, 'data_version': data_version,
        'payload': {'file': FILE, 'gzip_bytes': len(compressed), 'json_bytes': len(raw), 'sha256': sha(compressed)},
    }
    (output / FILE).write_bytes(compressed)
    (output / 'manifest.json').write_bytes(json_bytes(manifest))
    write_excel(payload, output / EXCEL)


def write_excel(payload, path):
    data = [tuple(row[k] for k in COLUMNS) for row in payload['rows']]
    widths = [29,9,12,43,55,72,48,42,16,21,25,15,15,13,8,8,18,23,32,55,52,24]
    build_ndl.write_tables(path, [('判例百選目次リスト', HEADERS, data, widths, 'Contents')])


def build(root, output):
    paths = verify_inputs(root)
    require(output.is_dir() and {p.name for p in output.iterdir()} == {INTERMEDIATE},
            'output must contain only the NDL intermediate workbook')
    intermediate = output / INTERMEDIATE
    source = build_ndl.read_rdf(paths['rdf'])
    master = build_ndl.build_master(source)
    build_ndl.verify_cells(intermediate, build_ndl.workbook_tables(source, master))
    supplement = load_json(paths['supplement'])
    rows = build_rows(intermediate, supplement)
    verify_inputs(root)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        staged = Path(temp)
        write_payload(rows, supplement['data_version'], staged)
        verify_inputs(root)
        for name in sorted(DISTRIBUTION):
            os.link(staged / name, output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist', help='directory containing only the NDL intermediate workbook')
    args = parser.parse_args()
    build(ROOT, args.output)


if __name__ == '__main__':
    main()
