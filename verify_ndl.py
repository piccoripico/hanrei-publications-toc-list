"""Independent 5-series NDL .rdf.gz / XLSX source verification, with zero builder imports."""
import argparse
from collections import defaultdict
from datetime import date
import io
from pathlib import Path, PurePosixPath
import posixpath
import re
import struct
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import xml.sax
from xml.sax.handler import ContentHandler, feature_namespaces
import zipfile
import zlib

from openpyxl.styles.numbers import BUILTIN_FORMATS, is_date_format, is_timedelta_format

D = 'http://purl.org/dc/terms/'
N = 'http://ndl.go.jp/dcndl/terms/'
R = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#'
S = 'http://www.w3.org/2000/01/rdf-schema#'
GZIP_HDR = bytes.fromhex('1f8b08000000000002ff')

SERIES_DEFS = (
    ('ndl-hyakusen.rdf.gz', '判例百選', '判例評釈', None),
    ('ndl-watch.rdf.gz', '新・判例解説Watch', '判例評釈', None),
    ('ndl-remarks.rdf.gz', '私法判例リマークス', '判例評釈', None),
    ('ndl-hoso-jiho.rdf.gz', '最高裁判所判例解説（法曹時報）', '調査官解説', '000000021780'),
    ('ndl-jurist.rdf.gz', '最高裁時の判例（ジュリスト）', '調査官解説', '000000011053'),
)

NS = {
    'm': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'p': 'http://schemas.openxmlformats.org/package/2006/relationships',
}
NAMES = [
    '判例解説刊行物目次リスト',
    '参考_書籍・号一覧',
    '参考_目次・記事一覧',
    '参考_親書誌一覧',
    '参考_親書誌と記事の対応',
    '参考_直接目次',
]
HEADERS = {
    '判例解説刊行物目次リスト': (
        'シリーズ名|解説種別|巻号表記（原文・キー）|通号|刊行時期|掲載誌・書籍名|'
        'NDL目次（原文）|目次（見出し）|目次（裁判等情報）|裁判所|機関（裁判所以外）|'
        '年（和暦1）|年（和暦2）|年（西暦）|月|日|法廷（最高裁）|裁判等種別|裁判等情報の解析結果|'
        'NDLサーチ書誌URL|NDLサーチ雑誌記事索引URL'
    ),
    '参考_書籍・号一覧': 'シリーズ名|巻号表記（原文・キー）|通号|刊行時期|掲載誌・書籍名|書名の根拠|記事参照数|通号の根拠|百選表記あり|親書誌キー',
    '参考_目次・記事一覧': 'シリーズ名|巻号表記（原文・キー）|通号|刊行時期|掲載誌・書籍名|NDL目次（原文）|目次（裁判等情報）|NDLサーチ雑誌記事索引URL',
    '参考_親書誌一覧': 'シリーズ名|NDL親書誌キー|書誌タイトル（原文）|巻号（原文）|刊行年（原文）|記事参照数|直接目次数|NDL親書誌URL|権利表示URL（親書誌）',
    '参考_親書誌と記事の対応': 'シリーズ名|NDL親書誌キー|原本内の参照順|NDLサーチ雑誌記事索引URL|巻号表記（原文・キー）',
    '参考_直接目次': 'シリーズ名|NDL親書誌キー|書誌タイトル（原文）|原本内の順番|目次タイトル（原文）|NDL親書誌URL',
}

ERA_OFFSETS = {'明治': 1867, '大正': 1911, '昭和': 1925, '平成': 1988, '令和': 2018}
ERA_ABBR = {'明': '明治', '大': '大正', '昭': '昭和', '平': '平成', '令': '令和'}
ERA_LIMITS = (date(1873, 1, 1), date(1912, 7, 30), date(1926, 12, 25), date(1989, 1, 8), date(2019, 5, 1))
DATE_WORD = r'\s*年\s*([0-9]+)\s*月\s*([0-9]+)\s*日'
DATE_DOT = (
    r'(?:\s*\.\.?\s*|\s*年\s*\.?\s*)([0-9]+)\s*\.\s*([0-9]+)'
    r'(?:日(?=\s*(?:判決|決定|審判|命令|裁決|審決|他|$)))?'
)
DATE_MDOT = r'\s*・\s*([0-9]+)\s*・\s*([0-9]+)(?![0-9・月])'
DATE_BODY = r'(?:' + DATE_WORD + r'|' + DATE_DOT + r'|' + DATE_MDOT + r')'
DATE = re.compile(
    r'(?:(明治|大正|昭和|平成|令和|明|大|昭|平|令)\s*(元|[0-9]+)(?:\s*\([0-9]{4}\))?'
    r'|(?<![0-9])([0-9]{4})(?:\s*\((?:明治|大正|昭和|平成|令和)\s*(?:元|[0-9]+)\))?)' + DATE_BODY
)
DATE_LIKE = re.compile(
    r'(?:元|[0-9]+)(?:\s*年\s*[0-9]+\s*月\s*[0-9]+\s*日'
    r'|(?:\s*\.\.?\s*|\s*年\s*\.?\s*)[0-9]+\s*\.\s*[0-9]+'
    r'|\s*・\s*[0-9]+\s*・\s*[0-9]+(?![0-9・月]))'
)
BRACKETS = re.compile(r'\[([^\[\]】]+)[\]】]|［([^［］]+)］')
CUES = (
    '裁', '審院', '判決', '決定', '最判', '最決', '地判', '地決', '高判', '高決', '家判', '家決',
    '簡判', '簡決', '審決', '審判', '委員', '公取委', '庁', '命令', '裁決', '勧告',
    '小法廷', '大法廷', '1小判', '2小判', '3小判', '1小決', '2小決', '3小決',
    '一小判', '二小判', '三小判', '一小決', '二小決', '三小決', '大判', '大決', '小判', '小決',
)
BENCH_TABLE = {
    '大法廷': '大法廷',
    '第一小法廷': '第一小法廷', '第二小法廷': '第二小法廷', '第三小法廷': '第三小法廷',
    '第1小法廷': '第一小法廷', '第2小法廷': '第二小法廷', '第3小法廷': '第三小法廷',
    '一小法廷': '第一小法廷', '二小法廷': '第二小法廷', '三小法廷': '第三小法廷',
    '1小法廷': '第一小法廷', '2小法廷': '第二小法廷', '3小法廷': '第三小法廷',
}
BENCH_TOKENS = tuple(sorted(BENCH_TABLE, key=len, reverse=True))
SUP_SHORT_MAP = {
    '大': '大法廷', '一小': '第一小法廷', '二小': '第二小法廷', '三小': '第三小法廷',
    '1小': '第一小法廷', '2小': '第二小法廷', '3小': '第三小法廷', '小': None,
}
SUP_SHORT_RE = re.compile(r'^(?:最高裁(?:判所)?|最)?(大|一小|二小|三小|1小|2小|3小|小)?([判決])$')
DECISION_TYPES = frozenset((
    '判決', '決定', '中間判決', '命令', '審判', '和解', '判定',
    '裁決', '勧告審決', '審判審決', '排除措置命令', '排除措置命令・課徴金納付命令',
    '同意審決', '勧告', '確約認定', '審決', '課徴金納付命令',
    '責任裁定', '審査結果', '事前相談', '確約計画の認定', '事件審査',
))
DECISION_TYPES_BY_LEN = tuple(sorted(DECISION_TYPES, key=len, reverse=True))

HOSO_TAIL_PAREN_RE = re.compile(
    r'\((?:最高裁(?:判所)?|最[一二三大123]?小?[判決]|(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)\.[0-9]+\.[0-9]+[^()]*最高裁)[^()]*(?:\))?\s*$'
)
HOSO_HEAD_LENT_RE = re.compile(r'^【(最高裁(?:判決|決定)[^】]+)】')
HOSO_HEAD_RE = re.compile(
    r'^(?:(?:最高|最髙)裁判所判例解説(?:\s*[:：]\s*[^関係]+?(?=(?:民事|刑事)関係)|\([^()]*\)|[^\s]*)\s*'
    r'|最高裁判例解説\s*)?(?:(?:民事|刑事)関係(?:\([0-9]+\))?\s*)?'
)
HOSO_BOUND_RE = re.compile(
    r'([0-9]+)\(([0-9]+)\)-\1\(([0-9]+)\)\s*([0-9]{4})([0-9]{2})00-\4([0-9]{2})00(?:\([^)]*\))?'
)
HOSO_CM_RE = re.compile(r'^([0-9]+)\(([0-9]+)\)[\s:]+([0-9]{4})\.([0-9]{1,2})(?:\.[0-9]{1,2})?$')
JURIST_HEAD_RE = re.compile(r'^(?:<時の判例>|(?:最高裁(?:\s*大法廷)?\s*)?時の判例)(?:--|\s+)(?:(?:民事|刑事)\s+)?')
JURIST_COLON_RE = re.compile(
    r'\s*:\s*(最高裁(?:判所)?(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)年[0-9]+月[0-9]+日'
    r'(?:大法廷|第[一二三123]小法廷)?(?:判決|決定))(?:\s+.*)?$'
)
JURIST_MULTI_DASH_RE = re.compile(
    r'--((?:最高裁(?:判所)?|最(?:大|[一二三123]小)?[判決])[^,\s]*(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)\.[0-9]+\.[0-9]+[^,\s]*)'
)


class VerificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise VerificationError(message)


def unpack_gzip(path):
    blob = path.read_bytes()
    require(len(blob) >= 18 and blob[:10] == GZIP_HDR, f'gzip header: {path.name}')
    dec = zlib.decompressobj(-15)
    try:
        out = dec.decompress(blob[10:]) + dec.flush()
    except zlib.error as exc:
        raise VerificationError(f'gzip decode: {path.name}: {exc}') from exc
    require(dec.eof and len(dec.unused_data) == 8, f'gzip trailing bytes: {path.name}')
    crc_exp, sz_exp = struct.unpack('<II', dec.unused_data)
    require((zlib.crc32(out) & 0xFFFFFFFF) == crc_exp, f'gzip crc32: {path.name}')
    require((len(out) & 0xFFFFFFFF) == sz_exp, f'gzip isize: {path.name}')
    return out


def url_key(url):
    parts = urlsplit(url)
    require(
        parts.scheme == 'https' and parts.netloc == 'ndlsearch.ndl.go.jp'
        and re.fullmatch(r'/books/[^/]+', parts.path) and not parts.query,
        f'RDF URL: {url!r}',
    )
    return parts.path.rsplit('/', 1)[-1]


def norm_cit(value):
    return ' '.join(value.translate(str.maketrans('０１２３４５６７８９．／', '0123456789./')).split())


def corner_match(series, label):
    if series == '最高裁判所判例解説（法曹時報）':
        if '判例解説' in label or label.startswith(('民事関係', '刑事関係')) or HOSO_HEAD_LENT_RE.match(label):
            return True
        m_tail = HOSO_TAIL_PAREN_RE.search(label)
        return bool(m_tail and DATE.search(norm_cit(m_tail[0])))
    if series == '最高裁時の判例（ジュリスト）':
        return re.match(r'^(?:<時の判例>|時の判例|最高裁(?:\s*大法廷)?\s*時の判例)', label) is not None
    return True


class _RdfStreamHandler(ContentHandler):
    """Streaming SAX handler for concatenated DC-NDL RDF records (independent of ElementTree)."""

    def __init__(self, series, bib_filter):
        super().__init__()
        self.series = series
        self.bib_filter = bib_filter
        self.stack = []
        self.record_count = 0
        self.parents = {}
        self.articles = {}
        self.edges = []
        self.direct = []
        self._reset_record()

    def _reset_record(self):
        self.bib_count = 0
        self.admin_count = 0
        self.about_url = ''
        self.rights_url = ''
        self.has_title = False
        self.title_buf = []
        self.has_bib_id = False
        self.bib_id_buf = []
        self.has_issued = False
        self.issued_buf = []
        self.has_volume = False
        self.vol_buf = []
        self.refs = []
        self.contents = []
        self.active_buf = None

    def startElementNS(self, name, qname, attrs):
        depth = len(self.stack)
        self.stack.append(name)
        if depth == 0:
            require(name == (None, 'root'), f'RDF wrapper root: {self.series}')
            return
        if depth == 1:
            require(name == (R, 'RDF'), f'RDF root records: {self.series}')
            self.record_count += 1
            self._reset_record()
            return
        if depth == 2:
            if name == (N, 'BibResource'):
                self.bib_count += 1
            elif name == (N, 'BibAdminResource'):
                self.admin_count += 1
                self.about_url = attrs.get((R, 'about'), '')
            return
        parent = self.stack[-2]
        if depth == 3 and parent == (N, 'BibAdminResource'):
            if name == (N, 'rights') and not self.rights_url:
                self.rights_url = attrs.get((R, 'resource'), '')
            return
        if depth == 3 and parent == (N, 'BibResource'):
            if name == (D, 'title') and not self.has_title:
                self.has_title = True
                self.active_buf = self.title_buf
            elif name == (D, 'identifier') and not self.has_bib_id:
                self.has_bib_id = True
                self.active_buf = self.bib_id_buf
            elif name == (D, 'issued') and not self.has_issued:
                self.has_issued = True
                self.active_buf = self.issued_buf
            elif name == (D, 'hasPart'):
                self.refs.append((
                    attrs.get((R, 'resource'), ''),
                    attrs.get((S, 'comment'), ''),
                    attrs.get((S, 'label'), ''),
                ))
            return
        if depth == 5 and self.stack[2] == (N, 'BibResource'):
            if self.stack[3] == (N, 'volume') and self.stack[4] == (R, 'Description') and name == (R, 'value') and not self.has_volume:
                self.has_volume = True
                self.active_buf = self.vol_buf
            elif self.stack[3] == (D, 'tableOfContents') and self.stack[4] == (R, 'Description') and name == (D, 'title'):
                buf = []
                self.contents.append(buf)
                self.active_buf = buf

    def characters(self, content):
        if self.active_buf is not None:
            self.active_buf.append(content)

    def endElementNS(self, name, qname):
        depth = len(self.stack) - 1
        if self.active_buf is not None:
            if (depth == 3 and self.stack[2] == (N, 'BibResource') and name in ((D, 'title'), (D, 'identifier'), (D, 'issued'))) or (
                depth == 5 and name in ((R, 'value'), (D, 'title'))
            ):
                self.active_buf = None
        if depth == 1 and name == (R, 'RDF'):
            self._finalize_record()
        self.stack.pop()

    def _finalize_record(self):
        require(self.bib_count == 1 and self.admin_count == 1, f'RDF record cardinality: {self.series}')
        pk = url_key(self.about_url)
        title = ''.join(self.title_buf)
        require(bool(title.strip()), f'RDF parent title: {self.series}/{pk}')
        bib_id = ''.join(self.bib_id_buf)
        if self.bib_filter and bib_id != self.bib_filter:
            return
        require(pk not in self.parents, f'duplicate parent: {self.series}/{pk}')
        vol = ''.join(self.vol_buf)
        issued = ''.join(self.issued_buf)
        kept = 0
        for idx, (au, comment, label) in enumerate(self.refs, 1):
            ak = url_key(au)
            require(bool(comment.strip() and label.strip()), f'RDF article required: {self.series}/{pk}/{ak}')
            if not corner_match(self.series, label):
                continue
            kept += 1
            val = (comment, label, au)
            require(ak not in self.articles or self.articles[ak] == val, f'conflicting article: {self.series}/{ak}')
            self.articles[ak] = val
            self.edges.append([self.series, pk, idx, ak, comment])
        toc_items = [''.join(buf) for buf in self.contents]
        self.parents[pk] = [
            self.series, pk, title, vol, issued, kept, len(toc_items), self.about_url, self.rights_url,
        ]
        for idx, label in enumerate(toc_items, 1):
            self.direct.append([self.series, pk, title, idx, label, self.about_url])


def raw_series_data(path, series, bib_filter):
    raw_text = re.sub(r'<\?xml[^?]*\?>', '', unpack_gzip(path).decode('utf-8-sig'))
    handler = _RdfStreamHandler(series, bib_filter)
    parser = xml.sax.make_parser()
    parser.setFeature(feature_namespaces, True)
    parser.setContentHandler(handler)
    parser.parse(io.StringIO('<root>' + raw_text + '</root>'))
    require(handler.record_count > 0, f'RDF root records: {series}')
    return handler.parents, handler.articles, handler.edges, handler.direct


def col_letter(index):
    result = ''
    n = index + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def row_dict(values):
    return {col_letter(i): value for i, value in enumerate(values) if value is not None and value != ''}


def read_sheets(path):
    """Read actual XLSX cells/types directly from XML without formula evaluation."""
    with zipfile.ZipFile(path) as archive:
        require(archive.testzip() is None, 'ZIP CRC不一致')
        strings = ET.fromstring(archive.read('xl/sharedStrings.xml')) if 'xl/sharedStrings.xml' in archive.namelist() else []
        shared = [''.join(node.text or '' for node in item.findall('.//m:t', NS)) for item in strings]
        styles = ET.fromstring(archive.read('xl/styles.xml'))
        formats = dict(BUILTIN_FORMATS)
        formats.update({int(item.get('numFmtId')): item.get('formatCode') for item in styles.findall('m:numFmts/m:numFmt', NS)})
        date_styles = {
            i for i, style in enumerate(styles.findall('m:cellXfs/m:xf', NS))
            if is_date_format(formats.get(int(style.get('numFmtId', '0')), 'General'))
            or is_timedelta_format(formats.get(int(style.get('numFmtId', '0')), 'General'))
        }
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        relations = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
        targets = {relation.get('Id'): relation.get('Target') for relation in relations}
        sheets = {}
        for item in workbook.findall('m:sheets/m:sheet', NS):
            name = item.get('name')
            require(name not in sheets, f'シート名重複: {name}')
            target = targets[item.get('{' + NS['r'] + '}id')]
            member = target.lstrip('/') if target.startswith('/') else str(PurePosixPath('xl') / target)
            sheet = ET.fromstring(archive.read(member))
            sheets[name] = _read_worksheet_rows(sheet, name, shared, date_styles)
    return sheets


def _read_worksheet_rows(sheet, name, shared, date_styles):
    rows, expected_row = [], 1
    for element in sheet.findall('m:sheetData/m:row', NS):
        data, used = {}, set()
        for cell in element.findall('m:c', NS):
            ref = cell.get('r', '')
            match = re.fullmatch(r'([A-Z]+)([0-9]+)', ref)
            require(match is not None and match[2] == element.get('r'), f'セル位置不正: {name}/{ref}')
            col = match[1]
            require(col not in used, f'セル重複: {name}/{ref}')
            used.add(col)
            require(cell.find('m:f', NS) is None, f'数式混入: {name}/{ref}')
            value_node = cell.find('m:v', NS)
            value = value_node.text if value_node is not None else None
            cell_type = cell.get('t', 'n')
            require(cell_type != 'e', f'Excelエラー値: {name}/{ref}')
            if cell_type == 's' and value is not None:
                require(re.fullmatch(r'[0-9]+', value) and int(value) < len(shared), f'Excel shared string index: {name}/{ref}')
                value = shared[int(value)]
            elif cell_type == 'inlineStr':
                value = ''.join(t.text or '' for t in cell.findall('.//m:t', NS))
            elif cell_type == 'n' and value not in (None, ''):
                require(int(cell.get('s', '0')) not in date_styles, f'Excel date type: {name}/{ref}')
                require(re.fullmatch(r'-?[0-9]+(?:\.0+)?', value) is not None, f'非整数値: {name}/{ref}={value}')
                value = int(value.split('.')[0])
            elif cell_type not in ('s', 'str', 'inlineStr', 'n'):
                raise VerificationError(f'想定外セル型: {name}/{ref}/{cell_type}')
            if value not in (None, ''):
                data[col] = value
        if data:
            require(int(element.get('r')) == expected_row, f'行の欠落・順序不正: {name}/{element.get("r")}')
            rows.append(data)
            expected_row += 1
    return rows


def verify_layout(path, article_count):
    def related_part(archive, part, relation_id):
        parent = PurePosixPath(part).parent
        relation_path = str(parent / '_rels' / (PurePosixPath(part).name + '.rels'))
        relations = ET.fromstring(archive.read(relation_path))
        matches = [relation for relation in relations if relation.get('Id') == relation_id]
        require(len(matches) == 1 and matches[0].get('TargetMode') != 'External', f'参照不正: {part}/{relation_id}')
        target = matches[0].get('Target')
        require(bool(target), f'参照先なし: {part}/{relation_id}')
        return target.lstrip('/') if target.startswith('/') else posixpath.normpath(str(parent / target))

    with zipfile.ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        main = workbook.find('m:sheets/m:sheet', NS)
        require(main is not None and main.get('name') == NAMES[0] and main.get('state', 'visible') == 'visible', '主シートの表示不正')
        relation = '{' + NS['r'] + '}id'
        part = related_part(archive, 'xl/workbook.xml', main.get(relation))
        sheet = ET.fromstring(archive.read(part))
        pane = sheet.find('m:sheetViews/m:sheetView/m:pane', NS)
        require(
            pane is not None and pane.get('state') == 'frozen' and pane.get('ySplit') == '1' and pane.get('topLeftCell') == 'A2',
            '主シートのヘッダー固定不正',
        )
        if article_count:
            tables = sheet.findall('m:tableParts/m:tablePart', NS)
            require(len(tables) == 1, '主シートのテーブル数不正')
            table = ET.fromstring(archive.read(related_part(archive, part, tables[0].get(relation))))
            expected_range = f'A1:U{article_count + 1}'
            require(table.get('ref') == expected_range, f'主シートのテーブル範囲不正: {table.get("ref")} != {expected_range}')
            auto_filter = table.find('m:autoFilter', NS)
            require(auto_filter is not None and auto_filter.get('ref') == expected_range, '主シートのフィルター範囲不正')


def equal_rows(actual, expected, label):
    require(len(actual) == len(expected), f'{label}: 行数不一致 実={len(actual)} 期待={len(expected)}')
    for index, (left, right) in enumerate(zip(actual, expected), 2):
        if left != right:
            cols = sorted(k for k in set(left) | set(right) if left.get(k) != right.get(k))
            raise VerificationError(
                f'{label}: {index}行 {left.get("A")}/{left.get("C")} 列{cols} 不一致: '
                + repr([(c, left.get(c), right.get(c)) for c in cols])
            )


def is_cit_cand(value):
    t = norm_cit(value)
    return bool(DATE.search(t) or (DATE_LIKE.search(t) and any(c in t for c in CUES)))


def suffix_name(title):
    _, delim, ending = title.rpartition(' (')
    if delim and ending.endswith(')'):
        return ending[:-1].split(' ; ', 1)[0]
    return ''


def _clean_ind_heading(series, heading):
    if series == '最高裁判所判例解説（法曹時報）':
        heading = HOSO_HEAD_RE.sub('', heading)
    elif series == '最高裁時の判例（ジュリスト）':
        heading = JURIST_HEAD_RE.sub('', heading)
        heading = re.sub(r'\s*[:：]\s*(?:民事|刑事)\s*$', '', heading)
    return heading.strip()


def independent_extract(series, title, book=''):
    work = title
    if series == '判例百選' and book and suffix_name(work) == book:
        work = work.rpartition(' (')[0]
    elif series == '私法判例リマークス':
        m = re.search(r'\s+\([^()]+\)$', work)
        if m and not is_cit_cand(m.group(0)):
            work = work[:m.start()]
    elif series == '最高裁判所判例解説（法曹時報）':
        work = re.sub(r'\s*\((?:最高|最髙)裁判所判例解説(?:[^()]|\([^()]*\))*\)\s*$', '', work)

    br = [m for m in BRACKETS.finditer(work) if is_cit_cand(m[1] or m[2])]
    if br:
        cit = ' / '.join(m[1] or m[2] for m in br)
        out, pos = [], 0
        for m in br:
            out.append(work[pos:m.start()])
            pos = m.end()
        out.append(work[pos:])
        return cit, _clean_ind_heading(series, ''.join(out))

    if series == '新・判例解説Watch':
        m = re.search(r'\(([^()]+)\)\s*$', work)
        if m and is_cit_cand(m[1]):
            return m[1].strip(), work[:m.start()].strip()
        return '', work.strip()

    if series == '最高裁判所判例解説（法曹時報）':
        return _ind_extract_hoso(work)

    if series == '最高裁時の判例（ジュリスト）':
        return _ind_extract_jurist(work)

    return '', work.strip()


def _ind_extract_hoso(work):
    m_lt = HOSO_HEAD_LENT_RE.match(work)
    if m_lt and is_cit_cand(m_lt[1]):
        return m_lt[1].strip(), _clean_ind_heading('最高裁判所判例解説（法曹時報）', work[m_lt.end():])
    m_pre = re.match(
        HOSO_HEAD_RE.pattern
        + r'((?:最高裁(?:判所)?(?:判決|決定)\s*(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)\.[0-9]+\.[0-9]+'
        r'|(?:明治|大正|昭和|平成|令和)(?:元|[0-9]+)(?:\.|・|年)[0-9]+(?:\.|・)[0-9]+'
        r'[\s,、\.]*(?:[0-9]+\.)?(?:大法廷|第[一二三123]小法廷|大|[一二三123]?小)(?:判決|決定|判|決)))(?=\s|$)',
        work,
    )
    if m_pre:
        return m_pre[1].strip(), work[m_pre.end():].strip()
    pm = [m for m in re.finditer(r'\(([^()]+)\)', work) if is_cit_cand(m[1])]
    if pm:
        m = pm[-1]
        return m[1].strip(), _clean_ind_heading('最高裁判所判例解説（法曹時報）', work[:m.start()] + work[m.end():])
    m_op = re.search(r'\(([^()]+)$', work)
    if m_op and is_cit_cand(m_op[1]):
        return m_op[1].strip(), _clean_ind_heading('最高裁判所判例解説（法曹時報）', work[:m_op.start()])
    return '', _clean_ind_heading('最高裁判所判例解説（法曹時報）', work)


def _ind_extract_jurist(work):
    multi = [m for m in JURIST_MULTI_DASH_RE.finditer(work) if is_cit_cand(m[1])]
    if len(multi) > 1:
        cit = ' / '.join(m[1].strip() for m in multi)
        out, pos = [], 0
        for m in multi:
            out.append(work[pos:m.start()])
            pos = m.end()
        out.append(work[pos:])
        return cit, _clean_ind_heading('最高裁時の判例（ジュリスト）', ''.join(out))
    if '--' in work:
        idx = work.rfind('--')
        tail = work[idx + 2:].strip()
        if tail.startswith('(') and tail.endswith(')') and tail.count('(') == 1 and is_cit_cand(tail[1:-1]):
            return tail[1:-1].strip(), _clean_ind_heading('最高裁時の判例（ジュリスト）', work[:idx])
        if re.match(r'^(?:最高裁|最|\(1事件\))', tail) and is_cit_cand(tail):
            return tail, _clean_ind_heading('最高裁時の判例（ジュリスト）', work[:idx])
    m_col = JURIST_COLON_RE.search(work)
    if m_col:
        return m_col[1].strip(), _clean_ind_heading('最高裁時の判例（ジュリスト）', work[:m_col.start()])
    pm = [m for m in re.finditer(r'\(([^()]+)\)', work) if is_cit_cand(m[1])]
    if pm:
        m = pm[-1]
        return m[1].strip(), _clean_ind_heading('最高裁時の判例（ジュリスト）', work[:m.start()] + work[m.end():])
    m_tr = re.search(
        r'\s+((?:最高裁(?:判所)?|最(?:大|[一二三123]小)?[判決])[^\s]*\s*(?:判決|決定)?\s*'
        r'(?:明治|大正|昭和|平成|令和|明|大|昭|平|令)\s*(?:元|[0-9０-９]+)[.．][0-9０-９]+[.．][0-9０-９]+[^\s]*)$',
        work,
    )
    if m_tr:
        return m_tr[1].strip(), _clean_ind_heading('最高裁時の判例（ジュリスト）', work[:m_tr.start()])
    return '', _clean_ind_heading('最高裁時の判例（ジュリスト）', work)


def formal_court(name):
    if name in ('最高裁', '最高裁判所'):
        return '最高裁判所'
    if name in ('知財高裁', '知的財産高裁', '知的財産高等裁判所'):
        return '知的財産高等裁判所'
    if name == '大審院':
        return '大審院'
    return (
        name.replace('地裁', '地方裁判所', 1)
        .replace('高裁', '高等裁判所', 1)
        .replace('家裁', '家庭裁判所', 1)
        .replace('簡裁', '簡易裁判所', 1)
    )


def formal_agency(name):
    return {'公取委': '公正取引委員会', '裁判官弾劾裁': '裁判官弾劾裁判所'}.get(name, name)


def is_agency(name):
    return name in ('公取委', '裁判官弾劾裁', '裁判官弾劾裁判所') or any(
        name.endswith(s) and len(name) > len(s) for s in ('委員会', '委員', '庁', '審判所')
    )


def is_court(name):
    return name in ('最高裁', '最高裁判所', '大審院') or bool(
        re.fullmatch(r'\S+(?:高等裁判所|地方裁判所|家庭裁判所|簡易裁判所|[高地家簡]裁)(?:\S+支部)?', name)
    )


def _ind_classify_head(head, default_court):
    bench = head_kind = None
    for k in DECISION_TYPES_BY_LEN:
        if head.endswith(k) and len(head) > len(k):
            rem = head[:-len(k)].strip()
            if is_court(rem) or is_agency(rem) or any(rem.endswith(bt) for bt in BENCH_TOKENS):
                head_kind, head = k, rem
                break
    for bt in BENCH_TOKENS:
        if head.endswith(bt):
            bench = BENCH_TABLE[bt]
            head = head[:-len(bt)].strip() or '最高裁'
            break
    ms = SUP_SHORT_RE.fullmatch(head) if head else None
    if ms and (ms[1] or head.startswith('最')):
        if ms[1]:
            bench = SUP_SHORT_MAP[ms[1]]
        return '最高裁判所', None, bench, ('判決' if ms[2] == '判' else '決定'), None
    if not head:
        if default_court:
            return formal_court(default_court), None, bench, head_kind, None
        return None, None, bench, head_kind, '機関名なし'
    if is_agency(head):
        return None, formal_agency(head), None, head_kind, '裁判所以外の機関'
    if len(head) > 2 and not any(c.isspace() for c in head) and head[-2] in '高地家簡' and head[-1] in '判決':
        return formal_court(head[:-1] + '裁'), None, None, ('判決' if head[-1] == '判' else '決定'), None
    if is_court(head):
        return formal_court(head), None, bench, head_kind, None
    return None, None, bench, head_kind, '機関名未判定'


def _ind_parse_tail(court, bench, tail, default_bench):
    tail_short_kind = None
    if court == '最高裁判所':
        ms = SUP_SHORT_RE.fullmatch(tail)
        if ms and (ms[1] or tail.startswith('最')):
            if not bench and ms[1]:
                bench = SUP_SHORT_MAP[ms[1]]
            tail_short_kind = '判決' if ms[2] == '判' else '決定'
            tail = ''
        elif not bench:
            for bt in BENCH_TOKENS:
                if tail.startswith(bt):
                    bench = BENCH_TABLE[bt]
                    tail = tail[len(bt):].lstrip()
                    if tail in ('判', '決'):
                        tail_short_kind = '判決' if tail == '判' else '決定'
                        tail = ''
                    break
        if not bench and default_bench:
            bench = default_bench
    tail = re.sub(r'^(?:第[一二三四五六七八九十0-9]+(?:民事|刑事)部|民事刑事連合部|民事連合部|刑事連合部)', '', tail, count=1).lstrip()
    if tail and '(' not in tail:
        tail = tail.rstrip(')')
    tail = re.sub(r'\s+棄却$', '', tail).strip()
    return bench, tail_short_kind, tail


def _ind_calendar_flag(era, era_year, year, month, day):
    if era is not None and era_year < 1:
        return '元号期間不正（原文維持）'
    if era == '明治' and year < 1873:
        return '暦法未検証（原文維持）'
    try:
        actual = date(year, month, day)
    except ValueError:
        return '暦日不正（原文維持）'
    if era:
        idx = list(ERA_OFFSETS).index(era)
        if actual < ERA_LIMITS[idx] or (idx + 1 < len(ERA_LIMITS) and actual >= ERA_LIMITS[idx + 1]):
            return '元号期間不正（原文維持）'
    return None


def independent_parse(info, default_court=None, default_bench=None):
    if not info:
        return [None] * 9 + ['裁判情報なし']
    t = norm_cit(info)
    if ' / ' in t or sum(1 for _ in DATE_LIKE.finditer(t)) > 1:
        return [None] * 9 + ['複数裁判情報（原文参照）']
    corrected = re.sub(r'平和(?=\s*' + DATE_LIKE.pattern + ')', '平成', t)
    flags = ['元号補正（平和→平成）'] if corrected != t else []

    pref_kind, pref_unknown = None, False
    m_pref = re.match(r'^([^/\s]+)/(.+)$', corrected)
    if m_pref:
        left, corrected = m_pref[1], m_pref[2].strip()
        if left in DECISION_TYPES:
            pref_kind = left
        else:
            pref_unknown = True

    matches = list(DATE.finditer(corrected))
    if len(matches) != 1:
        return [None] * 9 + ['書式未判定']
    m = matches[0]
    era, era_val, western, wm, wd, dm, dd, mm, md = m.groups()
    if era in ERA_ABBR:
        era = ERA_ABBR[era]
    era_year = (1 if era_val == '元' else int(era_val)) if era else None
    year = ERA_OFFSETS[era] + era_year if era else int(western)
    month, day = int(wm or dm or mm), int(wd or dd or md)

    head = corrected[:m.start()].strip()
    tail = re.sub(r'^[,、\.]+', '', corrected[m.end():].strip()).strip()
    tail = re.sub(r'^[0-9]+\.(?=[一二三大123小])', '', tail)
    if tail == '他' or tail.endswith(' 他'):
        tail = tail[:-1].rstrip()
        flags.append('他の裁判等あり（原文参照）')

    if not head and tail:
        ms = SUP_SHORT_RE.fullmatch(tail)
        if ms and (ms[1] or tail.startswith('最')):
            head, tail = tail, ''
        else:
            mc = re.match(r'(?:最高裁(?:判所)?|大審院|[^\s]+?(?:高等裁判所|地方裁判所|家庭裁判所|簡易裁判所|[高地家簡]裁)(?:[^\s]+支部)?)', tail)
            if mc:
                head, tail = mc[0], tail[mc.end():].strip()

    court, agency, bench, head_kind, warn = _ind_classify_head(head, default_court)
    if warn:
        flags.append(warn)
    bench, tail_short_kind, tail = _ind_parse_tail(court, bench, tail, default_bench)

    kinds = [k for k in (pref_kind, head_kind, tail_short_kind) if k]
    kind = None
    if pref_unknown:
        flags.append('種別未判定')
    elif tail:
        if tail in DECISION_TYPES:
            kinds.append(tail)
        else:
            flags.append('種別未判定')
    if '種別未判定' not in flags:
        if len(set(kinds)) > 1:
            flags.append('裁判種別矛盾（原文参照）')
        elif kinds:
            kind = kinds[0]
        else:
            flags.append('種別なし')

    cal_warn = _ind_calendar_flag(era, era_year, year, month, day)
    if cal_warn:
        flags.append(cal_warn)
    return [court, agency, era, era_year, year, month, day, bench, kind, '；'.join(flags) or '解析成功（警告なし）']


def issue_coord(series, vol):
    if series == '判例百選':
        m = re.fullmatch(r'(?:[0-9]+巻[0-9]+号)?\(通号\s*([0-9]+)\)\s*([0-9]{4})年([0-9]{1,2})月', vol)
        return (int(m[1]), f'{m[2]}-{int(m[3]):02}', None) if m and 1 <= int(m[3]) <= 12 else None
    if series == '新・判例解説Watch':
        m = re.fullmatch(r'([0-9]+)巻\s*([0-9]{4})年([0-9]{1,2})月', vol)
        return (int(m[1]), f'{m[2]}-{int(m[3]):02}', f'新・判例解説Watch {int(m[1])}巻') if m and 1 <= int(m[3]) <= 12 else None
    if series == '私法判例リマークス':
        m = re.fullmatch(r'\(([0-9]+)\):([0-9]{4})\.(上|下)', vol)
        return (int(m[1]), f'{m[2]}-{m[3]}', f'私法判例リマークス {int(m[1])}号') if m else None
    if series == '最高裁判所判例解説（法曹時報）':
        m = re.fullmatch(r'([0-9]+)巻([0-9]+)号\s*([0-9]{4})年([0-9]{1,2})月', vol)
        return (None, f'{m[3]}-{int(m[4]):02}', f'法曹時報 {int(m[1])}巻{int(m[2])}号') if m and 1 <= int(m[4]) <= 12 else None
    if series == '最高裁時の判例（ジュリスト）':
        m = re.fullmatch(
            r'(?:([0-9]+)号\s*([0-9]{4})年([0-9]{1,2})月(?:[0-9]{1,2}日(?:(?:/|-[0-9]{4}年[0-9]{1,2}月)[0-9]{1,2}日)?)?'
            r'|\(通号\s*([0-9]+)\)\s*(?:\(_L\)\s*)?([0-9]{4})(?:年([0-9]{1,2})月|\.([0-9]{1,2})\.[0-9]{1,2}(?:/[0-9]{1,2})?))',
            vol,
        )
        if not m:
            return None
        issue, y, mo = int(m[1] or m[4]), (m[2] or m[5]), int(m[3] or m[6] or m[7])
        return (issue, f'{y}-{mo:02}', f'ジュリスト {issue}号') if 1 <= mo <= 12 else None
    return None


def ind_hoso_bound_fallback(parents, linked_keys, comment):
    bounds = [(pk, HOSO_BOUND_RE.fullmatch(parents[pk][3])) for pk in linked_keys]
    bounds = [(pk, m) for pk, m in bounds if m is not None]
    if len(bounds) != 1:
        return None
    pk, bm = bounds[0]
    cm = HOSO_CM_RE.fullmatch(comment)
    if not cm:
        return None
    bv, bn1, bn2, by, bm1, bm2 = map(int, bm.groups())
    cv, cn, cy, cmo = map(int, cm.groups())
    if cv == bv and bn1 <= cn <= bn2 and cy == by and bm1 <= cmo <= bm2 and 1 <= cmo <= 12:
        return pk, cv, cn, f'{cy:04d}-{cmo:02d}', f'法曹時報 {cv}巻{cn}号'
    return None


def comment_coord(series, comment):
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


def period_order(period):
    m = re.fullmatch(r'([0-9]{4})-([0-9]{2})', period)
    if m:
        return (int(m[1]), 0, int(m[2]), period)
    m = re.fullmatch(r'([0-9]{4})-(上|下)', period)
    if m:
        return (int(m[1]), 1, 1 if m[2] == '上' else 2, period)
    return (0, 0, 0, period)


def expected_hyakusen_name(titles, cits):
    if len(titles) == 1 and not cits[0]:
        return titles[0], '単一記事ラベル（書名候補）'
    names = [suffix_name(t) for t in titles]
    distinct = set(names) - {''}
    if len(distinct) == 1:
        name = distinct.pop()
        if names == [name] * len(names) or name in titles:
            return name, '記事ラベル末尾の書名表記'
    return '', '書名未確定（記事一覧参照）'


def derive_series(series, ctype, parents, articles, edges):
    links = defaultdict(set)
    for _, parent, _, article, _ in edges:
        links[article].add(parent)
    coords = {k: issue_coord(series, row[3]) for k, row in parents.items()}
    groups, group_meta, conflicts = defaultdict(list), {}, set()
    for key, (comment, title, url) in articles.items():
        cit, _ = independent_extract(series, title)
        cands = links[key] & {p for p, c in coords.items() if c is not None}
        parent = next(iter(cands)) if len(cands) == 1 else None
        bound_info = None
        if parent is not None:
            nums, per = comment_coord(series, comment)
            p_issue, p_per, _ = coords[parent]
            if (p_issue is not None and nums and nums != {p_issue}) or (per and per != p_per):
                require(not cit, f'RDF main conflicting issue: {series}/{key}')
                conflicts.add(comment)
                parent = None
        elif not cands and series == '最高裁判所判例解説（法曹時報）':
            bound_info = ind_hoso_bound_fallback(parents, links[key], comment)
        require(not cit or parent is not None or bound_info is not None, f'RDF main parent not unique: {series}/{key}')
        if parent is not None:
            group = ('parent', parent)
            group_meta[group] = ('single', parent, None)
        elif bound_info is not None:
            bpk, bv, bn, bper, btitle = bound_info
            group = ('bound', bpk, bv, bn)
            group_meta[group] = ('bound', bpk, (bper, btitle))
        else:
            group = ('comment', comment)
            group_meta[group] = ('comment', None, None)
        groups[group].append((key, cit))

    derived, display_keys = [], set()
    default_court = '最高裁判所' if ctype == '調査官解説' else None
    for group, members in groups.items():
        keys, cits = zip(*members)
        comment = articles[keys[0]][0]
        require(comment not in display_keys, f'RDF issue display key conflict: {series}/{comment}')
        display_keys.add(comment)
        related = sorted(set().union(*(links[k] for k in keys)))
        mode, parent, extra = group_meta[group]
        nums, per = comment_coord(series, comment)
        basis = '記事の巻号表記'
        if not nums:
            nums = {coords[p][0] for p in related if coords[p] is not None and coords[p][0] is not None}
            basis = '親書誌の単一号表記'
        number = next(iter(nums)) if len(nums) == 1 else None
        if number is None:
            basis = '通号なし' if series == '最高裁判所判例解説（法曹時報）' else '未確定'
        p_title = None
        if mode == 'single' and parent is not None:
            p_issue, p_per, p_title = coords[parent]
            if number is None and p_issue is not None:
                number, basis = p_issue, '親書誌の単一号表記'
            per = per or p_per
        elif mode == 'bound' and extra is not None:
            per, p_title = extra
            basis = '通号なし（合冊フォールバック）'
        if comment in conflicts:
            basis += '；巻号・刊行時期不一致（原文参照）'
        titles = [articles[k][1] for k in keys]
        if series == '判例百選':
            name, name_basis = expected_hyakusen_name(titles, cits)
        elif mode == 'bound' and p_title:
            name, name_basis = p_title, '合冊親書誌＋記事コメントの巻号'
        elif p_title:
            name, name_basis = p_title, '親書誌の刊行物名・巻号'
        else:
            name, name_basis = '', '書名未確定（記事一覧参照）'
        hyak_mark = '百選' if series == '判例百選' and any('百選' in x for x in [name, *titles]) else ''
        book = [series, comment, number, per, name, name_basis, len(keys), basis, hyak_mark, '; '.join(related)]
        reference, main = [], []
        for key, _ in members:
            _, title, url = articles[key]
            cit, hd = independent_extract(series, title, name if series == '判例百選' else '')
            reference.append([series, comment, number, per, name, title, cit, url])
            if cit:
                db = '大法廷' if (series == '最高裁時の判例（ジュリスト）' and re.match(r'^最高裁\s*大法廷\s*時の判例', title)) else None
                main.append([
                    series, ctype, comment, number, per, name,
                    title, hd, cit,
                    *independent_parse(cit, default_court=default_court, default_bench=db),
                    parents[parent][7], url,
                ])
        derived.append((book, reference, main))
    derived.sort(key=lambda g: (period_order(g[0][3]), g[0][2] or 0, g[0][1]))
    return (
        [b for b, _, _ in derived],
        [r for _, ref, _ in derived for r in ref],
        [m for _, _, mn in derived for m in mn],
    )


def verify_era_correction(row):
    t = norm_cit(row.get('I') or '')
    dates = list(re.finditer(r'(元|[0-9]+)' + DATE_BODY, t))
    eligible = len(dates) == 1 and ' / ' not in t and re.search(r'平和\s*$', t[:dates[0].start()]) is not None
    marker = '元号補正（平和→平成）'
    require(eligible == (marker in (row.get('S') or '').split('；')), 'era correction status')
    if eligible:
        d = dates[0]
        yr = 1 if d[1] == '元' else int(d[1])
        expected = ('平成', yr, 1988 + yr, int(d[2] or d[4] or d[6]), int(d[3] or d[5] or d[7]))
        require(tuple(row.get(c) for c in ('L', 'M', 'N', 'O', 'P')) == expected, 'era correction date')


def _derive_all_expected(inputs_dir):
    all_parents, all_edges, all_direct = [], [], []
    all_books, all_ref, all_main = [], [], []
    per_series = {}
    for fname, series, ctype, bib_filter in SERIES_DEFS:
        path = Path(inputs_dir) / fname
        require(path.is_file(), f'missing RDF input: {path}')
        parents, articles, edges, direct = raw_series_data(path, series, bib_filter)
        all_parents.extend(sorted(parents.values(), key=lambda row: (row[4], row[2], row[1])))
        all_edges.extend([s, p, pos, articles[a][2], cm] for s, p, pos, a, cm in edges)
        all_direct.extend(direct)
        books, ref, main = derive_series(series, ctype, parents, articles, edges)
        all_books.extend(books)
        all_ref.extend(ref)
        all_main.extend(main)
        per_series[series] = {'parents': len(parents), 'articles': len(articles), 'main': len(main)}
    return {
        'parents': [row_dict(r) for r in all_parents],
        'edges': [row_dict(r) for r in all_edges],
        'direct': [row_dict(r) for r in all_direct],
        'books': [row_dict(r) for r in all_books],
        'ref': [row_dict(r) for r in all_ref],
        'main': [row_dict(r) for r in all_main],
    }, per_series


def _check_workbook(workbook, expected):
    sheets = read_sheets(workbook)
    require(list(sheets) == NAMES, 'sheet order')
    for name, header in HEADERS.items():
        require(sheets[name] and sheets[name][0] == row_dict(header.split('|')), f'headers: {name}')
    equal_rows(sheets[NAMES[3]][1:], expected['parents'], 'parents')
    equal_rows(sheets[NAMES[4]][1:], expected['edges'], 'edges')
    equal_rows(sheets[NAMES[5]][1:], expected['direct'], 'direct')
    equal_rows(sheets[NAMES[1]][1:], expected['books'], 'book derivation')
    equal_rows(sheets[NAMES[2]][1:], expected['ref'], 'reference derivation')
    equal_rows(sheets[NAMES[0]][1:], expected['main'], 'main derivation')
    for row in sheets[NAMES[0]][1:]:
        verify_era_correction(row)
    verify_layout(workbook, len(expected['main']))
    return sheets


def verify_ndl(workbook, inputs_dir):
    """Independently verify the intermediate workbook against all 5 original .rdf.gz files."""
    expected, per_series = _derive_all_expected(inputs_dir)
    sheets = _check_workbook(workbook, expected)
    return sheets, per_series


def verify_intermediate_reproducibility(path_a, path_b, inputs_dir):
    expected, per_series = _derive_all_expected(inputs_dir)
    sheets_a = _check_workbook(path_a, expected)
    sheets_b = _check_workbook(path_b, expected)
    require(sheets_a == sheets_b, 'reproducibility cell/type mismatch between builds')
    return sheets_a, per_series


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, default=Path('inputs'))
    parser.add_argument('workbook', type=Path)
    parser.add_argument('--reproduce-with', type=Path, default=None)
    args = parser.parse_args()
    if args.reproduce_with is not None:
        _, stats = verify_intermediate_reproducibility(args.workbook, args.reproduce_with, args.inputs)
        print('GO_STAGE1_INTERMEDIATE_REPRODUCIBILITY', stats)
    else:
        _, stats = verify_ndl(args.workbook, args.inputs)
        print('GO_STAGE1_INTERMEDIATE', stats)
