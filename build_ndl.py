"""Build the NDL contents master offline from an unmodified DC-NDL RDF export."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zipfile

NS = {'d': 'http://purl.org/dc/terms/', 'n': 'http://ndl.go.jp/dcndl/terms/',
      'r': 'http://www.w3.org/1999/02/22-rdf-syntax-ns#', 's': 'http://www.w3.org/2000/01/rdf-schema#'}
ERA_BASE = {'明治': 1867, '大正': 1911, '昭和': 1925, '平成': 1988, '令和': 2018}
ERA_START = {'明治': date(1873, 1, 1), '大正': date(1912, 7, 30), '昭和': date(1926, 12, 25), '平成': date(1989, 1, 8), '令和': date(2019, 5, 1)}
ERA_END = dict(zip(ERA_START, list(ERA_START.values())[1:] + [None]))
BRACKETS = re.compile(r'\[([^\[\]]+)\]|［([^［］]+)］')
YEAR = r'(?:(?P<era>明治|大正|昭和|平成|令和)\s*(?P<era_year>元|[0-9]+)|(?P<gregorian>(?<![0-9])[0-9]{4}))'
DATE_PATTERN = re.compile(YEAR + r'(?:\s*\.\s*(?P<dot_month>[0-9]+)\s*\.\s*(?P<dot_day>[0-9]+)|\s*年\s*(?P<word_month>[0-9]+)\s*月\s*(?P<word_day>[0-9]+)\s*日)')
DATE_LIKE = re.compile(r'(?:元|[0-9]+)(?:\s*\.\s*[0-9]+\s*\.\s*[0-9]+|\s*年\s*[0-9]+\s*月\s*[0-9]+\s*日)')
ERA_TYPO = re.compile(r'平和(?=\s*' + DATE_LIKE.pattern + r')')
CASE_CUE = re.compile(r'裁|審院|判決|決定|最[判決]|[地高家簡][判決]|審決|審判|委員|公取委|庁|命令|裁決|勧告')
COURT_PATTERN = re.compile(r'(?:最高裁(?:判所)?|大審院|[^\s]+?(?:高等裁判所|地方裁判所|家庭裁判所|簡易裁判所|[高地家簡]裁)(?:[^\s]+支部)?)')
COURT_SHORT = re.compile(r'(?P<place>[^\s]+?)(?P<level>[高地家簡])(?P<kind>[判決])')
AGENCY_PATTERN = re.compile(r'.+(?:委員会|委員|庁)|公取委|裁判官弾劾裁(?:判所)?')
BENCH = re.compile(r'^(大法廷|第一小法廷|第二小法廷|第三小法廷)')
DIVISION = re.compile(r'^(?:第[一二三四五六七八九十]+民事部|民事刑事連合部|民事連合部)')
KINDS = frozenset('判決 決定 中間判決 命令 裁決 勧告審決 審判審決 排除措置命令 排除措置命令・課徴金納付命令 同意審決 審判 勧告 確約認定 審決 課徴金納付命令 和解 判定'.split())
SINGLE_ISSUE = re.compile(r'(?:[0-9]+巻[0-9]+号)?\(通号\s*([0-9]+)\)\s*([0-9]{4})年([0-9]{1,2})月')
MAIN_HEADER = ['巻号表記（原文・キー）','通号','刊行年月','書籍名','NDL書籍URL','NDL目次（原文）','目次（見出し）','目次（裁判等情報）','裁判所','機関（裁判所以外）','年（和暦1）','年（和暦2）','年（西暦）','月','日','法廷（最高裁）','裁判等種別','裁判等情報の解析結果','NDL目次URL']


class DataError(ValueError):
    """Input evidence cannot support a unique, internally consistent result."""


def require(condition, message):
    if not condition:
        raise DataError(message)


def attribute(prefix, name):
    return '{'+NS[prefix]+'}'+name


def text(element, path):
    return element.findtext(path, default='', namespaces=NS)


def ndl_key(url):
    parsed = urlsplit(url or '')
    require(parsed.scheme == 'https' and parsed.netloc == 'ndlsearch.ndl.go.jp'
            and re.fullmatch(r'/books/[^/]+', parsed.path) and not parsed.query,
            f'NDL書誌URL不正: {url!r}')
    return parsed.path.rsplit('/', 1)[-1]


@dataclass(frozen=True)
class Parent:
    key: str
    title: str
    volume: str
    issued: str
    references: int
    direct_count: int
    url: str
    rights: str

    def row(self):
        return [self.key, self.title, self.volume, self.issued, self.references,
                self.direct_count, self.url, self.rights]


@dataclass(frozen=True)
class Article:
    key: str
    comment: str
    title: str
    url: str


@dataclass
class Source:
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


def read_rdf(rdf_path):
    """Parse the concatenated RDF documents and retain every raw reference."""
    raw = rdf_path.read_text(encoding='utf-8-sig')
    root = ET.fromstring('<root>'+re.sub(r'<\?xml[^?]*\?>', '', raw)+'</root>')
    require(len(root) > 0, 'RDF書誌なし')
    parents, articles, edges, direct = {}, {}, [], []
    for position, entry in enumerate(root, 1):
        require(entry.tag == attribute('r', 'RDF'), f'RDF要素不正: {position}')
        bibs = entry.findall('n:BibResource', NS)
        admins = entry.findall('n:BibAdminResource', NS)
        require(len(bibs) == len(admins) == 1, f'書誌構造不正: {position}')
        bib, admin = bibs[0], admins[0]
        url = admin.get(attribute('r', 'about'))
        key = ndl_key(url)
        title = text(bib, 'd:title')
        require(title.strip(), f'親書誌タイトル欠落: {key}')
        require(key not in parents, f'親書誌キー重複: {key}')
        refs = bib.findall('d:hasPart', NS)
        contents = bib.findall('d:tableOfContents/r:Description/d:title', NS)
        rights = admin.find('n:rights', NS)
        parents[key] = Parent(key, title, text(bib, 'n:volume/r:Description/r:value'),
                              text(bib, 'd:issued'), len(refs), len(contents), url,
                              rights.get(attribute('r', 'resource'), '') if rights is not None else '')
        for index, ref in enumerate(refs, 1):
            article_url = ref.get(attribute('r', 'resource'))
            article_key = ndl_key(article_url)
            comment = ref.get(attribute('s', 'comment'))
            label = ref.get(attribute('s', 'label'))
            require(comment and comment.strip() and label and label.strip(),
                    f'記事タイトル又は巻号コメント欠落: {key}/{article_key}')
            article = Article(article_key, comment, label, article_url)
            require(article_key not in articles or articles[article_key] == article,
                    f'同一記事の原文矛盾: {article_key}; 親={key}; 既存={articles.get(article_key)!r}; 新規={article!r}')
            articles.setdefault(article_key, article)
            edges.append([key, index, article_key, comment])
        for index, item in enumerate(contents, 1):
            direct.append([key, title, index, item.text or '', url])
    return Source(parents, articles, edges, direct)


def normalize_case(value):
    """Normalize only the analysis copy, preserving all source fields."""
    return ' '.join(value.translate(str.maketrans('０１２３４５６７８９．', '0123456789.')).split())


def is_case_candidate(value):
    value = normalize_case(value)
    return bool(DATE_PATTERN.search(value) or (DATE_LIKE.search(value) and CASE_CUE.search(value)))


def case_candidates(title):
    """Recognize likely case citations even when their syntax is invalid."""
    candidates = []
    for match in BRACKETS.finditer(title):
        value = match.group(1) or match.group(2)
        if is_case_candidate(value):
            candidates.append(value)
    return candidates


def include_article(info):
    return bool(info)


def article_name(title, book, info):
    if book and book_suffix(title) == book:
        title = title.rsplit(' (', 1)[0]
    if info:
        title = BRACKETS.sub(lambda m: '' if is_case_candidate(m.group(1) or m.group(2)) else m.group(), title)
    return title.strip()


def classify_authority(authority):
    """Classify authority names by citation syntax."""
    if not authority:
        return None, None, None, '機関名なし'
    if AGENCY_PATTERN.fullmatch(authority):
        return None, authority, None, '裁判所以外の機関'
    if authority in ('最判', '最決'):
        return '最高裁', None, '判決' if authority[-1]=='判' else '決定', None
    short = COURT_SHORT.fullmatch(authority)
    if short:
        court = short['place']+short['level']+'裁'
        return court, None, '判決' if short['kind']=='判' else '決定', None
    if COURT_PATTERN.fullmatch(authority):
        return authority, None, None, None
    return None, None, None, '機関名未判定'


def date_warning(year, month, day, era, era_year):
    if era and era_year < 1:
        return '元号期間不正（原文維持）'
    if era == '明治' and year < 1873:
        return '暦法未検証（原文維持）'
    try:
        value = date(year, month, day)
    except ValueError:
        return '暦日不正（原文維持）'
    if era:
        if value < ERA_START[era] or (ERA_END[era] and value >= ERA_END[era]):
            return '元号期間不正（原文維持）'
    return None


def parse(info):
    """Parse a single citation; preserve the source and record the approved era correction."""
    if not info:
        return [None]*9+['裁判情報なし']
    info = normalize_case(info)
    if ' / ' in info or len(DATE_LIKE.findall(info)) > 1:
        return [None]*9+['複数裁判情報（原文参照）']
    info, corrected = ERA_TYPO.subn('平成', info)
    matches = list(DATE_PATTERN.finditer(info))
    if len(matches) != 1:
        return [None]*9+['書式未判定']
    match = matches[0]
    authority = info[:match.start()].strip()
    tail = info[match.end():].strip()
    era = match['era']
    era_year = (1 if match['era_year']=='元' else int(match['era_year'])) if era else None
    year = ERA_BASE[era]+era_year if era else int(match['gregorian'])
    month = int(match['dot_month'] or match['word_month'])
    day = int(match['dot_day'] or match['word_day'])
    court, other, implied_kind, warning = classify_authority(authority)
    flags = ['元号補正（平和→平成）'] if corrected else []
    if warning:
        flags.append(warning)
    if tail == '他' or tail.endswith(' 他'):
        tail = tail.removesuffix('他').rstrip()
        flags.append('他の裁判等あり（原文参照）')
    bench = None
    if court in ('最高裁', '最高裁判所'):
        match_bench = BENCH.match(tail)
        if match_bench:
            bench = match_bench[1]
            tail = tail[match_bench.end():].lstrip()
    tail = DIVISION.sub('', tail, count=1).lstrip()
    kind = None
    if tail and implied_kind and tail != implied_kind:
        flags.append('裁判種別矛盾（原文参照）')
    elif tail and tail not in KINDS:
        flags.append('種別未判定')
    else:
        kind = tail or implied_kind
        if not kind:
            flags.append('種別なし')
    warning = date_warning(year, month, day, era, era_year)
    if warning:
        flags.append(warning)
    return [court,other,era,era_year,year,month,day,bench,kind,'；'.join(flags) or '解析成功（警告なし）']


def issue_numbers(value):
    return {int(a or b) for a,b in re.findall(r'通号\s*([0-9]+)(?=\s*(?:ママ)?\))|=\s*([0-9]+)(?=\s*:|\s*$)', value)}


def publication_month(comment):
    match = re.search(r'([0-9]{4})\.([0-9]{1,2})(?:\.[0-9]{1,2})?$', comment)
    return f'{match[1]}-{int(match[2]):02}' if match and 1 <= int(match[2]) <= 12 else ''


def single_issue(parent):
    match = SINGLE_ISSUE.fullmatch(parent.volume)
    if match and 1 <= int(match[3]) <= 12:
        return int(match[1]), f'{match[2]}-{int(match[3]):02}'
    return None


def book_suffix(title):
    if ' (' in title and title.endswith(')'):
        return title.rsplit(' (', 1)[1][:-1].split(' ; ', 1)[0]
    return ''


def book_name(articles, candidates):
    titles = [article.title for article in articles]
    suffixes = [book_suffix(title) for title in titles]
    if len(articles) == 1 and not candidates[articles[0].key]:
        return titles[0], '単一記事ラベル（書名候補）'
    found = set(filter(None, suffixes))
    if len(found) == 1:
        name = next(iter(found))
        if all(suffix == name for suffix in suffixes) or name in titles:
            return name, '記事ラベル末尾の書名表記'
    return '', '書名未確定（記事一覧参照）'


def build_master(source):
    """Resolve issue identity from actual parent links, then build rows."""
    by_article = defaultdict(set)
    for parent, _, article, _ in source.edges:
        by_article[article].add(parent)
    candidates = {key: ' / '.join(case_candidates(article.title))
                  for key, article in source.articles.items()}
    groups = defaultdict(list)
    selected_parents = {}
    warnings = []
    for key, article in source.articles.items():
        singles = [pk for pk in by_article[key] if single_issue(source.parents[pk])]
        parent = singles[0] if len(singles)==1 else None
        warning = None
        if parent:
            number, month = single_issue(source.parents[parent])
            numbers = issue_numbers(article.comment)
            comment_month = publication_month(article.comment)
            if (numbers and numbers != {number}) or (comment_month and comment_month != month):
                warning = f'巻号・刊行年月不一致（原文参照）: {article.comment} / {source.parents[parent].volume}'
                parent = None
        if candidates[key]:
            require(warning is None, f'{key}: {warning}')
            require(parent is not None, f'主シート対象の単号親書誌が一意でない: {key}; 候補={singles}')
        if warning and warning not in warnings:
            warnings.append(warning)
        group = ('parent', parent) if parent else ('comment', article.comment)
        groups[group].append(article)
        selected_parents[group] = parent
    group_info = {}
    display_keys = {}
    for group, articles in groups.items():
        comment = articles[0].comment
        require(comment not in display_keys or display_keys[comment] == group,
                f'異なる書籍の巻号キー衝突: {comment}')
        display_keys[comment] = group
        parent_keys = sorted({pk for article in articles for pk in by_article[article.key]})
        number_set = issue_numbers(comment)
        basis = '記事の巻号表記' if number_set else ''
        if not number_set:
            number_set = {single_issue(source.parents[pk])[0] for pk in parent_keys
                          if single_issue(source.parents[pk]) is not None}
            if len(number_set)==1:
                basis = '親書誌の単一通号表記'
        number = next(iter(number_set)) if len(number_set)==1 else None
        if number is None:
            basis = '未確定'
        month = publication_month(comment)
        parent = selected_parents[group]
        if parent:
            parent_number, parent_month = single_issue(source.parents[parent])
            if number is None:
                number, basis = parent_number, '親書誌の単一通号表記'
            if not month:
                month = parent_month
        if any(warning.startswith(f'巻号・刊行年月不一致（原文参照）: {comment} / ') for warning in warnings):
            basis += '；巻号・刊行年月不一致（原文参照）'
        name, name_basis = book_name(articles, candidates)
        group_info[group] = (comment,number,month,name,name_basis,basis,parent_keys,parent)
    books, all_articles, main = [], [], []
    for group in sorted(groups, key=lambda g: (group_info[g][2],group_info[g][1] or 0,group_info[g][0])):
        comment,number,month,name,name_basis,basis,parent_keys,parent = group_info[group]
        articles = groups[group]
        books.append([comment,number,month,name,name_basis,len(articles),basis,
                      '百選' if '百選' in name or any('百選' in a.title for a in articles) else '', '; '.join(parent_keys)])
        for article in articles:
            info = candidates[article.key]
            all_articles.append([comment,number,month,name,article.title,info,article.url])
            if include_article(info):
                require(parent in source.parents, f'単号URL欠落: {article.key}')
                main.append([comment,number,month,name,source.parents[parent].url,
                             article.title,article_name(article.title,name,info),info,*parse(info),article.url])
    require(len(all_articles)==len(source.articles) and len({row[-1] for row in all_articles})==len(all_articles), '全記事の件数・重複不一致')
    require(sum(row[5] for row in books)==len(all_articles), '号別集計不一致')
    require({row[-1] for row in main}=={source.articles[key].url for key,info in candidates.items() if info}, '主シート対象不一致')
    require(all(len(row)==len(MAIN_HEADER) and row[4] and row[-1] for row in main), '主シート列構成又はURL不正')
    return Master(books,all_articles,main,warnings)


def check_output(rdf_path, output):
    require(rdf_path.resolve()!=output.resolve(), '出力先が原本と同一')
    require(not output.exists() and not output.is_symlink(), f'既存出力先は上書きしない: {output}')
    require(output.parent.is_dir(), f'出力ディレクトリなし: {output.parent}')


def workbook_tables(source, master):
    """Define the six sheets once; values are also checked before stage two."""
    tables = []

    def make(name, header, rows, widths, table_name=None):
        tables.append((name, header, rows, widths, table_name))

    make('判例百選目次リスト',MAIN_HEADER,master.main,[29,9,12,43,55,72,48,42,21,25,15,15,13,8,8,18,23,32,55],'MainContents')
    make('参考_書籍・号一覧',['巻号表記（原文・キー）','通号','刊行年月','書籍名','書名の根拠','記事参照数','通号の根拠','百選表記あり','親書誌キー'],master.books,[30,9,12,52,31,12,26,14,55],'Issues')
    make('参考_目次・記事一覧',['巻号表記（原文・キー）','通号','刊行年月','書籍名','NDL目次（原文）','目次（裁判等情報）','NDL目次URL'],master.articles,[28,9,12,44,85,48,63],'Articles')
    make('参考_親書誌一覧',['NDL親書誌キー','書誌タイトル（原文）','巻号（原文）','刊行年（原文）','記事参照数','直接目次数','NDL親書誌URL','権利表示URL（親書誌）'],[p.row() for p in sorted(source.parents.values(), key=lambda p:(p.issued,p.title,p.key))],[43,60,44,14,12,12,73,48],'Parents')
    make('参考_親書誌と記事の対応',['NDL親書誌キー','原本内の参照順','NDL目次URL','巻号表記（原文・キー）'],[(pk,pos,source.articles[ak].url,comment) for pk,pos,ak,comment in source.edges],[43,18,63,30],'References')
    make('参考_直接目次',['NDL親書誌キー','書誌タイトル（原文）','原本内の順番','目次タイトル（原文）','NDL親書誌URL'],source.direct,[43,32,18,85,73],'DirectContents')
    return tables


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


def write_excel(output, source, master):
    tables = workbook_tables(source, master)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        temp = Path(temporary) / 'workbook.xlsx'
        write_tables(temp, tables)
        with zipfile.ZipFile(temp) as archive:
            require(archive.testzip() is None, 'Excel ZIP破損')
        # No published file until every cell is read back, including formula-like text.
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
            require(all(cell.data_type not in {'f', 'e'} for row in sheet for cell in row),
                    f'intermediate formula/error: {name}')
    finally:
        workbook.close()


def build(rdf_path, output):
    check_output(rdf_path, output)
    source = read_rdf(rdf_path)
    master = build_master(source)
    write_excel(output, source, master)
    print(f'親書誌={len(source.parents)} 参照={len(source.edges)} 記事={len(master.articles)} 巻号={len(master.books)} 直接目次={len(source.direct)} 主={len(master.main)} 参考警告={len(master.reference_warnings)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rdf',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    build(args.rdf,args.output)
