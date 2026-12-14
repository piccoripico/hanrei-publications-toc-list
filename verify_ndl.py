"""Independent NDL RDF/XLSX source inspection, with no builder imports."""
from pathlib import PurePosixPath
from collections import defaultdict
from datetime import date
from urllib.parse import urlsplit
from openpyxl.styles.numbers import BUILTIN_FORMATS, is_date_format, is_timedelta_format
import re
import xml.etree.ElementTree as ET
import zipfile
from xml.dom import minidom

D = "http://purl.org/dc/terms/"
N = "http://ndl.go.jp/dcndl/terms/"
R = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
S = "http://www.w3.org/2000/01/rdf-schema#"

def need(condition, message):
    if not condition:
        raise ValueError(message)


def local_children(node, ns, tag):
    return [child for child in node.childNodes if child.nodeType == child.ELEMENT_NODE and child.namespaceURI == ns and child.localName == tag]


def field(node, ns, tag):
    items = local_children(node, ns, tag)
    return ''.join(c.data for c in items[0].childNodes if c.nodeType in (c.TEXT_NODE,c.CDATA_SECTION_NODE)) if items else ''


def key(url):
    parts = urlsplit(url)
    need(parts.scheme == 'https' and parts.netloc == 'ndlsearch.ndl.go.jp'
         and re.fullmatch(r'/books/[^/]+', parts.path) and not parts.query,
         f'RDF URL: {url!r}')
    return parts.path.rsplit('/', 1)[-1]


def raw_data(path):
    text = re.sub(r'<\?xml[^?]*\?>','',path.read_text(encoding='utf-8-sig'))
    doc = minidom.parseString('<root>'+text+'</root>')
    parents, articles, edges, direct = {}, {}, [], []
    records = [node for node in doc.documentElement.childNodes if node.nodeType == node.ELEMENT_NODE]
    need(records and all(node.namespaceURI == R and node.localName == 'RDF' for node in records),
         'RDF root records')
    for entry in records:
        bibs = local_children(entry, N, 'BibResource')
        admins = local_children(entry, N, 'BibAdminResource')
        need(len(bibs) == len(admins) == 1, 'RDF record cardinality')
        bib, admin = bibs[0], admins[0]
        url = admin.getAttributeNS(R,'about'); pk = key(url)
        volume_nodes = local_children(bib,N,'volume')
        vol = field(local_children(volume_nodes[0],R,'Description')[0],R,'value') if volume_nodes else ''
        title = field(bib,D,'title'); issued = field(bib,D,'issued')
        need(bool(title.strip()), f'RDF parent title: {pk}')
        refs = local_children(bib,D,'hasPart')
        contents = [''.join(c.data for c in item.childNodes if c.nodeType in (c.TEXT_NODE,c.CDATA_SECTION_NODE))
                    for toc in local_children(bib,D,'tableOfContents')
                    for desc in local_children(toc,R,'Description')
                    for item in local_children(desc,D,'title')]
        rights = local_children(admin,N,'rights')
        need(pk not in parents, f'duplicate parent {pk}')
        parents[pk] = [pk,title,vol,issued,len(refs),len(contents),url,rights[0].getAttributeNS(R,'resource') if rights else '']
        for i, ref in enumerate(refs,1):
            au = ref.getAttributeNS(R,'resource'); ak=key(au)
            val = (ref.getAttributeNS(S,'comment'),ref.getAttributeNS(S,'label'),au)
            need(bool(val[0].strip() and val[1].strip()), f'RDF article required: {pk}/{ak}')
            need(ak not in articles or articles[ak]==val, f'conflicting article {ak}')
            articles[ak]=val
            edges.append([pk,i,ak,val[0]])
        for i, label in enumerate(contents,1):
            direct.append([pk,title,i,label,url])
    return parents,articles,edges,direct




NS = {'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
      'p':'http://schemas.openxmlformats.org/package/2006/relationships'}
NAMES = ['判例百選目次リスト','参考_書籍・号一覧','参考_目次・記事一覧','参考_親書誌一覧','参考_親書誌と記事の対応','参考_直接目次']
HEADERS = {
    '判例百選目次リスト':'巻号表記（原文・キー）|通号|刊行年月|書籍名|NDL書籍URL|NDL目次（原文）|目次（見出し）|目次（裁判等情報）|裁判所|機関（裁判所以外）|年（和暦1）|年（和暦2）|年（西暦）|月|日|法廷（最高裁）|裁判等種別|裁判等情報の解析結果|NDL目次URL',
    '参考_書籍・号一覧':'巻号表記（原文・キー）|通号|刊行年月|書籍名|書名の根拠|記事参照数|通号の根拠|百選表記あり|親書誌キー',
    '参考_目次・記事一覧':'巻号表記（原文・キー）|通号|刊行年月|書籍名|NDL目次（原文）|目次（裁判等情報）|NDL目次URL',
    '参考_親書誌一覧':'NDL親書誌キー|書誌タイトル（原文）|巻号（原文）|刊行年（原文）|記事参照数|直接目次数|NDL親書誌URL|権利表示URL（親書誌）',
    '参考_親書誌と記事の対応':'NDL親書誌キー|原本内の参照順|NDL目次URL|巻号表記（原文・キー）',
    '参考_直接目次':'NDL親書誌キー|書誌タイトル（原文）|原本内の順番|目次タイトル（原文）|NDL親書誌URL'}


class VerificationError(ValueError):
    pass


def require(condition,message):
    if not condition:
        raise VerificationError(message)


def row_dict(values):
    return {chr(65+i):value for i,value in enumerate(values) if value is not None and value!=''}


def read_sheets(path):
    """Read actual XLSX cells/types without formula evaluation or builder imports."""
    with zipfile.ZipFile(path) as archive:
        require(archive.testzip() is None,'ZIP CRC不一致')
        strings = ET.fromstring(archive.read('xl/sharedStrings.xml')) if 'xl/sharedStrings.xml' in archive.namelist() else []
        shared = [''.join(node.text or '' for node in item.findall('.//m:t',NS)) for item in strings]
        styles = ET.fromstring(archive.read('xl/styles.xml'))
        formats = dict(BUILTIN_FORMATS)
        formats.update({int(item.get('numFmtId')): item.get('formatCode') for item in styles.findall('m:numFmts/m:numFmt', NS)})
        date_styles = {i for i, style in enumerate(styles.findall('m:cellXfs/m:xf', NS))
                       if is_date_format(formats.get(int(style.get('numFmtId', '0')), 'General'))
                       or is_timedelta_format(formats.get(int(style.get('numFmtId', '0')), 'General'))}
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        relations = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
        targets = {relation.get('Id'):relation.get('Target') for relation in relations}
        sheets = {}
        for item in workbook.findall('m:sheets/m:sheet',NS):
            name = item.get('name')
            require(name not in sheets,f'シート名重複: {name}')
            target = targets[item.get('{'+NS['r']+'}id')]
            member = target.lstrip('/') if target.startswith('/') else str(PurePosixPath('xl')/target)
            sheet = ET.fromstring(archive.read(member))
            rows=[]; expected_row=1
            for element in sheet.findall('m:sheetData/m:row',NS):
                data={}; used=set()
                for cell in element.findall('m:c',NS):
                    ref = cell.get('r','')
                    match = re.fullmatch(r'([A-Z]+)([0-9]+)',ref)
                    require(match is not None and match[2]==element.get('r'), f'セル位置不正: {name}/{ref}')
                    col=match[1]
                    require(col not in used,f'セル重複: {name}/{ref}');used.add(col)
                    require(cell.find('m:f',NS) is None,f'数式混入: {name}/{ref}')
                    value_node = cell.find('m:v',NS)
                    value = value_node.text if value_node is not None else None
                    cell_type=cell.get('t','n')
                    require(cell_type!='e',f'Excelエラー値: {name}/{ref}')
                    if cell_type=='s' and value is not None:
                        require(re.fullmatch(r'[0-9]+', value) and int(value) < len(shared), f'Excel shared string index: {name}/{ref}')
                        value=shared[int(value)]
                    elif cell_type=='inlineStr': value=''.join(t.text or '' for t in cell.findall('.//m:t',NS))
                    elif cell_type=='n' and value not in (None,''):
                        require(int(cell.get('s', '0')) not in date_styles, f'Excel date type: {name}/{ref}')
                        require(re.fullmatch(r'-?[0-9]+(?:\.0+)?',value) is not None, f'非整数値: {name}/{ref}={value}')
                        value=int(value.split('.')[0])
                    elif cell_type not in ('s','str','inlineStr','n'):
                        raise VerificationError(f'想定外セル型: {name}/{ref}/{cell_type}')
                    if value not in (None,''): data[col]=value
                if data:
                    require(int(element.get('r'))==expected_row, f'行の欠落・順序不正: {name}/{element.get("r")}')
                    rows.append(data); expected_row+=1
            sheets[name]=rows
    return sheets


def verify_layout(path, article_count):
    """Check the actual primary-sheet filter range and frozen header in the XLSX."""
    def related_part(archive, part, relation_id):
        parent = PurePosixPath(part).parent
        relation_path = str(parent / '_rels' / (PurePosixPath(part).name+'.rels'))
        relations = ET.fromstring(archive.read(relation_path))
        matches = [relation for relation in relations if relation.get('Id') == relation_id]
        require(len(matches) == 1 and matches[0].get('TargetMode') != 'External', f'参照不正: {part}/{relation_id}')
        target = matches[0].get('Target')
        require(bool(target), f'参照先なし: {part}/{relation_id}')
        import posixpath
        return target.lstrip('/') if target.startswith('/') else posixpath.normpath(str(parent / target))

    with zipfile.ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        main = workbook.find('m:sheets/m:sheet',NS)
        require(main is not None and main.get('name') == NAMES[0] and main.get('state','visible') == 'visible', '主シートの表示不正')
        relation = '{'+NS['r']+'}id'
        part = related_part(archive,'xl/workbook.xml',main.get(relation))
        sheet = ET.fromstring(archive.read(part))
        pane = sheet.find('m:sheetViews/m:sheetView/m:pane',NS)
        require(pane is not None and pane.get('state') == 'frozen' and pane.get('ySplit') == '1' and pane.get('topLeftCell') == 'A2', '主シートのヘッダー固定不正')
        if article_count:
            tables = sheet.findall('m:tableParts/m:tablePart',NS)
            require(len(tables) == 1, '主シートのテーブル数不正')
            table = ET.fromstring(archive.read(related_part(archive,part,tables[0].get(relation))))
            expected_range = f'A1:S{article_count+1}'
            require(table.get('ref') == expected_range, '主シートのテーブル範囲不正')
            auto_filter = table.find('m:autoFilter',NS)
            require(auto_filter is not None and auto_filter.get('ref') == expected_range, '主シートのフィルター範囲不正')


def indexed(rows, sheet, column='A'):
    result={}
    for row in rows:
        key=row.get(column)
        require(key is not None and key not in result, f'{sheet}: キーなし又は重複 {key}')
        result[key]=row
    return result


def equal_rows(actual, expected, label):
    require(len(actual)==len(expected),f'{label}: 行数不一致 実={len(actual)} 期待={len(expected)}')
    for index,(left,right) in enumerate(zip(actual,expected),2):
        if left!=right:
            cols=sorted(k for k in set(left)|set(right) if left.get(k)!=right.get(k))
            raise VerificationError(f'{label}: {index}行 {left.get("A")} 列{cols} 不一致: '+repr([(c,left.get(c),right.get(c)) for c in cols]))


def verify_era_correction(row):
    """Independently check the limited era correction against the citation text."""
    text = ' '.join((row.get('H') or '').translate(
        str.maketrans('０１２３４５６７８９．', '0123456789.')).split())
    dates = list(re.finditer(r'(元|[0-9]+)\s*(?:\.\s*([0-9]+)\s*\.\s*([0-9]+)|年\s*([0-9]+)\s*月\s*([0-9]+)\s*日)', text))
    eligible = (len(dates) == 1 and ' / ' not in text and
                re.search(r'平和\s*$', text[:dates[0].start()]) is not None)
    marker = '元号補正（平和→平成）'
    require(eligible == (marker in (row.get('R') or '').split('；')), 'era correction status')
    if eligible:
        date = dates[0]
        year = 1 if date[1] == '元' else int(date[1])
        expected = ('平成', year, 1988 + year, int(date[2] or date[4]), int(date[3] or date[5]))
        require(tuple(row.get(c) for c in 'KLMNO') == expected, 'era correction date')


def verify_ndl(workbook, rdf):
    """Check all original RDF facts and the workbook's primary coverage/layout."""
    sheets = read_sheets(workbook)
    require(list(sheets) == NAMES, 'sheet order')
    for name, header in HEADERS.items():
        require(sheets[name] and sheets[name][0] == row_dict(header.split('|')), f'headers: {name}')
    parents, articles, edges, direct = raw_data(rdf)
    equal_rows(sheets[NAMES[3]][1:], [row_dict(row) for row in sorted(
        parents.values(), key=lambda row: (row[3], row[1], row[0]))], 'parents')
    equal_rows(sheets[NAMES[4]][1:], [row_dict([parent,pos,articles[article][2],comment]) for parent,pos,article,comment in edges], 'edges')
    equal_rows(sheets[NAMES[5]][1:], [row_dict(row) for row in direct], 'direct')
    books, reference, main = derive_intermediate(parents, articles, edges)
    equal_rows(sheets[NAMES[1]][1:], [row_dict(row) for row in books], 'book derivation')
    equal_rows(sheets[NAMES[2]][1:], [row_dict(row) for row in reference], 'reference derivation')
    equal_rows(sheets[NAMES[0]][1:], [row_dict(row) for row in main], 'main derivation')
    for row in sheets[NAMES[0]][1:]:
        verify_era_correction(row)
    verify_layout(workbook, len(main))
    return sheets, parents, articles, {(parent, article) for parent, _, article, _ in edges}


# Independently derive the intermediate workbook from source facts and SPEC 4.
# The builder and intermediate workbook are not inputs to these expectations.
ERA_OFFSETS = dict(zip(('明治', '大正', '昭和', '平成', '令和'), (1867, 1911, 1925, 1988, 2018)))
ERA_LIMITS = (date(1873, 1, 1), date(1912, 7, 30), date(1926, 12, 25), date(1989, 1, 8), date(2019, 5, 1))
DATE_BODY = r'(?:\s*\.\s*([0-9]+)\s*\.\s*([0-9]+)|\s*年\s*([0-9]+)\s*月\s*([0-9]+)\s*日)'
DATE = re.compile(r'(?:(明治|大正|昭和|平成|令和)\s*(元|[0-9]+)|(?<![0-9])([0-9]{4}))' + DATE_BODY)
DATE_LIKE = re.compile(r'(?:元|[0-9]+)' + DATE_BODY)
BRACKETS = re.compile(r'\[([^\[\]]+)\]|［([^［］]+)］')
CUES = ('裁', '審院', '判決', '決定', '最判', '最決', '地判', '地決', '高判', '高決', '家判', '家決', '簡判', '簡決', '審決', '審判', '委員', '公取委', '庁', '命令', '裁決', '勧告')
BENCHES = ('大法廷', '第一小法廷', '第二小法廷', '第三小法廷')
DECISION_TYPES = set('判決 決定 中間判決 命令 裁決 勧告審決 審判審決 排除措置命令 排除措置命令・課徴金納付命令 同意審決 審判 勧告 確約認定 審決 課徴金納付命令 和解 判定'.split())


def normalize_citation(value):
    return ' '.join(value.translate(str.maketrans('０１２３４５６７８９．', '0123456789.')).split())


def citation_candidates(title):
    selected = []
    for match in BRACKETS.finditer(title):
        original = match[1] or match[2]
        text = normalize_citation(original)
        if DATE.search(text) or (DATE_LIKE.search(text) and any(cue in text for cue in CUES)):
            selected.append(match)
    return selected


def citation_info(matches):
    return ' / '.join(match[1] or match[2] for match in matches)


def authority_fields(name):
    if not name:
        return None, None, None, '機関名なし'
    if name in ('公取委', '裁判官弾劾裁', '裁判官弾劾裁判所') or any(name.endswith(s) and len(name) > len(s) for s in ('委員会', '委員', '庁')):
        return None, name, None, '裁判所以外の機関'
    if name in ('最判', '最決'):
        return '最高裁', None, '判決' if name[-1] == '判' else '決定', None
    if len(name) > 2 and not any(c.isspace() for c in name) and name[-2] in '高地家簡' and name[-1] in '判決':
        return name[:-1] + '裁', None, '判決' if name[-1] == '判' else '決定', None
    if name in ('最高裁', '最高裁判所', '大審院'):
        return name, None, None, None
    if re.fullmatch(r'\S+(?:高等裁判所|地方裁判所|家庭裁判所|簡易裁判所|[高地家簡]裁)(?:\S+支部)?', name):
        return name, None, None, None
    return None, None, None, '機関名未判定'


def calendar_flag(era, era_year, year, month, day):
    if era is not None and era_year < 1:
        return '元号期間不正（原文維持）'
    if era == '明治' and year < 1873:
        return '暦法未検証（原文維持）'
    try:
        actual = date(year, month, day)
    except ValueError:
        return '暦日不正（原文維持）'
    if era:
        index = list(ERA_OFFSETS).index(era)
        if actual < ERA_LIMITS[index] or (index + 1 < len(ERA_LIMITS) and actual >= ERA_LIMITS[index + 1]):
            return '元号期間不正（原文維持）'
    return None


def structured_citation(info):
    if not info:
        return [None] * 9 + ['裁判情報なし']
    text = normalize_citation(info)
    if ' / ' in text or sum(1 for _ in DATE_LIKE.finditer(text)) > 1:
        return [None] * 9 + ['複数裁判情報（原文参照）']
    # Replace only the recognized typo immediately preceding a complete date.
    corrected = re.sub(r'平和(?=\s*(?:元|[0-9]+)' + DATE_BODY + ')', '平成', text)
    matches = list(DATE.finditer(corrected))
    if len(matches) != 1:
        return [None] * 9 + ['書式未判定']
    match = matches[0]
    era, era_value, western, dot_month, dot_day, word_month, word_day = match.groups()
    era_year = (1 if era_value == '元' else int(era_value)) if era else None
    year = ERA_OFFSETS[era] + era_year if era else int(western)
    month, day = int(dot_month or word_month), int(dot_day or word_day)
    court, agency, inferred, warning = authority_fields(corrected[:match.start()].strip())
    flags = ['元号補正（平和→平成）'] if corrected != text else []
    if warning:
        flags.append(warning)
    tail = corrected[match.end():].strip()
    if tail == '他' or tail.endswith(' 他'):
        tail = tail[:-1].rstrip()
        flags.append('他の裁判等あり（原文参照）')
    bench = None
    if court in ('最高裁', '最高裁判所'):
        bench = next((name for name in BENCHES if tail.startswith(name)), None)
        if bench:
            tail = tail[len(bench):].lstrip()
    tail = re.sub(r'^(?:第[一二三四五六七八九十]+民事部|民事刑事連合部|民事連合部)', '', tail, count=1).lstrip()
    kind = None
    if tail and inferred and tail != inferred:
        flags.append('裁判種別矛盾（原文参照）')
    elif tail and tail not in DECISION_TYPES:
        flags.append('種別未判定')
    else:
        kind = tail or inferred
        if not kind:
            flags.append('種別なし')
    warning = calendar_flag(era, era_year, year, month, day)
    if warning:
        flags.append(warning)
    return [court, agency, era, era_year, year, month, day, bench, kind,
            '；'.join(flags) or '解析成功（警告なし）']


def issue_coordinate(volume):
    match = re.fullmatch(r'(?:[0-9]+巻[0-9]+号)?\(通号\s*([0-9]+)\)\s*([0-9]{4})年([0-9]{1,2})月', volume)
    if match and 1 <= int(match[3]) <= 12:
        return int(match[1]), f'{match[2]}-{int(match[3]):02}'
    return None


def comment_coordinates(comment):
    issue_matches = re.findall(r'通号\s*([0-9]+)(?=\s*(?:ママ)?\))|=\s*([0-9]+)(?=\s*:|\s*$)', comment)
    issues = {int(left or right) for left, right in issue_matches}
    month_match = re.search(r'([0-9]{4})\.([0-9]{1,2})(?:\.[0-9]{1,2})?$', comment)
    month = f'{month_match[1]}-{int(month_match[2]):02}' if month_match and 1 <= int(month_match[2]) <= 12 else ''
    return issues, month


def suffix_name(title):
    _, delimiter, ending = title.rpartition(' (')
    if delimiter and ending.endswith(')'):
        return ending[:-1].split(' ; ', 1)[0]
    return ''


def expected_book_name(titles, citations):
    if len(titles) == 1 and not citations[0]:
        return titles[0], '単一記事ラベル（書名候補）'
    names = [suffix_name(title) for title in titles]
    distinct = set(names) - {''}
    if len(distinct) == 1:
        name = distinct.pop()
        if names == [name] * len(names) or name in titles:
            return name, '記事ラベル末尾の書名表記'
    return '', '書名未確定（記事一覧参照）'


def expected_heading(title, name):
    if name and suffix_name(title) == name:
        title = title.rpartition(' (')[0]
    # Delete exactly the recognized bracket spans, not unrelated bracket text.
    pieces, previous = [], 0
    for match in citation_candidates(title):
        pieces.append(title[previous:match.start()])
        previous = match.end()
    pieces.append(title[previous:])
    return ''.join(pieces).strip()


def derive_intermediate(parents, articles, edges):
    links = defaultdict(set)
    for parent, _, article, _ in edges:
        links[article].add(parent)
    coordinates = {key: issue_coordinate(row[2]) for key, row in parents.items()}
    groups = defaultdict(list)
    conflicts = set()
    for key, (comment, title, url) in articles.items():
        citation = citation_info(citation_candidates(title))
        candidates = links[key] & {parent for parent, coord in coordinates.items() if coord}
        parent = next(iter(candidates)) if len(candidates) == 1 else None
        if parent is not None:
            numbers, month = comment_coordinates(comment)
            parent_issue, parent_month = coordinates[parent]
            if (numbers and numbers != {parent_issue}) or (month and month != parent_month):
                require(not citation, f'RDF main conflicting issue: {key}')
                conflicts.add(comment)
                parent = None
        require(not citation or parent is not None, f'RDF main parent not unique: {key}')
        group = ('parent', parent) if parent is not None else ('comment', comment)
        groups[group].append((key, citation))

    derived = []
    display_keys = set()
    for (mode, identity), members in groups.items():
        keys, citations = zip(*members)
        comment = articles[keys[0]][0]
        require(comment not in display_keys, f'RDF issue display key conflict: {comment}')
        display_keys.add(comment)
        related = sorted(set().union(*(links[key] for key in keys)))
        numbers, month = comment_coordinates(comment)
        basis = '記事の巻号表記'
        if not numbers:
            numbers = {coordinates[parent][0] for parent in related if coordinates[parent]}
            basis = '親書誌の単一通号表記'
        number = next(iter(numbers)) if len(numbers) == 1 else None
        if number is None:
            basis = '未確定'
        parent = identity if mode == 'parent' else None
        if parent is not None:
            parent_issue, parent_month = coordinates[parent]
            if number is None:
                number, basis = parent_issue, '親書誌の単一通号表記'
            month = month or parent_month
        if comment in conflicts:
            basis += '；巻号・刊行年月不一致（原文参照）'
        titles = [articles[key][1] for key in keys]
        name, name_basis = expected_book_name(titles, citations)
        prefix = [comment, number, month, name]
        book = prefix + [name_basis, len(keys), basis, '百選' if any('百選' in text for text in [name, *titles]) else '', '; '.join(related)]
        reference, main = [], []
        for key, citation in members:
            _, title, url = articles[key]
            reference.append(prefix + [title, citation, url])
            if citation:
                main.append(prefix + [parents[parent][6], title, expected_heading(title, name), citation,
                                      *structured_citation(citation), url])
        derived.append((book, reference, main))
    derived.sort(key=lambda group: (group[0][2], group[0][1] or 0, group[0][0]))
    return ([book for book, _, _ in derived],
            [row for _, reference, _ in derived for row in reference],
            [row for _, _, main in derived for row in main])
