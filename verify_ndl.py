"""Independent NDL RDF/XLSX source inspection, with no builder imports."""
from pathlib import PurePosixPath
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
    return url.split('#')[0].rsplit('/',1)[-1]


def raw_data(path):
    text = re.sub(r'<\?xml[^?]*\?>','',path.read_text(encoding='utf-8-sig'))
    doc = minidom.parseString('<root>'+text+'</root>')
    parents, articles, edges, direct = {}, {}, [], []
    for entry in doc.getElementsByTagNameNS(R,'RDF'):
        bib = local_children(entry,N,'BibResource')[0]
        admin = local_children(entry,N,'BibAdminResource')[0]
        url = admin.getAttributeNS(R,'about'); pk = key(url)
        volume_nodes = local_children(bib,N,'volume')
        vol = field(local_children(volume_nodes[0],R,'Description')[0],R,'value') if volume_nodes else ''
        title = field(bib,D,'title'); issued = field(bib,D,'issued')
        refs = local_children(bib,D,'hasPart')
        contents = [field(desc,D,'title') for toc in local_children(bib,D,'tableOfContents') for desc in local_children(toc,R,'Description') if local_children(desc,D,'title')]
        rights = local_children(admin,N,'rights')
        need(pk not in parents, f'duplicate parent {pk}')
        parents[pk] = [pk,title,vol,issued,len(refs),len(contents),url,rights[0].getAttributeNS(R,'resource') if rights else '']
        for i, ref in enumerate(refs,1):
            au = ref.getAttributeNS(R,'resource'); ak=key(au)
            val = (ref.getAttributeNS(S,'comment'),ref.getAttributeNS(S,'label'),au)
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
                    if cell_type=='s' and value is not None: value=shared[int(value)]
                    elif cell_type=='inlineStr': value=''.join(t.text or '' for t in cell.findall('.//m:t',NS))
                    elif cell_type=='n' and value not in (None,''):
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
    reference = indexed(sheets[NAMES[2]][1:], 'reference', 'G')
    main = indexed(sheets[NAMES[0]][1:], 'main', 'S')
    require(set(reference) == {article[2] for article in articles.values()}, 'reference coverage')
    require(set(main) == {url for url, row in reference.items() if row.get('F')}, 'main coverage')
    edge_set = {(parent, article) for parent, _, article, _ in edges}
    parent_urls = {row[6]: key for key, row in parents.items()}
    for article_key, (_, title, url) in articles.items():
        ref = reference[url]
        require(ref.get('E') == title and ref.get('G') == url, f'article raw: {article_key}')
        if url in main:
            row = main[url]
            require(row.get('F') == title and row.get('S') == url, f'main raw: {article_key}')
            require((parent_urls.get(row.get('E')), article_key) in edge_set, f'main parent: {article_key}')
            require(all(row.get(a) == ref.get(b) for a, b in zip('ABCDH', 'ABCDF')), f'main reference: {article_key}')
            verify_era_correction(row)
    verify_layout(workbook, len(main))
    return sheets, parents, articles, edge_set
