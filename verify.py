"""Independent end-to-end verification for schema v6 distribution outputs (zero builder imports)."""
import argparse
from collections import defaultdict
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import struct
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zipfile
import zlib

import verify_ndl

SCHEMA_VERSION = 6
CREATOR = 'piccoripico'
EXPECTED_LICENSE = {
    'id': 'CC-BY-4.0',
    'url': 'https://creativecommons.org/licenses/by/4.0/',
    'scope': '本プロジェクトによる加工・補完部分（NDLサーチ及び公正取引委員会審決等データベース由来のデータには各提供元の利用条件が適用されます）',
}
EXPECTED_SERIES_CATALOG = [
    {
        'series': '判例百選', 'commentary_type': '判例評釈', 'publisher': '有斐閣',
        'source_publication': '別冊ジュリスト', 'ndl_bib_id': '000000021418', 'ndl_identifier': 'ISSN 1342-5048',
    },
    {
        'series': '新・判例解説Watch', 'commentary_type': '判例評釈', 'publisher': '日本評論社',
        'source_publication': '新・判例解説Watch（法学セミナー増刊）', 'ndl_bib_id': '025298002', 'ndl_identifier': '請求記号 Z71-V916',
    },
    {
        'series': '私法判例リマークス', 'commentary_type': '判例評釈', 'publisher': '日本評論社',
        'source_publication': '私法判例リマークス（法律時報別冊）', 'ndl_bib_id': '000000074346', 'ndl_identifier': '請求記号 Z2-1852',
    },
    {
        'series': '最高裁判所判例解説（法曹時報）', 'commentary_type': '調査官解説', 'publisher': '法曹会',
        'source_publication': '法曹時報', 'ndl_bib_id': '000000021780', 'ndl_identifier': 'ISSN 0023-9453',
    },
    {
        'series': '最高裁時の判例（ジュリスト）', 'commentary_type': '調査官解説', 'publisher': '有斐閣',
        'source_publication': 'ジュリスト', 'ndl_bib_id': '000000011053', 'ndl_identifier': 'ISSN 0448-0791',
    },
]
EXPECTED_SOURCE_HEADERS = (
    ('国立国会図書館サーチ（NDLサーチ）', '国立国会図書館', 'https://ndlsearch.ndl.go.jp/', 'https://www.ndl.go.jp/sitepolicy/terms'),
    ('有斐閣Online', '有斐閣', 'https://yuhikaku.com/', None),
    ('裁判例検索', '裁判所', 'https://www.courts.go.jp/hanrei/search2/index.html', None),
    ('公正取引委員会審決等データベース', '公正取引委員会', 'https://snk.jftc.go.jp/', 'https://www.jftc.go.jp/kiyaku/'),
)

DIST_SHEET = '判例解説刊行物目次リスト'
DIST_COLUMNS = (
    'series', 'commentary_type', 'volume_issue', 'issue', 'publication_period',
    'publication_title', 'ndl_toc_raw', 'toc_heading', 'toc_case_info',
    'entry_no', 'court', 'authority', 'era', 'era_year', 'year', 'month', 'day',
    'chamber', 'decision_type', 'case_info_parse_status', 'case_info_source',
    'ndl_search_bib_url', 'ndl_search_article_url', 'publisher_toc_url',
    'hanrei_id', 'court_detail_url', 'court_full_text_pdf_url',
    'jftc_document_key', 'jftc_detail_url', 'jftc_pdf_url',
)
DIST_HEADERS = (
    'シリーズ名', '解説種別', '巻号表記（原文・キー）', '通号', '刊行時期',
    '掲載誌・書籍名', 'NDL目次（原文）', '目次（見出し）', '目次（裁判等情報）',
    '掲載番号', '裁判所', '機関（裁判所以外）', '年（和暦1）', '年（和暦2）',
    '年（西暦）', '月', '日', '法廷（最高裁）', '裁判等種別',
    '裁判等情報の解析結果', '裁判等情報の由来区分',
    'NDLサーチ書誌リンク', 'NDLサーチ雑誌記事索引リンク', '出版社目次リンク',
    'hanrei_id（裁判所ウェブサイト）', '裁判所ウェブサイト詳細リンク', '裁判所ウェブサイト全文PDFリンク',
    'jftc_document_key（審決等データベース）', '審決等データベース詳細リンク', '審決等データベースPDFリンク',
)
HYPERLINK_COLUMNS = {
    'ndl_search_bib_url': 'NDLサーチ書誌リンク',
    'ndl_search_article_url': 'NDLサーチ雑誌記事索引リンク',
    'publisher_toc_url': '出版社目次リンク',
    'court_detail_url': '裁判所ウェブサイト詳細リンク',
    'court_full_text_pdf_url': '裁判所ウェブサイト全文PDFリンク',
    'jftc_detail_url': '審決等データベース詳細リンク',
    'jftc_pdf_url': '審決等データベースPDFリンク',
}
MAX_EXCEL_HYPERLINKS = 65530
LOCK_ROLES = (
    'rdf_hyakusen', 'rdf_watch', 'rdf_remarks', 'rdf_hoso_jiho', 'rdf_jurist', 'supplement',
)
SERIES_ORDER = tuple(item['series'] for item in EXPECTED_SERIES_CATALOG)
SERIES_POS = {name: i for i, name in enumerate(SERIES_ORDER)}
SERIES_TYPE = {item['series']: item['commentary_type'] for item in EXPECTED_SERIES_CATALOG}
CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'
VALID_SECTIONS = frozenset((2, 3, 4, 5, 6, 7, 8))
HANREI_ID_RE = re.compile(r'^[1-9][0-9]*$')
JFTC_DOCUMENT_KEY_RE = re.compile(r'^(?:[A-Za-z0-9_]|%[0-9A-F]{2})+$')
YUHIKAKU_RE = re.compile(r'^https://yuhikaku\.com/list/lawlibrary/B([0-9]{4})$')
JFTC_PDF_RE = re.compile(r'^https://snk\.jftc\.go\.jp/pdf/[^\s]+\.pdf$')
SHORT_DATE_RE = re.compile(r'(明治|大正|昭和|平成|令和)(元|[0-9]+)[・.]([0-9]+)[・.]([0-9]+)$')
ERA_BASE = {'明治': 1867, '大正': 1911, '昭和': 1925, '平成': 1988, '令和': 2018}
ERA_BOUNDS = (date(1873, 1, 1), date(1912, 7, 30), date(1926, 12, 25), date(1989, 1, 8), date(2019, 5, 1))
NS_X = verify_ndl.NS


class VerificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise VerificationError(message)


def parse_strict_json(raw_bytes, label):
    require(not raw_bytes.startswith(b'\xef\xbb\xbf'), f'UTF-8 BOM present: {label}')
    text = raw_bytes.decode('utf-8')

    def no_dups(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out, f'duplicate JSON key: {label}/{k}')
            out[k] = v
        return out

    def no_const(val):
        raise VerificationError(f'non-finite JSON constant: {label}/{val}')

    try:
        return json.loads(text, object_pairs_hook=no_dups, parse_constant=no_const)
    except json.JSONDecodeError as exc:
        raise VerificationError(f'invalid JSON: {label}: {exc}') from exc


def require_canonical_json_bytes(raw_bytes, obj, label):
    expected = (json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')
    require(raw_bytes == expected, f'non-canonical JSON formatting: {label}')


def unpack_strict_gzip_bytes(blob, label):
    require(len(blob) >= 18 and blob[:10] == verify_ndl.GZIP_HDR, f'gzip header invalid: {label}')
    dec = zlib.decompressobj(-15)
    try:
        raw = dec.decompress(blob[10:]) + dec.flush()
    except zlib.error as exc:
        raise VerificationError(f'gzip decode failed: {label}: {exc}') from exc
    require(dec.eof and len(dec.unused_data) == 8, f'gzip trailing bytes or truncated: {label}')
    crc_exp, sz_exp = struct.unpack('<II', dec.unused_data)
    require((zlib.crc32(raw) & 0xFFFFFFFF) == crc_exp, f'gzip CRC32 mismatch: {label}')
    require((len(raw) & 0xFFFFFFFF) == sz_exp, f'gzip ISIZE mismatch: {label}')
    return raw


def verify_lock(inputs_dir, lock_path):
    require(lock_path.is_file(), f'missing inputs.lock.json: {lock_path}')
    lock = parse_strict_json(lock_path.read_bytes(), lock_path.name)
    require(isinstance(lock, dict) and set(lock.keys()) == set(LOCK_ROLES), 'inputs.lock.json roles mismatch')
    for role in LOCK_ROLES:
        rec = lock[role]
        require(isinstance(rec, dict) and set(rec.keys()) == {'file', 'bytes', 'sha256'}, f'lock entry schema: {role}')
        fname, exp_sz, exp_sha = rec['file'], rec['bytes'], rec['sha256']
        require(isinstance(fname, str) and bool(fname) and '/' not in fname and '\\' not in fname, f'lock filename: {role}')
        require(type(exp_sz) is int and exp_sz > 0, f'lock bytes: {role}')
        require(isinstance(exp_sha, str) and re.fullmatch(r'[0-9a-f]{64}', exp_sha) is not None, f'lock sha256: {role}')
        p = inputs_dir / fname
        require(p.is_file(), f'missing locked input: {p}')
        blob = p.read_bytes()
        require(len(blob) == exp_sz, f'locked size mismatch: {fname}')
        require(hashlib.sha256(blob).hexdigest() == exp_sha, f'locked sha256 mismatch: {fname}')
    return lock


def _ind_parse_short_case_info(text):
    require(isinstance(text, str) and bool(text.strip()) and text == text.strip(), f'supplement case_info: {text!r}')
    m = SHORT_DATE_RE.search(text)
    require(m is not None, f'supplement case_info date: {text!r}')
    pref, era, ev, mo_s, dy_s = text[:m.start()], m[1], m[2], m[3], m[4]
    ey = 1 if ev == '元' else int(ev)
    yr = ERA_BASE[era] + ey
    mo, dy = int(mo_s), int(dy_s)
    require(1 <= mo <= 12 and 1 <= dy <= 31, f'supplement case_info month/day: {text!r}')

    court = auth = chamber = kind = None
    flags = []
    if pref.startswith('公取委'):
        cat = pref[3:]
        require(cat in ('排除措置命令', '課徴金納付命令', '審判審決', '勧告審決', '確約認定', '相談事例', '企業結合事例'), f'unknown FTC cat: {text!r}')
        auth, kind = '公正取引委員会', cat
        flags.append('裁判所以外の機関')
    elif re.fullmatch(r'最(一小|二小|三小|大)(判|決)', pref):
        ms = re.fullmatch(r'最(一小|二小|三小|大)(判|決)', pref)
        court = '最高裁判所'
        chamber = {'一小': '第一小法廷', '二小': '第二小法廷', '三小': '第三小法廷', '大': '大法廷'}[ms[1]]
        kind = '判決' if ms[2] == '判' else '決定'
    elif re.fullmatch(r'大(?:[一二三四五][民刑]|民連)?(判|決)', pref):
        court = '大審院'
        kind = '判決' if pref[-1] == '判' else '決定'
    elif pref in ('知財高判', '知財高決'):
        court = '知的財産高等裁判所'
        kind = '判決' if pref[-1] == '判' else '決定'
    else:
        ml = re.fullmatch(r'([^\s]+?)(地|高|家|簡)(?:([^\s]+?)支)?(判|決|審)', pref)
        require(ml is not None, f'unknown supplement court prefix: {text!r}')
        lvl = {'地': '地方裁判所', '高': '高等裁判所', '家': '家庭裁判所', '簡': '簡易裁判所'}[ml[2]]
        court = f'{ml[1]}{lvl}' + (f'{ml[3]}支部' if ml[3] else '')
        kind = {'判': '判決', '決': '決定', '審': '審判'}[ml[4]]

    if ey < 1:
        flags.append('元号期間不正（原文維持）')
    elif era == '明治' and yr < 1873:
        flags.append('暦法未検証（原文維持）')
    else:
        try:
            d_val = date(yr, mo, dy)
        except ValueError:
            flags.append('暦日不正（原文維持）')
        else:
            idx = list(ERA_BASE).index(era)
            if d_val < ERA_BOUNDS[idx] or (idx + 1 < len(ERA_BOUNDS) and d_val >= ERA_BOUNDS[idx + 1]):
                flags.append('元号期間不正（原文維持）')
    return [court, auth, era, ey, yr, mo, dy, chamber, kind, '；'.join(flags) or '解析成功（警告なし）']


def _row_from_sheet_dict(row_dict, count):
    return [row_dict.get(verify_ndl.col_letter(i)) for i in range(count)]


def _derive_expected_distribution(supp, inter_sheets):
    """Independently derive expected schema v6 distribution rows from verified intermediate sheets & supplement.json."""
    require(isinstance(supp, dict) and set(supp.keys()) == {'data_version', 'entries'}, 'supplement top-level schema')
    data_version = supp['data_version']
    require(type(data_version) is int and data_version >= 1, f'supplement data_version: {data_version!r}')
    entries = supp['entries']
    require(isinstance(entries, list) and len(entries) > 0, 'supplement entries empty')

    main_by_url = {}
    for rd in inter_sheets['判例解説刊行物目次リスト'][1:]:
        vals = _row_from_sheet_dict(rd, 21)
        main_by_url[vals[20]] = vals

    ref_by_url = {}
    for rd in inter_sheets['参考_目次・記事一覧'][1:]:
        vals = _row_from_sheet_dict(rd, 8)
        ref_by_url[vals[7]] = vals

    pkey_by_url = {}
    for rd in inter_sheets['参考_親書誌一覧'][1:]:
        vals = _row_from_sheet_dict(rd, 9)
        pkey_by_url[(vals[0], vals[7])] = vals[1]

    books_by_pk = defaultdict(list)
    for rd in inter_sheets['参考_書籍・号一覧'][1:]:
        vals = _row_from_sheet_dict(rd, 10)
        for pk in (vals[9] or '').split('; '):
            if pk:
                books_by_pk[(vals[0], pk)].append(vals)

    def book_meta(series, bib_url):
        pk = pkey_by_url.get((series, bib_url))
        require(pk is not None, f'unknown ndl_search_bib_url: {series}/{bib_url}')
        brows = books_by_pk.get((series, pk), [])
        require(len(brows) == 1, f'ambiguous/missing book meta: {series}/{bib_url}')
        br = brows[0]
        require(bool(br[3]) and bool(br[4]), f'incomplete book meta: {series}/{bib_url}')
        return br[1], br[2], br[3], br[4]

    exp_entry_keys = {
        'series', 'ndl_search_bib_url', 'ndl_search_article_url',
        'entry_no', 'toc', 'publisher_toc_url', 'cases',
    }
    exp_case_keys = {
        'entry_no', 'toc_case_info', 'hanrei_id', 'court_detail_section', 'jftc_document_key', 'jftc_pdf_url',
    }
    seen_arts, seen_full, seen_eno = set(), set(), set()
    seen_hanrei_sec, seen_jftc_pdf = {}, {}
    ordered = []
    for e_idx, e in enumerate(entries):
        ctx = f'entries[{e_idx}]'
        require(isinstance(e, dict) and set(e.keys()) == exp_entry_keys, f'entry keys: {ctx}')
        series = e['series']
        require(series in SERIES_POS, f'unknown series: {ctx}')
        ctype = SERIES_TYPE[series]
        b_url, t_url, eno, toc, p_url, cases = (
            e['ndl_search_bib_url'], e['ndl_search_article_url'], e['entry_no'],
            e['toc'], e['publisher_toc_url'], e['cases'],
        )
        require(isinstance(b_url, str), f'ndl_search_bib_url type: {ctx}')
        verify_ndl.url_key(b_url)
        require(eno is None or (isinstance(eno, str) and bool(eno.strip())), f'entry_no invalid: {ctx}')
        require(t_url is not None or p_url is not None, f'both URLs null: {ctx}')
        if p_url is not None:
            parts = urlsplit(p_url)
            require(isinstance(p_url, str) and parts.scheme == 'https' and bool(parts.netloc), f'publisher_toc_url: {ctx}')

        require(isinstance(cases, list) and len(cases) >= 1, f'cases invalid: {ctx}')
        slot_order, slot_cases = [], defaultdict(list)
        for ci, c in enumerate(cases):
            require(isinstance(c, dict) and set(c.keys()) == exp_case_keys, f'case keys: {ctx}[{ci}]')
            c_en, c_tci, c_hid, c_sec, c_jid, c_jpdf = (
                c['entry_no'], c['toc_case_info'], c['hanrei_id'],
                c['court_detail_section'], c['jftc_document_key'], c['jftc_pdf_url'],
            )
            require(c_en is None or (isinstance(c_en, str) and bool(c_en.strip())), f'case entry_no: {ctx}[{ci}]')
            require(c_tci is None or (isinstance(c_tci, str) and bool(c_tci.strip())), f'case toc_case_info: {ctx}[{ci}]')
            if c_hid is None:
                require(c_sec is None, f'court_detail_section must be null when hanrei_id is null: {ctx}[{ci}]')
            else:
                require(isinstance(c_hid, str) and HANREI_ID_RE.fullmatch(c_hid) is not None, f'case hanrei_id: {ctx}[{ci}]')
                require(type(c_sec) is int and c_sec in VALID_SECTIONS, f'court_detail_section invalid: {ctx}[{ci}]')
            if c_jid is None:
                require(c_jpdf is None, f'jftc_pdf_url must be null when jftc_document_key is null: {ctx}[{ci}]')
            else:
                require(isinstance(c_jid, str) and JFTC_DOCUMENT_KEY_RE.fullmatch(c_jid) is not None, f'jftc_document_key invalid: {ctx}[{ci}]')
                if c_jpdf is not None:
                    require(isinstance(c_jpdf, str) and JFTC_PDF_RE.fullmatch(c_jpdf) is not None, f'jftc_pdf_url invalid: {ctx}[{ci}]')
            if c_en not in slot_cases:
                slot_order.append(c_en)
            slot_cases[c_en].append(c)

        if len(slot_order) == 1:
            require(slot_order[0] == eno, f'single slot entry_no mismatch: {ctx}')
        else:
            require(len(slot_order) <= len(CIRCLED), f'slot overflow: {ctx}')
            circ = CIRCLED[:len(slot_order)]
            if eno is None:
                exp_slots = list(circ)
            else:
                require(eno.endswith(circ), f'multi-slot parent entry_no: {ctx}')
                exp_slots = [eno[:-len(circ)] + ch for ch in circ]
            require(slot_order == exp_slots, f'multi-slot sequence: {ctx}')

        for s_en in slot_order:
            sc = slot_cases[s_en]
            require(len({c['toc_case_info'] for c in sc}) == 1, f'same-slot toc_case_info mismatch: {ctx}')
            require(len({(c['hanrei_id'], c['court_detail_section']) for c in sc}) == 1, f'same-slot hanrei_id must be unique: {ctx}')
            if len(sc) > 1:
                jids = [c['jftc_document_key'] for c in sc]
                require(all(j is not None for j in jids) and len(set(jids)) == len(jids), f'multi-row slot requires unique non-null jftc_document_key: {ctx}')

        all_tci = all(c['toc_case_info'] is not None for c in cases)
        no_tci = all(c['toc_case_info'] is None for c in cases)
        require(all_tci or no_tci, f'mixed toc_case_info presence: {ctx}')

        if t_url is None:
            require(isinstance(toc, dict) and set(toc.keys()) == {'toc_heading'}, f'toc object: {ctx}')
            heading = toc['toc_heading']
            require(isinstance(heading, str) and bool(heading.strip()), f'toc_heading empty: {ctx}')
            require(eno is not None and all_tci, f'publisher-added requires entry_no & toc_case_info: {ctx}')
            vi, iss, per, ptit = book_meta(series, b_url)
            ndl_raw = ndl_cit = ndl_parsed = None
        else:
            require(isinstance(t_url, str), f'ndl_search_article_url type: {ctx}')
            verify_ndl.url_key(t_url)
            require(t_url not in seen_arts, f'duplicate ndl_search_article_url: {t_url}')
            seen_arts.add(t_url)
            require(toc is None, f'NDL article must have toc=null: {ctx}')
            if p_url is not None:
                require(all_tci, f'partial supp requires toc_case_info: {ctx}')
            if t_url in main_by_url:
                m = main_by_url[t_url]
                require(m[0] == series and m[19] == b_url, f'intermediate book/series mismatch: {ctx}')
                vi, iss, per, ptit = m[2], m[3], m[4], m[5]
                ndl_raw, heading, ndl_cit = m[6], m[7], m[8]
                ndl_parsed = m[9:19]
            elif t_url in ref_by_url:
                require(all_tci, f'adopted ref article requires toc_case_info: {ctx}')
                ar = ref_by_url[t_url]
                require(ar[0] == series, f'ref series mismatch: {ctx}')
                vi, iss, per, ptit = book_meta(series, b_url)
                require(ar[1] == vi, f'ref volume mismatch: {ctx}')
                ndl_raw = ar[5]
                _, heading = verify_ndl.independent_extract(series, ndl_raw, ptit if series == '判例百選' else '')
                require(bool(heading), f'ref heading empty: {ctx}')
                ndl_cit = ndl_parsed = None
            else:
                raise VerificationError(f'orphaned ndl_search_article_url: {ctx}/{t_url}')

        if series == '判例百選' and p_url is not None:
            my = YUHIKAKU_RE.fullmatch(p_url)
            require(my is not None and iss is not None and int(my[1]) == iss, f'Yuhikaku URL/issue mismatch: {ctx}')

        iss_key = (SERIES_POS[series], verify_ndl.period_order(per), (0, iss, '') if iss is not None else (1, 0, vi))
        for sl_idx, s_en in enumerate(slot_order):
            sl = sorted(slot_cases[s_en], key=lambda c: (1, '') if c['jftc_document_key'] is None else (0, c['jftc_document_key']))
            for c in sl:
                c_tci, c_hid, c_sec, c_jid, c_jpdf = (
                    c['toc_case_info'], c['hanrei_id'], c['court_detail_section'],
                    c['jftc_document_key'], c['jftc_pdf_url'],
                )
                if c_hid is not None:
                    prev_sec = seen_hanrei_sec.get(c_hid)
                    if prev_sec is None:
                        seen_hanrei_sec[c_hid] = c_sec
                    else:
                        require(prev_sec == c_sec, f'cross-row court_detail_section conflict: {c_hid}')
                if c_jid is not None:
                    if c_jid not in seen_jftc_pdf:
                        seen_jftc_pdf[c_jid] = c_jpdf
                    else:
                        require(seen_jftc_pdf[c_jid] == c_jpdf, f'cross-row jftc_pdf_url conflict: {c_jid}')

                if c_tci is None:
                    tci_out, p_out = ndl_cit, ndl_parsed
                else:
                    tci_out, p_out = c_tci, _ind_parse_short_case_info(c_tci)

                if t_url is None:
                    src_label = '出版社目次補完（NDL未収録）'
                elif p_url is not None:
                    src_label = '出版社目次補完（NDL一部補完）'
                elif c_tci is None:
                    src_label = 'NDL原文'
                elif len(slot_order) > 1:
                    src_label = 'NDL原文分割'
                else:
                    src_label = 'NDL原文補正'

                c_det = f'https://www.courts.go.jp/hanrei/{c_hid}/detail{c_sec}/index.html' if c_hid is not None else None
                c_pdf = f'https://www.courts.go.jp/assets/hanrei/hanrei-pdf-{c_hid}.pdf' if c_hid is not None else None
                j_det = f'https://snk.jftc.go.jp/DC005/{c_jid}' if c_jid is not None else None

                fk = (series, b_url, t_url, s_en, c_hid, c_jid)
                require(fk not in seen_full, f'duplicate row key: {fk}')
                seen_full.add(fk)
                if s_en is not None:
                    ek = (series, b_url, s_en, c_hid, c_jid)
                    require(ek not in seen_eno, f'duplicate entry_no key: {ek}')
                    seen_eno.add(ek)
                vals = [
                    series, ctype, vi, iss, per, ptit,
                    ndl_raw, heading, tci_out, s_en,
                    *p_out, src_label,
                    b_url, t_url, p_url,
                    c_hid, c_det, c_pdf, c_jid, j_det, c_jpdf,
                ]
                row_obj = dict(zip(DIST_COLUMNS, vals))
                ordered.append((iss_key, e_idx, sl_idx, (1, '') if c_jid is None else (0, c_jid), row_obj))

    missing = set(main_by_url) - seen_arts
    require(not missing, f'unrecorded primary-sheet articles ({len(missing)}): {sorted(missing)[:3]}')
    ordered.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    return data_version, [x[4] for x in ordered]


def _verify_dist_excel_layout_and_hyperlinks(path, expected_rows):
    def related(archive, part, rel_id):
        parent = PurePosixPath(part).parent
        rel_path = str(parent / '_rels' / (PurePosixPath(part).name + '.rels'))
        rels = ET.fromstring(archive.read(rel_path))
        ms = [r for r in rels if r.get('Id') == rel_id]
        require(len(ms) == 1 and ms[0].get('TargetMode') != 'External', f'Excel rel invalid: {part}/{rel_id}')
        tgt = ms[0].get('Target')
        require(bool(tgt), f'Excel rel target missing: {part}/{rel_id}')
        return tgt.lstrip('/') if tgt.startswith('/') else posixpath.normpath(str(parent / tgt))

    row_count = len(expected_rows)
    with zipfile.ZipFile(path) as z:
        wb = ET.fromstring(z.read('xl/workbook.xml'))
        sheet_elems = wb.findall('m:sheets/m:sheet', NS_X)
        require(len(sheet_elems) == 1, 'Excel sheet count must be 1')
        sh = sheet_elems[0]
        require(sh.get('name') == DIST_SHEET and sh.get('state', 'visible') == 'visible', 'Excel sheet name/visibility')
        rel_attr = '{' + NS_X['r'] + '}id'
        part = related(z, 'xl/workbook.xml', sh.get(rel_attr))
        ws = ET.fromstring(z.read(part))
        pane = ws.find('m:sheetViews/m:sheetView/m:pane', NS_X)
        require(
            pane is not None and pane.get('state') == 'frozen' and pane.get('ySplit') == '1' and pane.get('topLeftCell') == 'A2',
            'Excel freeze_panes invalid',
        )
        if row_count:
            exp_ref = f'A1:{verify_ndl.col_letter(len(DIST_COLUMNS) - 1)}{row_count + 1}'
            tparts = ws.findall('m:tableParts/m:tablePart', NS_X)
            require(len(tparts) == 1, 'Excel table count invalid')
            tbl = ET.fromstring(z.read(related(z, part, tparts[0].get(rel_attr))))
            require(tbl.get('ref') == exp_ref, f'Excel table range mismatch: {tbl.get("ref")} != {exp_ref}')
            af = tbl.find('m:autoFilter', NS_X)
            require(af is not None and af.get('ref') == exp_ref, 'Excel autoFilter range mismatch')

        parent = PurePosixPath(part).parent
        rel_path = str(parent / '_rels' / (PurePosixPath(part).name + '.rels'))
        ext_rels = {}
        if rel_path in z.namelist():
            rels = ET.fromstring(z.read(rel_path))
            for rel in rels:
                if rel.get('TargetMode') == 'External':
                    ext_rels[rel.get('Id')] = rel.get('Target')

        actual_links = {}
        for hl in ws.findall('m:hyperlinks/m:hyperlink', NS_X):
            ref = hl.get('ref')
            rid = hl.get(rel_attr)
            require(bool(ref) and ref not in actual_links, f'Excel hyperlink ref invalid/duplicate: {ref}')
            require(rid in ext_rels and bool(ext_rels[rid]), f'Excel hyperlink rel missing: {ref}/{rid}')
            actual_links[ref] = ext_rels[rid]

        require(len(actual_links) <= MAX_EXCEL_HYPERLINKS, f'Excel hyperlink limit exceeded: {len(actual_links)}')
        expected_links = {}
        for r_idx, r in enumerate(expected_rows, 2):
            for c_idx, key in enumerate(DIST_COLUMNS):
                if key in HYPERLINK_COLUMNS and r[key] is not None:
                    expected_links[f'{verify_ndl.col_letter(c_idx)}{r_idx}'] = r[key]
        require(
            actual_links == expected_links,
            f'Excel hyperlinks mismatch: actual={len(actual_links)} expected={len(expected_links)}',
        )
        return actual_links


def _verify_single_output(inputs_dir, lock, output_dir, expected_data_version, expected_rows, inter_sheets_cache=None):
    require(output_dir.is_dir(), f'output directory missing: {output_dir}')
    expected_files = {
        'ndl-toc-list-intermediate.xlsx',
        'hanrei-publications-toc-list.json.gz',
        'hanrei-publications-toc-list.xlsx',
        'manifest.json',
    }
    actual_files = {p.name for p in output_dir.iterdir()}
    require(actual_files == expected_files, f'output directory files mismatch: {sorted(actual_files)}')

    inter_path = output_dir / 'ndl-toc-list-intermediate.xlsx'
    if inter_sheets_cache is None:
        try:
            inter_sheets, _ = verify_ndl.verify_ndl(inter_path, inputs_dir)
        except verify_ndl.VerificationError as exc:
            raise VerificationError(f'intermediate workbook invalid: {exc}') from exc
    else:
        inter_sheets = inter_sheets_cache

    gz_path = output_dir / 'hanrei-publications-toc-list.json.gz'
    gz_bytes = gz_path.read_bytes()
    json_bytes = unpack_strict_gzip_bytes(gz_bytes, gz_path.name)
    payload = parse_strict_json(json_bytes, gz_path.name)
    require_canonical_json_bytes(json_bytes, payload, gz_path.name)

    require(
        isinstance(payload, dict)
        and list(payload.keys()) == ['schema_version', 'data_version', 'creator', 'license', 'series_catalog', 'sources', 'rows'],
        'distribution JSON top-level keys/order mismatch',
    )
    require(payload['schema_version'] == SCHEMA_VERSION and type(payload['schema_version']) is int, 'JSON schema_version')
    require(payload['data_version'] == expected_data_version and type(payload['data_version']) is int, 'JSON data_version')
    require(payload['creator'] == CREATOR, 'JSON creator')
    require(payload['license'] == EXPECTED_LICENSE, 'JSON license')
    require(payload['series_catalog'] == EXPECTED_SERIES_CATALOG, 'JSON series_catalog')

    sources = payload['sources']
    require(isinstance(sources, list) and len(sources) == len(EXPECTED_SOURCE_HEADERS), 'JSON sources length')
    for src, (exp_t, exp_p, exp_u, exp_terms) in zip(sources, EXPECTED_SOURCE_HEADERS):
        require(isinstance(src, dict), 'JSON source object')
        exp_keys = {'title', 'provider', 'source_url', 'transformations'} | ({'terms_url'} if exp_terms else set())
        require(set(src.keys()) == exp_keys, f'JSON source keys: {exp_t}')
        require(src['title'] == exp_t and src['provider'] == exp_p and src['source_url'] == exp_u, f'JSON source values: {exp_t}')
        require(isinstance(src['transformations'], str) and bool(src['transformations'].strip()), f'JSON source transformations: {exp_t}')
        if exp_terms:
            require(src['terms_url'] == exp_terms, f'JSON terms_url: {exp_t}')

    rows = payload['rows']
    require(isinstance(rows, list) and len(rows) == len(expected_rows), f'JSON row count mismatch: {len(rows)} != {len(expected_rows)}')
    for idx, (act, exp) in enumerate(zip(rows, expected_rows)):
        if act != exp:
            diff = [k for k in DIST_COLUMNS if act.get(k) != exp.get(k)]
            raise VerificationError(f'JSON row {idx} mismatch on {diff}: actual={act} expected={exp}')

    man_path = output_dir / 'manifest.json'
    man_bytes = man_path.read_bytes()
    manifest = parse_strict_json(man_bytes, man_path.name)
    require_canonical_json_bytes(man_bytes, manifest, man_path.name)
    exp_manifest = {
        'schema_version': SCHEMA_VERSION,
        'data_version': expected_data_version,
        'payload': {
            'file': 'hanrei-publications-toc-list.json.gz',
            'gzip_bytes': len(gz_bytes),
            'json_bytes': len(json_bytes),
            'sha256': hashlib.sha256(gz_bytes).hexdigest(),
        },
    }
    require(manifest == exp_manifest, f'manifest mismatch: {manifest} != {exp_manifest}')

    xlsx_path = output_dir / 'hanrei-publications-toc-list.xlsx'
    try:
        dist_sheets = verify_ndl.read_sheets(xlsx_path)
    except verify_ndl.VerificationError as exc:
        raise VerificationError(f'Excel read/type error: {exc}') from exc
    require(list(dist_sheets.keys()) == [DIST_SHEET], f'Excel sheet names: {list(dist_sheets.keys())}')
    sheet_rows = dist_sheets[DIST_SHEET]
    require(sheet_rows and sheet_rows[0] == verify_ndl.row_dict(DIST_HEADERS), 'Excel headers mismatch')
    exp_excel_rows = [
        verify_ndl.row_dict([
            (HYPERLINK_COLUMNS[k] if (k in HYPERLINK_COLUMNS and r[k] is not None) else r[k])
            for k in DIST_COLUMNS
        ])
        for r in expected_rows
    ]
    try:
        verify_ndl.equal_rows(sheet_rows[1:], exp_excel_rows, 'Excel distribution rows')
    except verify_ndl.VerificationError as exc:
        raise VerificationError(f'Excel cell mismatch: {exc}') from exc
    dist_hyperlinks = _verify_dist_excel_layout_and_hyperlinks(xlsx_path, expected_rows)

    return {
        'inter_sheets': inter_sheets,
        'dist_sheets': dist_sheets,
        'dist_hyperlinks': dist_hyperlinks,
        'json_bytes': json_bytes,
        'gz_bytes': gz_bytes,
        'man_bytes': man_bytes,
    }


def verify_all(inputs_dir=Path('inputs'), lock_path=Path('inputs.lock.json'), output_dir=Path('dist'), reproduce_dir=None):
    """Run full independent generation & reproducibility verification per SPEC §7."""
    lock = verify_lock(inputs_dir, lock_path)
    try:
        inter_sheets_1, _ = verify_ndl.verify_ndl(output_dir / 'ndl-toc-list-intermediate.xlsx', inputs_dir)
    except verify_ndl.VerificationError as exc:
        raise VerificationError(f'intermediate workbook invalid: {exc}') from exc

    supp_path = inputs_dir / lock['supplement']['file']
    supp = parse_strict_json(supp_path.read_bytes(), supp_path.name)
    exp_dv, exp_rows = _derive_expected_distribution(supp, inter_sheets_1)

    res1 = _verify_single_output(inputs_dir, lock, output_dir, exp_dv, exp_rows, inter_sheets_cache=inter_sheets_1)

    if reproduce_dir is None:
        return 'GO_GENERATION_ONLY'

    recompressed = gzip.compress(res1['json_bytes'], compresslevel=9, mtime=0)
    require(recompressed == res1['gz_bytes'], 're-compression byte mismatch at level=9, mtime=0')

    res2 = _verify_single_output(inputs_dir, lock, reproduce_dir, exp_dv, exp_rows)
    require(res1['gz_bytes'] == res2['gz_bytes'], 'reproducibility mismatch: json.gz bytes differ')
    require(res1['man_bytes'] == res2['man_bytes'], 'reproducibility mismatch: manifest.json bytes differ')
    require(res1['inter_sheets'] == res2['inter_sheets'], 'reproducibility mismatch: intermediate Excel differs')
    require(res1['dist_sheets'] == res2['dist_sheets'], 'reproducibility mismatch: distribution Excel differs')
    require(res1['dist_hyperlinks'] == res2['dist_hyperlinks'], 'reproducibility mismatch: distribution Excel hyperlinks differ')
    return 'GO_REPRODUCIBILITY'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, default=Path('inputs'))
    parser.add_argument('--lock', type=Path, default=Path('inputs.lock.json'))
    parser.add_argument('--output', type=Path, default=Path('dist'))
    parser.add_argument('--reproduce-with', type=Path, default=None)
    args = parser.parse_args()
    verdict = verify_all(
        inputs_dir=args.inputs, lock_path=args.lock, output_dir=args.output, reproduce_dir=args.reproduce_with,
    )
    print(verdict)
