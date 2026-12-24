"""Build the 5-series NDL contents master offline from unmodified DC-NDL RDF (.rdf.gz) exports."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import os
from pathlib import Path
import re
import struct
import tempfile
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zipfile
import zlib

NS = {
    'd': 'http://purl.org/dc/terms/',
    'n': 'http://ndl.go.jp/dcndl/terms/',
    'r': 'http://www.w3.org/1999/02/22-rdf-syntax-ns#',
    's': 'http://www.w3.org/2000/01/rdf-schema#',
}
GZIP_HEADER = bytes.fromhex('1f8b08000000000002ff')

ERA_BASE = {'明治': 1867, '大正': 1911, '昭和': 1925, '平成': 1988, '令和': 2018}
ERA_START = {
    '明治': date(1873, 1, 1),
    '大正': date(1912, 7, 30),
    '昭和': date(1926, 12, 25),
    '平成': date(1989, 1, 8),
    '令和': date(2019, 5, 1),
}
ERA_END = dict(zip(ERA_START, list(ERA_START.values())[1:] + [None]))
ERA_SHORT = {'明': '明治', '大': '大正', '昭': '昭和', '平': '平成', '令': '令和'}

BRACKETS = re.compile(r'\[([^\[\]】]+)[\]】]|［([^［］]+)］')
YEAR = (
    r'(?:(?P<era>明治|大正|昭和|平成|令和|明|大|昭|平|令)\s*(?P<era_year>元|[0-9]+)(?:\s*\([0-9]{4}\))?'
    r'|(?P<gregorian>(?<![0-9])[0-9]{4})(?:\s*\((?:明治|大正|昭和|平成|令和)\s*(?:元|[0-9]+)\))?)'
)
WORD_DATE = r'\s*年\s*(?P<word_month>[0-9]+)\s*月\s*(?P<word_day>[0-9]+)\s*日'
DOT_DATE = (
    r'(?:\s*\.\.?\s*|\s*年\s*\.?\s*)(?P<dot_month>[0-9]+)\s*\.\s*(?P<dot_day>[0-9]+)'
    r'(?:日(?=\s*(?:判決|決定|審判|命令|裁決|審決|他|$)))?'
)
MDOT_DATE = r'\s*・\s*(?P<mdot_month>[0-9]+)\s*・\s*(?P<mdot_day>[0-9]+)(?![0-9・月])'
DATE_PATTERN = re.compile(YEAR + r'(?:' + WORD_DATE + r'|' + DOT_DATE + r'|' + MDOT_DATE + r')')
DATE_LIKE = re.compile(
    r'(?:元|[0-9]+)(?:\s*年\s*[0-9]+\s*月\s*[0-9]+\s*日'
    r'|(?:\s*\.\.?\s*|\s*年\s*\.?\s*)[0-9]+\s*\.\s*[0-9]+'
    r'|\s*・\s*[0-9]+\s*・\s*[0-9]+(?![0-9・月]))'
)
ERA_TYPO = re.compile(r'平和(?=\s*' + DATE_LIKE.pattern + r')')
CASE_CUE = re.compile(
    r'裁|審院|判決|決定|最[一二三大123]?小?[判決]|[地高家簡][判決]'
    r'|審決|審判|委員|公取委|庁|命令|裁決|勧告|小法廷|大法廷|[一二三123]?小[判決]|大[判決]'
)

COURT_PATTERN = re.compile(
    r'(?:最高裁(?:判所)?|大審院|[^\s]+?(?:高等裁判所|地方裁判所|家庭裁判所|簡易裁判所|[高地家簡]裁)(?:[^\s]+支部)?)'
)
COURT_SHORT = re.compile(r'(?P<place>[^\s]+?)(?P<level>[高地家簡])(?P<kind>[判決])')
SUPREME_SHORT = re.compile(
    r'^(?:最高裁(?:判所)?|最)?(?:(?P<bench_s>大|一小|二小|三小|1小|2小|3小|小))?(?P<kind>[判決])$'
)
BENCH_MAP = {
    '大': '大法廷',
    '一小': '第一小法廷', '二小': '第二小法廷', '三小': '第三小法廷',
    '1小': '第一小法廷', '2小': '第二小法廷', '3小': '第三小法廷',
    '小': None,
}
AGENCY_PATTERN = re.compile(r'.+(?:委員会|委員|庁|審判所)|公取委|裁判官弾劾裁(?:判所)?')
BENCH_PAT = r'(大法廷|第一小法廷|第二小法廷|第三小法廷|第1小法廷|第2小法廷|第3小法廷|一小法廷|二小法廷|三小法廷|1小法廷|2小法廷|3小法廷)'
BENCH_NORM = {
    '大法廷': '大法廷',
    '第一小法廷': '第一小法廷', '第二小法廷': '第二小法廷', '第三小法廷': '第三小法廷',
    '第1小法廷': '第一小法廷', '第2小法廷': '第二小法廷', '第3小法廷': '第三小法廷',
    '一小法廷': '第一小法廷', '二小法廷': '第二小法廷', '三小法廷': '第三小法廷',
    '1小法廷': '第一小法廷', '2小法廷': '第二小法廷', '3小法廷': '第三小法廷',
}
DIVISION = re.compile(r'^(?:第[一二三四五六七八九十0-9]+(?:民事|刑事)部|民事刑事連合部|民事連合部|刑事連合部)')
KINDS = frozenset((
    '判決', '決定', '中間判決', '命令', '審判', '和解', '判定',
    '裁決', '勧告審決', '審判審決', '排除措置命令', '排除措置命令・課徴金納付命令',
    '同意審決', '勧告', '確約認定', '審決', '課徴金納付命令',
    '責任裁定', '審査結果', '事前相談', '確約計画の認定', '事件審査',
))
KINDS_BY_LEN = tuple(sorted(KINDS, key=len, reverse=True))

HOSO_TAIL_PAREN_SCOPE = re.compile(
    r'\((?:最高裁(?:判所)?|最[一二三大123]?小?[判決]|(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)\.[0-9]+\.[0-9]+[^()]*最高裁)[^()]*(?:\))?\s*$'
)
HOSO_HEAD_LENTICULAR = re.compile(r'^【(最高裁(?:判決|決定)[^】]+)】')
HOSO_TAIL_SERIES = re.compile(r'\s*\((?:最高|最髙)裁判所判例解説(?:[^()]|\([^()]*\))*\)\s*$')
HOSO_HEAD_CORNER = re.compile(
    r'^(?:(?:最高|最髙)裁判所判例解説(?:\s*[:：]\s*[^関係]+?(?=(?:民事|刑事)関係)|\([^()]*\)|[^\s]*)\s*'
    r'|最高裁判例解説\s*)?(?:(?:民事|刑事)関係(?:\([0-9]+\))?\s*)?'
)
HOSO_PREFIX_CIT = re.compile(
    HOSO_HEAD_CORNER.pattern
    + r'((?:最高裁(?:判所)?(?:判決|決定)\s*(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)\.[0-9]+\.[0-9]+'
    r'|(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)(?:\.|・|年)[0-9]+(?:\.|・)[0-9]+'
    r'[\s,、\.]*(?:[0-9]+\.)?(?:大法廷|第[一二三123]小法廷|大|[一二三123]?小)(?:判決|決定|判|決)))(?=\s|$)'
)
HOSO_BOUND_VOLUME = re.compile(
    r'([0-9]+)\(([0-9]+)\)-\1\(([0-9]+)\)\s*([0-9]{4})([0-9]{2})00-\4([0-9]{2})00(?:\([^)]*\))?'
)
HOSO_COMMENT_FULL = re.compile(r'^([0-9]+)\(([0-9]+)\)[\s:]+([0-9]{4})\.([0-9]{1,2})(?:\.[0-9]{1,2})?$')

JURIST_CORNER = re.compile(r'^(?:<時の判例>|時の判例|最高裁(?:\s*大法廷)?\s*時の判例)')
JURIST_DAIBENCH = re.compile(r'^最高裁\s*大法廷\s*時の判例')
JURIST_HEAD_STRIP = re.compile(r'^(?:<時の判例>|(?:最高裁(?:\s*大法廷)?\s*)?時の判例)(?:--|\s+)(?:(?:民事|刑事)\s+)?')
JURIST_TAIL_DIV = re.compile(r'\s*[:：]\s*(?:民事|刑事)\s*$')
JURIST_COLON_CIT = re.compile(
    r'\s*:\s*(最高裁(?:判所)?(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)年[0-9]+月[0-9]+日'
    r'(?:大法廷|第[一二三123]小法廷)?(?:判決|決定))(?:\s+.*)?$'
)
JURIST_MULTI_DASH_CIT = re.compile(
    r'--((?:最高裁(?:判所)?|最(?:大|[一二三123]小)?[判決])[^,\s]*(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)\.[0-9]+\.[0-9]+[^,\s]*)'
)
JURIST_TRAILING_CIT = re.compile(
    r'\s+((?:最高裁(?:判所)?|最(?:大|[一二三123]小)?[判決])[^\s]*\s*(?:判決|決定)?\s*'
    r'(?:明治|大正|昭和|平成|令和|明|大|昭|平|令)\s*(?:元|[0-9０-９]+)[.．][0-9０-９]+[.．][0-9０-９]+[^\s]*)$'
)

MAIN_SHEET = '判例解説刊行物目次リスト'
MAIN_HEADER = [
    'シリーズ名', '解説種別', '巻号表記（原文・キー）', '通号', '刊行時期',
    '掲載誌・書籍名', 'NDL目次（原文）', '目次（見出し）', '目次（裁判等情報）',
    '裁判所', '機関（裁判所以外）', '年（和暦1）', '年（和暦2）', '年（西暦）',
    '月', '日', '法廷（最高裁）', '裁判等種別', '裁判等情報の解析結果',
    'NDLサーチ書誌URL', 'NDLサーチ雑誌記事索引URL',
]


@dataclass(frozen=True)
class SeriesSpec:
    role: str
    filename: str
    series: str
    commentary_type: str
    publisher: str
    source_publication: str
    ndl_bib_id: str
    ndl_identifier: str
    parent_bib_filter: str | None
    single_volume_re: re.Pattern


SERIES_CATALOG = (
    SeriesSpec(
        'rdf_hyakusen', 'ndl-hyakusen.rdf.gz', '判例百選', '判例評釈', '有斐閣', '別冊ジュリスト',
        '000000021418', 'ISSN 1342-5048', None,
        re.compile(r'(?:[0-9]+巻[0-9]+号)?\(通号\s*([0-9]+)\)\s*([0-9]{4})年([0-9]{1,2})月'),
    ),
    SeriesSpec(
        'rdf_watch', 'ndl-watch.rdf.gz', '新・判例解説Watch', '判例評釈', '日本評論社', '新・判例解説Watch（法学セミナー増刊）',
        '025298002', '請求記号 Z71-V916', None,
        re.compile(r'([0-9]+)巻\s*([0-9]{4})年([0-9]{1,2})月'),
    ),
    SeriesSpec(
        'rdf_remarks', 'ndl-remarks.rdf.gz', '私法判例リマークス', '判例評釈', '日本評論社', '私法判例リマークス（法律時報別冊）',
        '000000074346', '請求記号 Z2-1852', None,
        re.compile(r'\(([0-9]+)\):([0-9]{4})\.(上|下)'),
    ),
    SeriesSpec(
        'rdf_hoso_jiho', 'ndl-hoso-jiho.rdf.gz', '最高裁判所判例解説（法曹時報）', '調査官解説', '法曹会', '法曹時報',
        '000000021780', 'ISSN 0023-9453', '000000021780',
        re.compile(r'([0-9]+)巻([0-9]+)号\s*([0-9]{4})年([0-9]{1,2})月'),
    ),
    SeriesSpec(
        'rdf_jurist', 'ndl-jurist.rdf.gz', '最高裁時の判例（ジュリスト）', '調査官解説', '有斐閣', 'ジュリスト',
        '000000011053', 'ISSN 0448-0791', '000000011053',
        re.compile(
            r'(?:([0-9]+)号\s*([0-9]{4})年([0-9]{1,2})月(?:[0-9]{1,2}日(?:(?:/|-[0-9]{4}年[0-9]{1,2}月)[0-9]{1,2}日)?)?'
            r'|\(通号\s*([0-9]+)\)\s*(?:\(_L\)\s*)?([0-9]{4})(?:年([0-9]{1,2})月|\.([0-9]{1,2})\.[0-9]{1,2}(?:/[0-9]{1,2})?))'
        ),
    ),
)


class DataError(ValueError):
    """Input evidence cannot support a unique, internally consistent result."""


def require(condition, message):
    if not condition:
        raise DataError(message)


def attribute(prefix, name):
    return '{' + NS[prefix] + '}' + name


def text(element, path):
    return element.findtext(path, default='', namespaces=NS)


def ndl_key(url):
    parsed = urlsplit(url or '')
    require(
        parsed.scheme == 'https'
        and parsed.netloc == 'ndlsearch.ndl.go.jp'
        and re.fullmatch(r'/books/[^/]+', parsed.path)
        and not parsed.query,
        f'NDL書誌URL不正: {url!r}',
    )
    return parsed.path.rsplit('/', 1)[-1]


def decompress_strict_gzip(path):
    """Verify canonical single-member gzip header, CRC32, ISIZE and no trailing bytes."""
    data = path.read_bytes()
    require(len(data) >= 18 and data[:10] == GZIP_HEADER, f'gzipヘッダー不正: {path.name}')
    decompressor = zlib.decompressobj(-zlib.MAX_WBITS)
    try:
        raw = decompressor.decompress(data[10:]) + decompressor.flush()
    except zlib.error as exc:
        raise DataError(f'gzip展開失敗: {path.name}: {exc}') from exc
    require(decompressor.eof and len(decompressor.unused_data) == 8, f'gzip終端又は余剰バイト不正: {path.name}')
    crc32_val, isize_val = struct.unpack('<II', decompressor.unused_data)
    require((zlib.crc32(raw) & 0xFFFFFFFF) == crc32_val, f'gzip CRC32不一致: {path.name}')
    require((len(raw) & 0xFFFFFFFF) == isize_val, f'gzip ISIZE不一致: {path.name}')
    return raw


@dataclass(frozen=True)
class Parent:
    series: str
    key: str
    title: str
    volume: str
    issued: str
    references: int
    direct_count: int
    url: str
    rights: str

    def row(self):
        return [
            self.series, self.key, self.title, self.volume, self.issued,
            self.references, self.direct_count, self.url, self.rights,
        ]


@dataclass(frozen=True)
class Article:
    key: str
    comment: str
    title: str
    url: str


@dataclass
class SeriesSource:
    spec: SeriesSpec
    parents: dict
    articles: dict
    edges: list
    direct: list


@dataclass
class Master:
    books: list
    articles: list
    main: list
    reference_warnings: list


def article_in_scope(series, label):
    """Filter periodical articles per SPEC 4.1."""
    if series == '最高裁判所判例解説（法曹時報）':
        if '判例解説' in label or label.startswith(('民事関係', '刑事関係')):
            return True
        if HOSO_HEAD_LENTICULAR.match(label):
            return True
        m_tail = HOSO_TAIL_PAREN_SCOPE.search(label)
        return bool(m_tail and DATE_PATTERN.search(normalize_case(m_tail.group(0))))
    if series == '最高裁時の判例（ジュリスト）':
        return bool(JURIST_CORNER.match(label))
    return True


def read_series_rdf(rdf_gz_path, spec):
    """Parse one series .rdf.gz and retain all in-scope parent/article records."""
    raw = decompress_strict_gzip(rdf_gz_path).decode('utf-8-sig')
    root = ET.fromstring('<root>' + re.sub(r'<\?xml[^?]*\?>', '', raw) + '</root>')
    require(len(root) > 0, f'RDF書誌なし: {spec.filename}')
    parents, articles, edges, direct = {}, {}, [], []
    for position, entry in enumerate(root, 1):
        require(entry.tag == attribute('r', 'RDF'), f'RDF要素不正: {spec.filename}/{position}')
        bibs = entry.findall('n:BibResource', NS)
        admins = entry.findall('n:BibAdminResource', NS)
        require(len(bibs) == len(admins) == 1, f'書誌構造不正: {spec.filename}/{position}')
        bib, admin = bibs[0], admins[0]
        url = admin.get(attribute('r', 'about'))
        key = ndl_key(url)
        title = text(bib, 'd:title')
        require(title.strip(), f'親書誌タイトル欠落: {spec.series}/{key}')
        if spec.parent_bib_filter and text(bib, 'd:identifier') != spec.parent_bib_filter:
            continue
        require(key not in parents, f'親書誌キー重複: {spec.series}/{key}')
        refs = bib.findall('d:hasPart', NS)
        contents = bib.findall('d:tableOfContents/r:Description/d:title', NS)
        rights = admin.find('n:rights', NS)
        kept_refs = 0
        for index, ref in enumerate(refs, 1):
            article_url = ref.get(attribute('r', 'resource'))
            article_key = ndl_key(article_url)
            comment = ref.get(attribute('s', 'comment'))
            label = ref.get(attribute('s', 'label'))
            require(
                comment and comment.strip() and label and label.strip(),
                f'記事タイトル又は巻号コメント欠落: {spec.series}/{key}/{article_key}',
            )
            if not article_in_scope(spec.series, label):
                continue
            kept_refs += 1
            article = Article(article_key, comment, label, article_url)
            require(
                article_key not in articles or articles[article_key] == article,
                f'同一記事の原文矛盾: {spec.series}/{article_key}; 親={key}',
            )
            articles.setdefault(article_key, article)
            edges.append([spec.series, key, index, article_key, comment])
        parents[key] = Parent(
            spec.series, key, title, text(bib, 'n:volume/r:Description/r:value'),
            text(bib, 'd:issued'), kept_refs, len(contents), url,
            rights.get(attribute('r', 'resource'), '') if rights is not None else '',
        )
        for index, item in enumerate(contents, 1):
            direct.append([spec.series, key, title, index, item.text or '', url])
    return SeriesSource(spec, parents, articles, edges, direct)


def read_all_sources(inputs_dir):
    require(inputs_dir.is_dir(), f'入力ディレクトリなし: {inputs_dir}')
    sources = []
    for spec in SERIES_CATALOG:
        path = inputs_dir / spec.filename
        require(path.is_file(), f'入力RDFなし: {path}')
        sources.append(read_series_rdf(path, spec))
    return sources


def normalize_case(value):
    """Normalize only the analysis copy, preserving all source fields."""
    return ' '.join(value.translate(str.maketrans('０１２３４５６７８９．／', '0123456789./')).split())


def is_case_candidate(value):
    value = normalize_case(value)
    return bool(DATE_PATTERN.search(value) or (DATE_LIKE.search(value) and CASE_CUE.search(value)))


def book_suffix(title):
    if ' (' in title and title.endswith(')'):
        return title.rsplit(' (', 1)[1][:-1].split(' ; ', 1)[0]
    return ''


def _clean_heading(series, heading):
    if series == '最高裁判所判例解説（法曹時報）':
        heading = HOSO_HEAD_CORNER.sub('', heading)
    elif series == '最高裁時の判例（ジュリスト）':
        heading = JURIST_HEAD_STRIP.sub('', heading)
        heading = JURIST_TAIL_DIV.sub('', heading)
    return heading.strip()


def _extract_hoso_fallback(work):
    m_lent = HOSO_HEAD_LENTICULAR.match(work)
    if m_lent and is_case_candidate(m_lent.group(1)):
        return m_lent.group(1).strip(), work[m_lent.end():].strip()
    m_pre = HOSO_PREFIX_CIT.match(work)
    if m_pre:
        return m_pre.group(1).strip(), work[m_pre.end():].strip()
    pm = [m for m in re.finditer(r'\(([^()]+)\)', work) if is_case_candidate(m.group(1))]
    if pm:
        m = pm[-1]
        return m.group(1).strip(), (work[:m.start()] + work[m.end():]).strip()
    m_open = re.search(r'\(([^()]+)$', work)
    if m_open and is_case_candidate(m_open.group(1)):
        return m_open.group(1).strip(), work[:m_open.start()].strip()
    return '', work


def _extract_jurist_fallback(work):
    dash_matches = [m for m in JURIST_MULTI_DASH_CIT.finditer(work) if is_case_candidate(m.group(1))]
    if len(dash_matches) > 1:
        cit = ' / '.join(m.group(1).strip() for m in dash_matches)
        pieces, prev = [], 0
        for m in dash_matches:
            pieces.append(work[prev:m.start()])
            prev = m.end()
        pieces.append(work[prev:])
        return cit, ''.join(pieces)
    if '--' in work:
        idx = work.rfind('--')
        tail = work[idx + 2:].strip()
        if tail.startswith('(') and tail.endswith(')') and tail.count('(') == 1 and is_case_candidate(tail[1:-1]):
            return tail[1:-1].strip(), work[:idx]
        if re.match(r'^(?:最高裁|最|\(1事件\))', tail) and is_case_candidate(tail):
            return tail, work[:idx]
    m_col = JURIST_COLON_CIT.search(work)
    if m_col:
        return m_col.group(1).strip(), work[:m_col.start()]
    pm = [m for m in re.finditer(r'\(([^()]+)\)', work) if is_case_candidate(m.group(1))]
    if pm:
        m = pm[-1]
        return m.group(1).strip(), (work[:m.start()] + work[m.end():]).strip()
    m_tail = JURIST_TRAILING_CIT.search(work)
    if m_tail:
        return m_tail.group(1).strip(), work[:m_tail.start()]
    return '', work


def extract_citation_and_heading(series, title, book=''):
    """Extract citation string(s) and cleaned heading per SPEC 4.3."""
    work = title
    if series == '判例百選' and book and book_suffix(work) == book:
        work = work.rsplit(' (', 1)[0]
    elif series == '私法判例リマークス':
        m_rem = re.search(r'\s+\([^()]+\)$', work)
        if m_rem and not is_case_candidate(m_rem.group(0)):
            work = work[:m_rem.start()]
    elif series == '最高裁判所判例解説（法曹時報）':
        work = HOSO_TAIL_SERIES.sub('', work)

    br_matches = [m for m in BRACKETS.finditer(work) if is_case_candidate(m.group(1) or m.group(2))]
    if br_matches:
        cit = ' / '.join(m.group(1) or m.group(2) for m in br_matches)
        pieces, prev = [], 0
        for m in br_matches:
            pieces.append(work[prev:m.start()])
            prev = m.end()
        pieces.append(work[prev:])
        return cit, _clean_heading(series, ''.join(pieces))

    if series == '新・判例解説Watch':
        m_par = re.search(r'\(([^()]+)\)\s*$', work)
        if m_par and is_case_candidate(m_par.group(1)):
            return m_par.group(1).strip(), work[:m_par.start()].strip()
        return '', work.strip()
    if series == '最高裁判所判例解説（法曹時報）':
        cit, hd = _extract_hoso_fallback(work)
        return cit, _clean_heading(series, hd)
    if series == '最高裁時の判例（ジュリスト）':
        cit, hd = _extract_jurist_fallback(work)
        return cit, _clean_heading(series, hd)
    return '', work.strip()


def normalize_court_name(name):
    """Normalize recognized court names to formal names per SPEC 4.4."""
    if name in ('最高裁', '最高裁判所'):
        return '最高裁判所'
    if name in ('知財高裁', '知的財産高裁', '知的財産高等裁判所'):
        return '知的財産高等裁判所'
    if name == '大審院':
        return '大審院'
    for short, full in (('地裁', '地方裁判所'), ('高裁', '高等裁判所'), ('家裁', '家庭裁判所'), ('簡裁', '簡易裁判所')):
        if short in name:
            name = name.replace(short, full, 1)
    return name


def normalize_agency_name(name):
    """Normalize recognized non-court authority names to formal names per SPEC 4.4."""
    if name == '公取委':
        return '公正取引委員会'
    if name == '裁判官弾劾裁':
        return '裁判官弾劾裁判所'
    return name


def _split_prefix_kind(info):
    """Unconditionally split leading 'non-whitespace/' prefix per SPEC 4.4."""
    m_pref = re.match(r'^([^/\s]+)/(.+)$', info)
    if not m_pref:
        return None, False, info
    left, right = m_pref.group(1), m_pref.group(2).strip()
    if left in KINDS:
        return left, False, right
    return None, True, right


def _extract_date_fields(match):
    era = match['era']
    if era in ERA_SHORT:
        era = ERA_SHORT[era]
    era_year = (1 if match['era_year'] == '元' else int(match['era_year'])) if era else None
    year = ERA_BASE[era] + era_year if era else int(match['gregorian'])
    month = int(match['word_month'] or match['dot_month'] or match['mdot_month'])
    day = int(match['word_day'] or match['dot_day'] or match['mdot_day'])
    return era, era_year, year, month, day


def _classify_head(head, default_court):
    """Classify authority head into (court, agency, bench, implied_kind, warning)."""
    bench = head_kind = None
    for k in KINDS_BY_LEN:
        if head.endswith(k) and len(head) > len(k):
            rem = head[:-len(k)].strip()
            if COURT_PATTERN.fullmatch(rem) or AGENCY_PATTERN.fullmatch(rem) or re.search(BENCH_PAT + '$', rem):
                head_kind, head = k, rem
                break

    m_hb = re.search(BENCH_PAT + '$', head)
    if m_hb:
        bench = BENCH_NORM[m_hb.group(1)]
        head = head[:m_hb.start()].strip() or '最高裁'

    m_ss = SUPREME_SHORT.fullmatch(head) if head else None
    if m_ss and (m_ss['bench_s'] or head.startswith('最')):
        court = '最高裁判所'
        if m_ss['bench_s']:
            bench = BENCH_MAP[m_ss['bench_s']]
        return court, None, bench, ('判決' if m_ss['kind'] == '判' else '決定'), None
    if not head:
        if default_court:
            return normalize_court_name(default_court), None, bench, head_kind, None
        return None, None, bench, head_kind, '機関名なし'
    if AGENCY_PATTERN.fullmatch(head):
        return None, normalize_agency_name(head), None, head_kind, '裁判所以外の機関'
    m_cs = COURT_SHORT.fullmatch(head)
    if m_cs:
        court = normalize_court_name(m_cs['place'] + m_cs['level'] + '裁')
        return court, None, None, ('判決' if m_cs['kind'] == '判' else '決定'), None
    if COURT_PATTERN.fullmatch(head):
        return normalize_court_name(head), None, bench, head_kind, None
    return None, None, bench, head_kind, '機関名未判定'


def _parse_tail_bench_and_kind(court, bench, tail, default_bench):
    """Extract bench/division/kind from post-date tail per SPEC 4.4."""
    tail_kind = None
    if court == '最高裁判所':
        m_ss = SUPREME_SHORT.fullmatch(tail)
        if m_ss and (m_ss['bench_s'] or tail.startswith('最')):
            if not bench and m_ss['bench_s']:
                bench = BENCH_MAP[m_ss['bench_s']]
            tail_kind = '判決' if m_ss['kind'] == '判' else '決定'
            tail = ''
        elif not bench:
            m_tb = re.match('^' + BENCH_PAT, tail)
            if m_tb:
                bench = BENCH_NORM[m_tb.group(1)]
                tail = tail[m_tb.end():].lstrip()
                if tail in ('判', '決'):
                    tail_kind = '判決' if tail == '判' else '決定'
                    tail = ''
        if not bench and default_bench:
            bench = default_bench

    tail = DIVISION.sub('', tail, count=1).lstrip()
    if tail and '(' not in tail:
        tail = tail.rstrip(')')
    tail = re.sub(r'\s+棄却$', '', tail).strip()
    return bench, tail_kind, tail


def date_warning(year, month, day, era, era_year):
    if era and era_year < 1:
        return '元号期間不正（原文維持）'
    if era == '明治' and year < 1873:
        return '暦法未検証（原文維持）'
    try:
        value = date(year, month, day)
    except ValueError:
        return '暦日不正（原文維持）'
    if era and (value < ERA_START[era] or (ERA_END[era] and value >= ERA_END[era])):
        return '元号期間不正（原文維持）'
    return None


def parse(info, default_court=None, default_bench=None):
    """Parse a single citation per SPEC 4.4; preserve source text."""
    if not info:
        return [None] * 9 + ['裁判情報なし']
    info = normalize_case(info)
    if ' / ' in info or len(DATE_LIKE.findall(info)) > 1:
        return [None] * 9 + ['複数裁判情報（原文参照）']
    info, corrected = ERA_TYPO.subn('平成', info)
    flags = ['元号補正（平和→平成）'] if corrected else []

    prefix_kind, prefix_unknown, info = _split_prefix_kind(info)
    matches = list(DATE_PATTERN.finditer(info))
    if len(matches) != 1:
        return [None] * 9 + ['書式未判定']

    match = matches[0]
    head = info[:match.start()].strip()
    tail = re.sub(r'^[,、\.]+', '', info[match.end():].strip()).strip()
    tail = re.sub(r'^[0-9]+\.(?=[一二三大123小])', '', tail)
    era, era_year, year, month, day = _extract_date_fields(match)

    if tail == '他' or tail.endswith(' 他'):
        tail = tail.removesuffix('他').rstrip()
        flags.append('他の裁判等あり（原文参照）')

    if not head and tail:
        m_ss_tail = SUPREME_SHORT.fullmatch(tail)
        if m_ss_tail and (m_ss_tail['bench_s'] or tail.startswith('最')):
            head, tail = tail, ''
        else:
            m_tc = COURT_PATTERN.match(tail)
            if m_tc:
                head, tail = m_tc.group(0), tail[m_tc.end():].strip()

    court, agency, bench, head_kind, warn = _classify_head(head, default_court)
    if warn:
        flags.append(warn)
    bench, tail_short_kind, tail = _parse_tail_bench_and_kind(court, bench, tail, default_bench)

    kinds_found = [k for k in (prefix_kind, head_kind, tail_short_kind) if k]
    kind = None
    if prefix_unknown:
        flags.append('種別未判定')
    elif tail:
        if tail in KINDS:
            kinds_found.append(tail)
        else:
            flags.append('種別未判定')
    if '種別未判定' not in flags:
        if len(set(kinds_found)) > 1:
            flags.append('裁判種別矛盾（原文参照）')
        elif kinds_found:
            kind = kinds_found[0]
        else:
            flags.append('種別なし')

    dw = date_warning(year, month, day, era, era_year)
    if dw:
        flags.append(dw)
    return [court, agency, era, era_year, year, month, day, bench, kind, '；'.join(flags) or '解析成功（警告なし）']


def single_issue(spec, parent):
    """Return (issue_int_or_None, publication_period, pub_title_or_None) for a single-issue parent."""
    m = spec.single_volume_re.fullmatch(parent.volume)
    if not m:
        return None
    series = spec.series
    if series == '判例百選':
        issue, y, mo = int(m[1]), m[2], int(m[3])
        return (issue, f'{y}-{mo:02}', None) if 1 <= mo <= 12 else None
    if series == '新・判例解説Watch':
        issue, y, mo = int(m[1]), m[2], int(m[3])
        return (issue, f'{y}-{mo:02}', f'新・判例解説Watch {issue}巻') if 1 <= mo <= 12 else None
    if series == '私法判例リマークス':
        issue, y, half = int(m[1]), m[2], m[3]
        return (issue, f'{y}-{half}', f'私法判例リマークス {issue}号')
    if series == '最高裁判所判例解説（法曹時報）':
        vol, no, y, mo = int(m[1]), int(m[2]), m[3], int(m[4])
        return (None, f'{y}-{mo:02}', f'法曹時報 {vol}巻{no}号') if 1 <= mo <= 12 else None
    if series == '最高裁時の判例（ジュリスト）':
        issue = int(m[1] or m[4])
        y = m[2] or m[5]
        mo = int(m[3] or m[6] or m[7])
        return (issue, f'{y}-{mo:02}', f'ジュリスト {issue}号') if 1 <= mo <= 12 else None
    return None


def hoso_bound_fallback(parents, linked_keys, comment):
    """Conditional bound-volume fallback for Hoso Jiho per SPEC 4.2."""
    bounds = [(pk, HOSO_BOUND_VOLUME.fullmatch(parents[pk].volume)) for pk in linked_keys]
    bounds = [(pk, m) for pk, m in bounds if m is not None]
    if len(bounds) != 1:
        return None
    pk, bm = bounds[0]
    cm = HOSO_COMMENT_FULL.fullmatch(comment)
    if not cm:
        return None
    bv, bn1, bn2, by, bm1, bm2 = map(int, bm.groups())
    cv, cn, cy, cmo = map(int, cm.groups())
    if cv == bv and bn1 <= cn <= bn2 and cy == by and bm1 <= cmo <= bm2 and 1 <= cmo <= 12:
        return pk, cv, cn, f'{cy:04d}-{cmo:02d}', f'法曹時報 {cv}巻{cn}号'
    return None


def comment_coordinates(series, comment):
    if series == '判例百選':
        nums = {int(a or b) for a, b in re.findall(r'通号\s*([0-9]+)(?=\s*(?:ママ)?\))|=\s*([0-9]+)(?=\s*:|\s*$)', comment)}
        m = re.search(r'([0-9]{4})\.([0-9]{1,2})(?:\.[0-9]{1,2})?$', comment)
        return nums, (f'{m[1]}-{int(m[2]):02}' if m and 1 <= int(m[2]) <= 12 else '')
    if series == '新・判例解説Watch':
        m = re.fullmatch(r'([0-9]+):([0-9]{4})\.([0-9]{1,2})', comment)
        return ({int(m[1])}, f'{m[2]}-{int(m[3]):02}') if m and 1 <= int(m[3]) <= 12 else (set(), '')
    if series == '私法判例リマークス':
        m = re.fullmatch(r'\(([0-9]+)\):([0-9]{4})\.(上|下)', comment)
        return ({int(m[1])}, f'{m[2]}-{m[3]}') if m else (set(), '')
    if series == '最高裁判所判例解説（法曹時報）':
        m = re.search(r'([0-9]{4})\.([0-9]{1,2})(?:\.[0-9]{1,2})?$', comment)
        return set(), (f'{m[1]}-{int(m[2]):02}' if m and 1 <= int(m[2]) <= 12 else '')
    if series == '最高裁時の判例（ジュリスト）':
        mn = re.match(r'^\((?:通号\s*)?([0-9]+)\)', comment)
        mp = re.search(r'([0-9]{4})\.([0-9]{1,2})(?:\.[0-9]{1,2}(?:-[0-9]{1,2})?)?(?:\s*#.*)?$', comment)
        return ({int(mn[1])} if mn else set()), (f'{mp[1]}-{int(mp[2]):02}' if mp and 1 <= int(mp[2]) <= 12 else '')
    return set(), ''


def hyakusen_book_name(articles, citations):
    titles = [article.title for article in articles]
    suffixes = [book_suffix(title) for title in titles]
    if len(articles) == 1 and not citations[articles[0].key]:
        return titles[0], '単一記事ラベル（書名候補）'
    found = set(filter(None, suffixes))
    if len(found) == 1:
        name = next(iter(found))
        if all(suffix == name for suffix in suffixes) or name in titles:
            return name, '記事ラベル末尾の書名表記'
    return '', '書名未確定（記事一覧参照）'


def period_sort_key(period):
    m = re.fullmatch(r'([0-9]{4})-([0-9]{2})', period)
    if m:
        return (int(m[1]), 0, int(m[2]), period)
    m = re.fullmatch(r'([0-9]{4})-(上|下)', period)
    if m:
        return (int(m[1]), 1, 1 if m[2] == '上' else 2, period)
    return (0, 0, 0, period)


def _group_series_articles(source, by_article, citations):
    """Group articles by single-issue parent, conditional bound fallback, or raw comment."""
    spec = source.spec
    series = spec.series
    groups = defaultdict(list)
    group_meta = {}
    warnings = []
    for key, article in source.articles.items():
        singles = [pk for pk in by_article[key] if single_issue(spec, source.parents[pk]) is not None]
        parent = singles[0] if len(singles) == 1 else None
        bound_info = None
        warning = None
        if parent:
            p_issue, p_period, _ = single_issue(spec, source.parents[parent])
            c_nums, c_period = comment_coordinates(series, article.comment)
            if (p_issue is not None and c_nums and c_nums != {p_issue}) or (c_period and c_period != p_period):
                warning = f'巻号・刊行時期不一致（原文参照）: {series}/{article.comment} / {source.parents[parent].volume}'
                parent = None
        elif len(singles) == 0 and series == '最高裁判所判例解説（法曹時報）':
            bound_info = hoso_bound_fallback(source.parents, by_article[key], article.comment)

        if citations[key]:
            require(warning is None, f'{series}/{key}: {warning}')
            require(
                parent is not None or bound_info is not None,
                f'主シート対象の親書誌が一意でない: {series}/{key}; 候補={singles}',
            )
        if warning and warning not in warnings:
            warnings.append(warning)

        if parent is not None:
            group = ('parent', parent)
            group_meta[group] = ('single', parent, None)
        elif bound_info is not None:
            bpk, bv, bn, bper, btitle = bound_info
            group = ('bound', bpk, bv, bn)
            group_meta[group] = ('bound', bpk, (bper, btitle))
        else:
            group = ('comment', article.comment)
            group_meta[group] = ('comment', None, None)
        groups[group].append(article)
    return groups, group_meta, warnings


def _resolve_group_metadata(source, by_article, citations, groups, group_meta, warnings):
    spec = source.spec
    series = spec.series
    group_info = {}
    display_keys = {}
    for group, articles in groups.items():
        comment = articles[0].comment
        require(
            comment not in display_keys or display_keys[comment] == group,
            f'異なる巻号の表示キー衝突: {series}/{comment}',
        )
        display_keys[comment] = group
        parent_keys = sorted({pk for article in articles for pk in by_article[article.key]})
        mode, parent, extra = group_meta[group]
        c_nums, period = comment_coordinates(series, comment)
        basis = '記事の巻号表記' if c_nums else ''
        if not c_nums:
            p_nums = {
                single_issue(spec, source.parents[pk])[0]
                for pk in parent_keys
                if single_issue(spec, source.parents[pk]) is not None
                and single_issue(spec, source.parents[pk])[0] is not None
            }
            if len(p_nums) == 1:
                c_nums, basis = p_nums, '親書誌の単一号表記'
        number = next(iter(c_nums)) if len(c_nums) == 1 else None
        if number is None:
            basis = '通号なし' if series == '最高裁判所判例解説（法曹時報）' else '未確定'

        parent_title = None
        if mode == 'single' and parent is not None:
            p_issue, p_period, parent_title = single_issue(spec, source.parents[parent])
            if number is None and p_issue is not None:
                number, basis = p_issue, '親書誌の単一号表記'
            period = period or p_period
        elif mode == 'bound' and extra is not None:
            period, parent_title = extra
            basis = '通号なし（合冊フォールバック）'

        if any(w.startswith(f'巻号・刊行時期不一致（原文参照）: {series}/{comment} / ') for w in warnings):
            basis += '；巻号・刊行時期不一致（原文参照）'

        if series == '判例百選':
            pub_title, name_basis = hyakusen_book_name(articles, citations)
        elif mode == 'bound' and parent_title:
            pub_title, name_basis = parent_title, '合冊親書誌＋記事コメントの巻号'
        elif parent_title:
            pub_title, name_basis = parent_title, '親書誌の刊行物名・巻号'
        else:
            pub_title, name_basis = '', '書名未確定（記事一覧参照）'

        group_info[group] = (comment, number, period, pub_title, name_basis, basis, parent_keys, parent)
    return group_info


def build_series_master(source):
    """Resolve issue identity from actual parent links for one series, then build rows."""
    series = source.spec.series
    ctype = source.spec.commentary_type
    by_article = defaultdict(set)
    for _, parent_key, _, article_key, _ in source.edges:
        by_article[article_key].add(parent_key)

    citations = {key: extract_citation_and_heading(series, art.title)[0] for key, art in source.articles.items()}
    groups, group_meta, warnings = _group_series_articles(source, by_article, citations)
    group_info = _resolve_group_metadata(source, by_article, citations, groups, group_meta, warnings)

    books, all_articles, main = [], [], []
    default_court = '最高裁判所' if ctype == '調査官解説' else None
    sorted_groups = sorted(
        groups,
        key=lambda g: (period_sort_key(group_info[g][2]), group_info[g][1] or 0, group_info[g][0]),
    )
    for group in sorted_groups:
        comment, number, period, pub_title, name_basis, basis, parent_keys, parent = group_info[group]
        articles = groups[group]
        hyakusen_mark = (
            '百選'
            if series == '判例百選' and ('百選' in pub_title or any('百選' in a.title for a in articles))
            else ''
        )
        books.append([
            series, comment, number, period, pub_title, name_basis,
            len(articles), basis, hyakusen_mark, '; '.join(parent_keys),
        ])
        for article in articles:
            info, heading = extract_citation_and_heading(
                series, article.title, pub_title if series == '判例百選' else '',
            )
            all_articles.append([series, comment, number, period, pub_title, article.title, info, article.url])
            if info:
                require(parent in source.parents, f'親書誌URL欠落: {series}/{article.key}')
                default_bench = (
                    '大法廷'
                    if (series == '最高裁時の判例（ジュリスト）' and JURIST_DAIBENCH.match(article.title))
                    else None
                )
                main.append([
                    series, ctype, comment, number, period, pub_title,
                    article.title, heading, info,
                    *parse(info, default_court=default_court, default_bench=default_bench),
                    source.parents[parent].url, article.url,
                ])

    require(
        len(all_articles) == len(source.articles) and len({row[-1] for row in all_articles}) == len(all_articles),
        f'全記事の件数・重複不一致: {series}',
    )
    require(sum(row[6] for row in books) == len(all_articles), f'号別集計不一致: {series}')
    require(
        {row[-1] for row in main} == {source.articles[k].url for k, info in citations.items() if info},
        f'主シート対象不一致: {series}',
    )
    require(all(len(row) == len(MAIN_HEADER) and row[-2] and row[-1] for row in main), f'主シート列構成又はURL不正: {series}')
    return Master(books, all_articles, main, warnings)


def build_master(sources):
    books, articles, main, warnings = [], [], [], []
    for source in sources:
        sub = build_series_master(source)
        books.extend(sub.books)
        articles.extend(sub.articles)
        main.extend(sub.main)
        warnings.extend(sub.reference_warnings)
    return Master(books, articles, main, warnings)


def check_output(inputs_dir, output):
    require(inputs_dir.resolve() != output.resolve(), '出力先が入力ディレクトリと同一')
    require(not output.exists() and not output.is_symlink(), f'既存出力先は上書きしない: {output}')
    require(output.parent.is_dir(), f'出力ディレクトリなし: {output.parent}')


def workbook_tables(sources, master):
    """Define the six sheets of the intermediate workbook per SPEC 4.5."""
    parents_rows = [
        p.row()
        for source in sources
        for p in sorted(source.parents.values(), key=lambda p: (p.issued, p.title, p.key))
    ]
    edges_rows = [
        [series, pk, pos, source.articles[ak].url, comment]
        for source in sources
        for series, pk, pos, ak, comment in source.edges
    ]
    direct_rows = [row for source in sources for row in source.direct]
    return [
        (
            MAIN_SHEET, MAIN_HEADER, master.main,
            [28, 12, 26, 9, 12, 38, 72, 48, 42, 24, 26, 12, 12, 10, 8, 8, 16, 23, 30, 55, 55],
            'MainContents',
        ),
        (
            '参考_書籍・号一覧',
            ['シリーズ名', '巻号表記（原文・キー）', '通号', '刊行時期', '掲載誌・書籍名', '書名の根拠', '記事参照数', '通号の根拠', '百選表記あり', '親書誌キー'],
            master.books, [28, 28, 9, 12, 44, 28, 12, 28, 14, 55], 'Issues',
        ),
        (
            '参考_目次・記事一覧',
            ['シリーズ名', '巻号表記（原文・キー）', '通号', '刊行時期', '掲載誌・書籍名', 'NDL目次（原文）', '目次（裁判等情報）', 'NDLサーチ雑誌記事索引URL'],
            master.articles, [28, 26, 9, 12, 40, 85, 48, 63], 'Articles',
        ),
        (
            '参考_親書誌一覧',
            ['シリーズ名', 'NDL親書誌キー', '書誌タイトル（原文）', '巻号（原文）', '刊行年（原文）', '記事参照数', '直接目次数', 'NDL親書誌URL', '権利表示URL（親書誌）'],
            parents_rows, [28, 43, 60, 44, 14, 12, 12, 73, 48], 'Parents',
        ),
        (
            '参考_親書誌と記事の対応',
            ['シリーズ名', 'NDL親書誌キー', '原本内の参照順', 'NDLサーチ雑誌記事索引URL', '巻号表記（原文・キー）'],
            edges_rows, [28, 43, 18, 63, 30], 'References',
        ),
        (
            '参考_直接目次',
            ['シリーズ名', 'NDL親書誌キー', '書誌タイトル（原文）', '原本内の順番', '目次タイトル（原文）', 'NDL親書誌URL'],
            direct_rows, [28, 43, 32, 18, 85, 73], 'DirectContents',
        ),
    ]


def write_tables(path, tables):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, header, rows, widths, table_name in tables:
        sheet = workbook.create_sheet(name)
        sheet.sheet_view.showGridLines = False
        for row_index, values in enumerate([header] + rows, 1):
            require(len(values) == len(header), f'Excel列数: {name}/{row_index}')
            for column_index, value in enumerate(values, 1):
                cell = sheet.cell(row_index, column_index, value if value != '' else None)
                if isinstance(value, str) and value:
                    cell.data_type = 's'
                    require(cell.value == value, f'Excel文字列: {name}/{row_index}/{column_index}')
                if row_index == 1:
                    cell.fill = PatternFill('solid', fgColor='21465A')
                    cell.font = Font(bold=True, color='FFFFFF')
                    cell.alignment = Alignment(vertical='center', wrap_text=True)
            sheet.row_dimensions[row_index].height = 30 if row_index == 1 else 20
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.freeze_panes = 'A2'
        if table_name and rows:
            table = Table(displayName=table_name, ref=sheet.dimensions)
            table.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
            sheet.add_table(table)
    workbook.save(path)
    workbook.close()
    verify_cells(path, tables)


def write_excel(output, sources, master):
    tables = workbook_tables(sources, master)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        temp = Path(temporary) / 'workbook.xlsx'
        write_tables(temp, tables)
        with zipfile.ZipFile(temp) as archive:
            require(archive.testzip() is None, 'Excel ZIP破損')
        os.link(temp, output)


def verify_cells(path, tables):
    from openpyxl import load_workbook
    workbook = load_workbook(path, read_only=True, data_only=False)
    try:
        require(workbook.sheetnames == [t[0] for t in tables], 'intermediate sheet names')
        for name, header, rows, _, _ in tables:
            sheet = workbook[name]
            sheet.reset_dimensions()
            actual = [tuple(row) + (None,) * (len(header) - len(row)) for row in sheet.values]
            expected = [tuple(None if v == '' else v for v in row) for row in [header] + rows]
            require(actual == expected, f'intermediate cells: {name}')
            require(
                all(cell.data_type not in {'f', 'e'} for row in sheet for cell in row),
                f'intermediate formula/error: {name}',
            )
    finally:
        workbook.close()


def build(inputs_dir, output):
    check_output(inputs_dir, output)
    sources = read_all_sources(inputs_dir)
    master = build_master(sources)
    write_excel(output, sources, master)
    total_parents = sum(len(s.parents) for s in sources)
    total_edges = sum(len(s.edges) for s in sources)
    total_direct = sum(len(s.direct) for s in sources)
    print(
        f'親書誌={total_parents} 参照={total_edges} 記事={len(master.articles)} '
        f'巻号={len(master.books)} 直接目次={total_direct} 主={len(master.main)} '
        f'参考警告={len(master.reference_warnings)}'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, default=Path('inputs'), help='directory containing the 5 .rdf.gz files')
    parser.add_argument('output', type=Path, help='output intermediate Excel path')
    args = parser.parse_args()
    build(args.inputs, args.output)
