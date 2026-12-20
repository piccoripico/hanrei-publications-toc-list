"""Generate schema v5 distribution files (Excel, gzipped JSON, Manifest) from locked inputs."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile
from urllib.parse import urlsplit
import zipfile
import zlib

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

import build_ndl

SCHEMA_VERSION = 5
CREATOR = 'piccoripico'
LICENSE_INFO = {
    'id': 'CC-BY-4.0',
    'url': 'https://creativecommons.org/licenses/by/4.0/',
    'scope': '本プロジェクトによる加工・補完部分（NDLサーチ由来の書誌・目次データには国立国会図書館の利用条件が適用されます）',
}
SOURCES_INFO = [
    {
        'title': '国立国会図書館サーチ（NDLサーチ）',
        'provider': '国立国会図書館',
        'source_url': 'https://ndlsearch.ndl.go.jp/',
        'terms_url': 'https://www.ndl.go.jp/data/data_service/quickguide',
        'transformations': 'DC-NDL（RDF）バージョン3形式から対象5シリーズの書誌・記事目次を抽出し、巻号・見出し・裁判等情報を整形及び構造化（正式名称統一・暦日検証を含む）',
    },
    {
        'title': '有斐閣Online',
        'provider': '有斐閣',
        'source_url': 'https://yuhikaku.com/',
        'transformations': '判例百選について、NDLサーチに未収録又は一部省略された目次見出し・個別裁判等情報を対象書籍と同版の目次から補完し構造化',
    },
    {
        'title': '裁判例検索',
        'provider': '裁判所',
        'source_url': 'https://www.courts.go.jp/hanrei/search2/index.html',
        'transformations': '各掲載裁判等に対応する裁判例ID（hanrei_id）を照合・確認の上で付与',
    },
]

DIST_SHEET = '判例解説刊行物目次リスト'
DIST_COLUMNS = (
    'series', 'commentary_type', 'volume_issue', 'issue', 'publication_period',
    'publication_title', 'ndl_book_url', 'ndl_toc_raw', 'toc_heading', 'toc_case_info',
    'entry_no', 'court', 'authority', 'era', 'era_year', 'year', 'month', 'day',
    'chamber', 'decision_type', 'case_info_parse_status', 'ndl_toc_url',
    'publisher_toc_url', 'hanrei_id',
)
DIST_HEADERS = (
    'シリーズ名', '解説種別', '巻号表記（原文・キー）', '通号', '刊行時期',
    '掲載誌・書籍名', 'NDL書籍URL', 'NDL目次（原文）', '目次（見出し）', '目次（裁判等情報）',
    '掲載番号', '裁判所', '機関（裁判所以外）', '年（和暦1）', '年（和暦2）',
    '年（西暦）', '月', '日', '法廷（最高裁）', '裁判等種別',
    '裁判等情報の解析結果', 'NDL目次URL', '出版社目次URL', 'hanrei_id（裁判所ウェブサイト）',
)
DIST_WIDTHS = (
    28, 12, 26, 9, 12, 38, 55, 72, 48, 42,
    12, 24, 26, 12, 12, 10, 8, 8, 16, 23,
    30, 55, 44, 18,
)

EXPECTED_LOCK_ROLES = (
    'rdf_hyakusen', 'rdf_watch', 'rdf_remarks', 'rdf_hoso_jiho', 'rdf_jurist', 'supplement',
)
SERIES_ORDER = tuple(spec.series for spec in build_ndl.SERIES_CATALOG)
SERIES_INDEX = {name: idx for idx, name in enumerate(SERIES_ORDER)}
SERIES_COMMENTARY = {spec.series: spec.commentary_type for spec in build_ndl.SERIES_CATALOG}
CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'
HANREI_ID_RE = re.compile(r'^[1-9][0-9]*$')
YUHIKAKU_URL_RE = re.compile(r'^https://yuhikaku\.com/list/lawlibrary/B([0-9]{4})$')
SHORT_DATE_RE = re.compile(r'(明治|大正|昭和|平成|令和)(元|[0-9]+)[・.]([0-9]+)[・.]([0-9]+)$')
SHORT_FTC_RE = re.compile(r'^公取委(排除措置命令|課徴金納付命令|審判審決|勧告審決|相談事例|企業結合事例)$')
SHORT_SUP_RE = re.compile(r'^最(一小|二小|三小|大)(判|決)$')
SHORT_DAISHIN_RE = re.compile(r'^大(?:[一二三四五][民刑]|民連)?(判|決)$')
SHORT_IP_RE = re.compile(r'^知財高(判|決)$')
SHORT_LOWER_RE = re.compile(r'^([^\s]+?)(地|高|家|簡)(?:([^\s]+?)支)?(判|決|審)$')
LEVEL_FULL = {'地': '地方裁判所', '高': '高等裁判所', '家': '家庭裁判所', '簡': '簡易裁判所'}
KIND_SHORT = {'判': '判決', '決': '決定', '審': '審判'}
SUP_BENCH = {'一小': '第一小法廷', '二小': '第二小法廷', '三小': '第三小法廷', '大': '大法廷'}


class GenerationError(ValueError):
    """Generation input, contract or consistency failure."""


def require(condition, message):
    if not condition:
        raise GenerationError(message)


def load_strict_json(raw_bytes, label):
    """Decode UTF-8 (no BOM) JSON strictly, rejecting duplicate keys and non-finite numbers."""
    require(not raw_bytes.startswith(b'\xef\xbb\xbf'), f'UTF-8 BOM禁止: {label}')
    text = raw_bytes.decode('utf-8')

    def no_dup_pairs(pairs):
        obj = {}
        for k, v in pairs:
            require(k not in obj, f'JSON重複キー: {label}/{k}')
            obj[k] = v
        return obj

    def reject_const(val):
        raise GenerationError(f'JSON非有限数禁止: {label}/{val}')

    try:
        return json.loads(text, object_pairs_hook=no_dup_pairs, parse_constant=reject_const)
    except json.JSONDecodeError as exc:
        raise GenerationError(f'JSON構文不正: {label}: {exc}') from exc


def canonical_json_bytes(obj):
    text = json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n'
    return text.encode('utf-8')


def parse_supplement_case_info(text):
    """Parse publisher-supplemented short-form case info per SPEC 4.4, unifying to formal names."""
    require(isinstance(text, str) and bool(text.strip()) and text == text.strip(), f'補完裁判等情報不正: {text!r}')
    m_date = SHORT_DATE_RE.search(text)
    require(m_date is not None, f'補完裁判等情報の日付書式不正: {text!r}')
    prefix = text[:m_date.start()]
    era = m_date[1]
    era_year = 1 if m_date[2] == '元' else int(m_date[2])
    year = build_ndl.ERA_BASE[era] + era_year
    month = int(m_date[3])
    day = int(m_date[4])
    require(1 <= month <= 12 and 1 <= day <= 31, f'補完裁判等情報の月日範囲不正: {text!r}')

    court = authority = chamber = decision_type = None
    flags = []

    m_ftc = SHORT_FTC_RE.fullmatch(prefix)
    m_sup = SHORT_SUP_RE.fullmatch(prefix)
    m_dai = SHORT_DAISHIN_RE.fullmatch(prefix)
    m_ip = SHORT_IP_RE.fullmatch(prefix)
    m_low = SHORT_LOWER_RE.fullmatch(prefix)

    if m_ftc:
        authority = '公正取引委員会'
        decision_type = m_ftc[1]
        flags.append('裁判所以外の機関')
    elif m_sup:
        court = '最高裁判所'
        chamber = SUP_BENCH[m_sup[1]]
        decision_type = KIND_SHORT[m_sup[2]]
    elif m_dai:
        court = '大審院'
        decision_type = KIND_SHORT[m_dai[1]]
    elif m_ip:
        court = '知的財産高等裁判所'
        decision_type = KIND_SHORT[m_ip[1]]
    elif m_low:
        place, lv, branch, kd = m_low.groups()
        court = f'{place}{LEVEL_FULL[lv]}' + (f'{branch}支部' if branch else '')
        decision_type = KIND_SHORT[kd]
    else:
        raise GenerationError(f'補完裁判等情報の未知略記: {text!r}')

    dw = build_ndl.date_warning(year, month, day, era, era_year)
    if dw:
        flags.append(dw)
    status = '；'.join(flags) or '解析成功（警告なし）'
    return [court, authority, era, era_year, year, month, day, chamber, decision_type, status]


def verify_inputs_lock(inputs_dir, lock_path):
    """Verify all 6 input files against inputs.lock.json (size + SHA-256)."""
    require(lock_path.is_file(), f'入力ロックなし: {lock_path}')
    lock = load_strict_json(lock_path.read_bytes(), lock_path.name)
    require(isinstance(lock, dict) and set(lock.keys()) == set(EXPECTED_LOCK_ROLES), 'inputs.lock.jsonのロール構成不正')
    for role in EXPECTED_LOCK_ROLES:
        meta = lock[role]
        require(isinstance(meta, dict) and set(meta.keys()) == {'file', 'bytes', 'sha256'}, f'ロック項目不正: {role}')
        fname, exp_bytes, exp_sha = meta['file'], meta['bytes'], meta['sha256']
        require(isinstance(fname, str) and fname and '/' not in fname and '\\' not in fname, f'ロックファイル名不正: {role}')
        require(type(exp_bytes) is int and exp_bytes > 0, f'ロック容量不正: {role}')
        require(isinstance(exp_sha, str) and re.fullmatch(r'[0-9a-f]{64}', exp_sha) is not None, f'ロックSHA-256不正: {role}')
        p = inputs_dir / fname
        require(p.is_file(), f'入力ファイル欠落: {p}')
        raw = p.read_bytes()
        require(len(raw) == exp_bytes, f'入力ファイル容量不一致: {fname} ({len(raw)} != {exp_bytes})')
        actual_sha = hashlib.sha256(raw).hexdigest()
        require(actual_sha == exp_sha, f'入力ファイルSHA-256不一致: {fname}')
    return lock


def verify_and_read_intermediate(inputs_dir, inter_path):
    """Verify every cell of the intermediate workbook against fresh RDF parsing, then load maps."""
    require(inter_path.is_file(), f'中間Excelなし: {inter_path}')
    sources = build_ndl.read_all_sources(inputs_dir)
    master = build_ndl.build_master(sources)
    tables = build_ndl.workbook_tables(sources, master)
    try:
        build_ndl.verify_cells(inter_path, tables)
    except build_ndl.DataError as exc:
        raise GenerationError(f'中間Excelが原RDF再解析結果と不一致: {exc}') from exc

    # Read actual intermediate Excel (SPEC §5.2: use verified actual workbook values)
    wb = load_workbook(inter_path, read_only=True, data_only=False)
    try:
        main_rows = {}
        ws_main = wb[build_ndl.MAIN_SHEET]
        ws_main.reset_dimensions()
        for idx, row in enumerate(ws_main.iter_rows(values_only=True)):
            if idx == 0:
                continue
            vals = list(row) + [None] * (len(build_ndl.MAIN_HEADER) - len(row))
            main_rows[vals[20]] = vals

        ref_articles = {}
        ws_art = wb['参考_目次・記事一覧']
        ws_art.reset_dimensions()
        for idx, row in enumerate(ws_art.iter_rows(values_only=True)):
            if idx == 0:
                continue
            vals = list(row) + [None] * (8 - len(row))
            ref_articles[vals[7]] = vals

        parent_key_by_url = {}
        ws_par = wb['参考_親書誌一覧']
        ws_par.reset_dimensions()
        for idx, row in enumerate(ws_par.iter_rows(values_only=True)):
            if idx == 0:
                continue
            vals = list(row) + [None] * (9 - len(row))
            parent_key_by_url[(vals[0], vals[7])] = vals[1]

        book_by_parent_key = {}
        ws_bk = wb['参考_書籍・号一覧']
        ws_bk.reset_dimensions()
        for idx, row in enumerate(ws_bk.iter_rows(values_only=True)):
            if idx == 0:
                continue
            vals = list(row) + [None] * (10 - len(row))
            series = vals[0]
            pks = (vals[9] or '').split('; ')
            for pk in pks:
                if pk:
                    book_by_parent_key.setdefault((series, pk), []).append(vals)
    finally:
        wb.close()
    return main_rows, ref_articles, parent_key_by_url, book_by_parent_key


def _validate_url_https(url, label):
    parts = urlsplit(url)
    require(parts.scheme == 'https' and bool(parts.netloc), f'URL不正: {label}={url!r}')


def _validate_slots_and_entry_no(entry_no, cases, ctx):
    """Validate slot entry_no rules, same-slot consistency and hanrei_id constraints per SPEC 2.5 & 3.2."""
    require(isinstance(cases, list) and len(cases) >= 1, f'cases空又は型不正: {ctx}')
    slot_order = []
    slot_cases = defaultdict(list)
    seen_ids = set()

    for c_idx, c in enumerate(cases):
        require(isinstance(c, dict) and set(c.keys()) == {'entry_no', 'toc_case_info', 'hanrei_id'}, f'case項目不正: {ctx}[{c_idx}]')
        c_en = c['entry_no']
        c_tci = c['toc_case_info']
        c_hid = c['hanrei_id']
        require(c_en is None or (isinstance(c_en, str) and bool(c_en.strip())), f'case.entry_no不正: {ctx}[{c_idx}]')
        require(c_tci is None or (isinstance(c_tci, str) and bool(c_tci.strip())), f'case.toc_case_info不正: {ctx}[{c_idx}]')
        if c_hid is not None:
            require(isinstance(c_hid, str) and HANREI_ID_RE.fullmatch(c_hid) is not None, f'hanrei_id不正: {ctx}[{c_idx}]={c_hid!r}')
            require(c_hid not in seen_ids, f'同一記事内hanrei_id重複: {ctx}/{c_hid}')
            seen_ids.add(c_hid)
        if c_en not in slot_cases:
            slot_order.append(c_en)
        slot_cases[c_en].append(c)

    if len(slot_order) == 1:
        require(slot_order[0] == entry_no, f'単一枠のentry_no不一致: {ctx} ({slot_order[0]!r} != {entry_no!r})')
    else:
        require(len(slot_order) <= len(CIRCLED), f'枠数上限超過: {ctx}')
        expected_circles = CIRCLED[:len(slot_order)]
        if entry_no is None:
            expected_slots = list(expected_circles)
        else:
            require(entry_no.endswith(expected_circles), f'複数枠の親entry_no末尾不正: {ctx}/{entry_no!r}')
            base = entry_no[:-len(expected_circles)]
            expected_slots = [base + ch for ch in expected_circles]
        require(slot_order == expected_slots, f'複数枠のentry_no連番不一致: {ctx} ({slot_order!r} != {expected_slots!r})')

    for s_en in slot_order:
        sc = slot_cases[s_en]
        tcis = {c['toc_case_info'] for c in sc}
        require(len(tcis) == 1, f'同一枠内toc_case_info不一致: {ctx}/{s_en}')
        has_id = any(c['hanrei_id'] is not None for c in sc)
        has_null = any(c['hanrei_id'] is None for c in sc)
        require(not (has_id and has_null), f'同一枠内IDあり/null混在: {ctx}/{s_en}')
        if len(sc) > 1:
            require(not has_null, f'同一枠内null重複: {ctx}/{s_en}')
    return slot_order, slot_cases


def _resolve_book_meta(series, book_url, parent_key_by_url, book_by_parent_key):
    pk = parent_key_by_url.get((series, book_url))
    require(pk is not None, f'未知のNDL書籍URL: {series}/{book_url}')
    brows = book_by_parent_key.get((series, pk), [])
    require(len(brows) == 1, f'親書誌に対応する単一書籍メタデータなし: {series}/{book_url}')
    br = brows[0]
    require(bool(br[3]) and bool(br[4]), f'書籍の刊行時期又は書名が未確定: {series}/{book_url}')
    return br[1], br[2], br[3], br[4]


def build_distribution_rows(supp, main_rows, ref_articles, parent_key_by_url, book_by_parent_key):
    """Merge verified intermediate Excel with supplement.json under Option 1 (full listing)."""
    require(isinstance(supp, dict) and set(supp.keys()) == {'data_version', 'entries'}, 'supplement.jsonトップレベル不正')
    data_version = supp['data_version']
    require(type(data_version) is int and data_version >= 1, f'data_version不正: {data_version!r}')
    entries = supp['entries']
    require(isinstance(entries, list) and len(entries) > 0, 'supplement.json entries空')

    seen_toc_urls = set()
    seen_full_keys = set()
    seen_entry_keys = set()
    sortable_rows = []

    for e_idx, entry in enumerate(entries):
        ctx = f'entries[{e_idx}]'
        require(
            isinstance(entry, dict)
            and set(entry.keys()) == {'series', 'ndl_book_url', 'ndl_toc_url', 'entry_no', 'toc', 'publisher_toc_url', 'cases'},
            f'entry項目不正: {ctx}',
        )
        series = entry['series']
        require(series in SERIES_INDEX, f'未知シリーズ: {ctx}/{series!r}')
        ctype = SERIES_COMMENTARY[series]
        book_url = entry['ndl_book_url']
        toc_url = entry['ndl_toc_url']
        entry_no = entry['entry_no']
        toc = entry['toc']
        pub_url = entry['publisher_toc_url']
        cases = entry['cases']

        require(isinstance(book_url, str) and bool(book_url), f'ndl_book_url不正: {ctx}')
        build_ndl.ndl_key(book_url)
        require(entry_no is None or (isinstance(entry_no, str) and bool(entry_no.strip())), f'entry_no不正: {ctx}')
        require(toc_url is not None or pub_url is not None, f'ndl_toc_urlとpublisher_toc_urlの両方がnull: {ctx}')
        if pub_url is not None:
            require(isinstance(pub_url, str) and bool(pub_url), f'publisher_toc_url不正: {ctx}')
            _validate_url_https(pub_url, f'{ctx}.publisher_toc_url')

        slot_order, slot_cases = _validate_slots_and_entry_no(entry_no, cases, ctx)
        all_tci_present = all(c['toc_case_info'] is not None for c in cases)
        all_tci_none = all(c['toc_case_info'] is None for c in cases)
        require(all_tci_present or all_tci_none, f'同一記事内toc_case_info有無混在: {ctx}')

        if toc_url is None:
            # Category 1: Publisher-added article
            require(isinstance(toc, dict) and set(toc.keys()) == {'toc_heading'}, f'補完toc不正: {ctx}')
            heading = toc['toc_heading']
            require(isinstance(heading, str) and bool(heading.strip()), f'補完toc_heading空: {ctx}')
            require(entry_no is not None, f'出版社追加記事にentry_no必須: {ctx}')
            require(all_tci_present, f'出版社追加記事にtoc_case_info必須: {ctx}')
            vol_issue, issue, pub_period, pub_title = _resolve_book_meta(series, book_url, parent_key_by_url, book_by_parent_key)
            ndl_raw = None
            ndl_case_info = None
            ndl_parsed = None
        else:
            # Category 2 or 3: NDL-backed article
            require(isinstance(toc_url, str) and bool(toc_url), f'ndl_toc_url不正: {ctx}')
            build_ndl.ndl_key(toc_url)
            require(toc_url not in seen_toc_urls, f'ndl_toc_url重複: {toc_url}')
            seen_toc_urls.add(toc_url)
            require(toc is None, f'NDL記事にtoc不可: {ctx}')
            if pub_url is not None:
                require(all_tci_present, f'出版社補完ありのNDL記事にtoc_case_info必須: {ctx}')

            if toc_url in main_rows:
                m = main_rows[toc_url]
                require(m[0] == series and m[6] == book_url, f'中間Excelとseries/ndl_book_url不一致: {ctx}/{toc_url}')
                vol_issue, issue, pub_period, pub_title = m[2], m[3], m[4], m[5]
                ndl_raw, heading, ndl_case_info = m[7], m[8], m[9]
                ndl_parsed = m[10:20]
            elif toc_url in ref_articles:
                require(all_tci_present, f'参考記事の採用にはtoc_case_info必須: {ctx}/{toc_url}')
                ar = ref_articles[toc_url]
                require(ar[0] == series, f'参考記事とseries不一致: {ctx}/{toc_url}')
                vol_issue, issue, pub_period, pub_title = _resolve_book_meta(series, book_url, parent_key_by_url, book_by_parent_key)
                require(ar[1] == vol_issue, f'参考記事と書籍巻号不一致: {ctx}/{toc_url}')
                ndl_raw = ar[5]
                _, heading = build_ndl.extract_citation_and_heading(series, ndl_raw, pub_title if series == '判例百選' else '')
                require(bool(heading), f'参考記事の見出し抽出空: {ctx}/{toc_url}')
                ndl_case_info = None
                ndl_parsed = None
            else:
                raise GenerationError(f'中間Excelに存在しないndl_toc_url（孤立参照）: {ctx}/{toc_url}')

        if series == '判例百選' and pub_url is not None:
            m_yu = YUHIKAKU_URL_RE.fullmatch(pub_url)
            require(m_yu is not None and issue is not None and int(m_yu[1]) == issue, f'有斐閣URLと通号不一致: {ctx}/{pub_url}/{issue}')

        issue_sort_key = (
            SERIES_INDEX[series],
            build_ndl.period_sort_key(pub_period),
            (0, issue, '') if issue is not None else (1, 0, vol_issue),
        )
        for slot_idx, s_en in enumerate(slot_order):
            ordered_slot = sorted(
                slot_cases[s_en],
                key=lambda c: (1, 0) if c['hanrei_id'] is None else (0, int(c['hanrei_id'])),
            )
            for c in ordered_slot:
                c_tci = c['toc_case_info']
                c_hid = c['hanrei_id']
                if c_tci is None:
                    tci_out = ndl_case_info
                    parsed_out = ndl_parsed
                else:
                    tci_out = c_tci
                    parsed_out = parse_supplement_case_info(c_tci)

                full_key = (series, book_url, toc_url, s_en, c_hid)
                require(full_key not in seen_full_keys, f'行キー重複: {full_key}')
                seen_full_keys.add(full_key)
                if s_en is not None:
                    en_key = (series, book_url, s_en, c_hid)
                    require(en_key not in seen_entry_keys, f'掲載番号キー重複: {en_key}')
                    seen_entry_keys.add(en_key)

                row_values = [
                    series, ctype, vol_issue, issue, pub_period, pub_title, book_url,
                    ndl_raw, heading, tci_out, s_en,
                    *parsed_out,
                    toc_url, pub_url, c_hid,
                ]
                row_dict = dict(zip(DIST_COLUMNS, row_values))
                id_sort = (1, 0) if c_hid is None else (0, int(c_hid))
                sortable_rows.append((issue_sort_key, e_idx, slot_idx, id_sort, row_dict))

    # Option 1 completeness: every primary-sheet article MUST be recorded
    missing_primary = set(main_rows.keys()) - seen_toc_urls
    require(
        not missing_primary,
        f'中間Excel主シートに未収録の記事あり ({len(missing_primary)}件): {sorted(missing_primary)[:3]}',
    )

    sortable_rows.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    return data_version, [item[4] for item in sortable_rows]


def build_json_payload(data_version, rows):
    catalog = [
        {
            'series': spec.series,
            'commentary_type': spec.commentary_type,
            'publisher': spec.publisher,
            'source_publication': spec.source_publication,
            'ndl_bib_id': spec.ndl_bib_id,
            'ndl_identifier': spec.ndl_identifier,
        }
        for spec in build_ndl.SERIES_CATALOG
    ]
    return {
        'schema_version': SCHEMA_VERSION,
        'data_version': data_version,
        'creator': CREATOR,
        'license': LICENSE_INFO,
        'series_catalog': catalog,
        'sources': SOURCES_INFO,
        'rows': rows,
    }


def write_distribution_excel(path, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = DIST_SHEET
    sheet.sheet_view.showGridLines = False

    header_fill = PatternFill('solid', fgColor='21465A')
    header_font = Font(bold=True, color='FFFFFF')
    header_align = Alignment(vertical='center', wrap_text=True)

    for col_idx, label in enumerate(DIST_HEADERS, 1):
        cell = sheet.cell(1, col_idx, label)
        cell.data_type = 's'
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align
    sheet.row_dimensions[1].height = 30

    for row_idx, row in enumerate(rows, 2):
        for col_idx, key in enumerate(DIST_COLUMNS, 1):
            value = row[key]
            require(value != '', f'空文字列禁止: row={row_idx} col={key}')
            cell = sheet.cell(row_idx, col_idx, value)
            if isinstance(value, str):
                cell.data_type = 's'
                require(cell.value == value, f'Excel文字列不一致: row={row_idx} col={key}')
        sheet.row_dimensions[row_idx].height = 20

    for col_idx, width in enumerate(DIST_WIDTHS, 1):
        sheet.column_dimensions[get_column_letter(col_idx)].width = width
    sheet.freeze_panes = 'A2'
    if rows:
        table = Table(displayName='HanreiPublicationsToc', ref=sheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
        sheet.add_table(table)

    workbook.save(path)
    workbook.close()

    with zipfile.ZipFile(path) as archive:
        require(archive.testzip() is None, '配布Excel ZIP破損')


def check_strict_gzip_bytes(gz_bytes, expected_raw):
    require(len(gz_bytes) >= 18 and gz_bytes[:10] == build_ndl.GZIP_HEADER, '生成gzipヘッダー不正')
    dec = zlib.decompressobj(-zlib.MAX_WBITS)
    unpacked = dec.decompress(gz_bytes[10:]) + dec.flush()
    require(dec.eof and len(dec.unused_data) == 8, '生成gzip終端不正')
    crc_v, sz_v = struct.unpack('<II', dec.unused_data)
    require((zlib.crc32(unpacked) & 0xFFFFFFFF) == crc_v and (len(unpacked) & 0xFFFFFFFF) == sz_v, '生成gzip CRC/ISIZE不正')
    require(unpacked == expected_raw, '生成gzip展開結果不一致')


def generate(inputs_dir=Path('inputs'), lock_path=Path('inputs.lock.json'), output_dir=Path('dist')):
    require(output_dir.is_dir(), f'出力ディレクトリなし: {output_dir}')
    existing = sorted(p.name for p in output_dir.iterdir())
    require(
        existing == ['ndl-toc-list-intermediate.xlsx'],
        f'出力ディレクトリは中間Excelのみを含む必要がある: {existing}',
    )

    lock = verify_inputs_lock(inputs_dir, lock_path)
    inter_path = output_dir / 'ndl-toc-list-intermediate.xlsx'
    main_rows, ref_articles, parent_key_by_url, book_by_parent_key = verify_and_read_intermediate(inputs_dir, inter_path)

    supp_path = inputs_dir / lock['supplement']['file']
    supp = load_strict_json(supp_path.read_bytes(), supp_path.name)
    data_version, rows = build_distribution_rows(supp, main_rows, ref_articles, parent_key_by_url, book_by_parent_key)

    payload = build_json_payload(data_version, rows)
    json_bytes = canonical_json_bytes(payload)
    gz_bytes = gzip.compress(json_bytes, compresslevel=9, mtime=0)
    check_strict_gzip_bytes(gz_bytes, json_bytes)

    manifest = {
        'schema_version': SCHEMA_VERSION,
        'data_version': data_version,
        'payload': {
            'file': 'hanrei-publications-toc-list.json.gz',
            'gzip_bytes': len(gz_bytes),
            'json_bytes': len(json_bytes),
            'sha256': hashlib.sha256(gz_bytes).hexdigest(),
        },
    }
    manifest_bytes = canonical_json_bytes(manifest)

    # Atomic hard-link placement per SPEC §5.2
    with tempfile.TemporaryDirectory(dir=output_dir) as tmp:
        tmp_dir = Path(tmp)
        tmp_gz = tmp_dir / 'hanrei-publications-toc-list.json.gz'
        tmp_manifest = tmp_dir / 'manifest.json'
        tmp_xlsx = tmp_dir / 'hanrei-publications-toc-list.xlsx'

        tmp_gz.write_bytes(gz_bytes)
        tmp_manifest.write_bytes(manifest_bytes)
        write_distribution_excel(tmp_xlsx, rows)

        os.link(tmp_gz, output_dir / 'hanrei-publications-toc-list.json.gz')
        os.link(tmp_manifest, output_dir / 'manifest.json')
        os.link(tmp_xlsx, output_dir / 'hanrei-publications-toc-list.xlsx')

    print(
        f'schema={SCHEMA_VERSION} data_version={data_version} rows={len(rows)} '
        f'json_bytes={len(json_bytes)} gzip_bytes={len(gz_bytes)}'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, default=Path('inputs'))
    parser.add_argument('--lock', type=Path, default=Path('inputs.lock.json'))
    parser.add_argument('--output', type=Path, default=Path('dist'))
    args = parser.parse_args()
    generate(inputs_dir=args.inputs, lock_path=args.lock, output_dir=args.output)
