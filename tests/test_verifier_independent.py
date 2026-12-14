import copy, gzip, hashlib, io, json, tempfile, unittest, contextlib, os, sys, zipfile
from pathlib import Path
import shutil
import struct
import zlib
from xml.sax.saxutils import escape, quoteattr
from openpyxl import Workbook
from openpyxl.worksheet.table import Table
import verify as v
import verify_ndl as n
ROOT=Path(__file__).resolve().parents[1]
URL='https://ndlsearch.ndl.go.jp/books/'
PUB='https://yuhikaku.com/list/lawlibrary/B0269'
BOOK='Synthetic Hyakusen'; PARENT=URL+'audit-parent'; COMMENT='61(1)=269:2025.2'
VOLUME='61\u5dfb1\u53f7(\u901a\u53f7269) 2025\u5e742\u6708'; TITLE='Synthetic periodical '+VOLUME
ERA='\u662d\u548c'; COURT='\u6700\u9ad8\u88c1'; KIND='\u5224\u6c7a'; SUCCESS='\u89e3\u6790\u6210\u529f\uff08\u8b66\u544a\u306a\u3057\uff09'; INVALID='\u66a6\u65e5\u4e0d\u6b63\uff08\u539f\u6587\u7dad\u6301\uff09'
CASE1=COURT+ERA+'40.6.30'+KIND; CASE2=COURT+ERA+'40.2.30'+KIND
COMPACT='\u6700\u4e00\u5c0f\u5224\u4ee4\u548c5\u30fb6\u30fb1'; CHAMBER='\u7b2c\u4e00\u5c0f\u6cd5\u5ef7'; REIWA='\u4ee4\u548c'
A,B,C=[URL+'audit-article-'+x for x in 'abc']; RAW1='First case['+CASE1+'] ('+BOOK+' ; category)'; RAW2='Second case['+CASE2+'] ('+BOOK+' ; category)'; RAW3='Index ('+BOOK+' ; index)'
F='volume_issue issue publication_month book_title ndl_book_url ndl_toc_raw toc_heading toc_case_info entry_no court authority era era_year year month day chamber decision_type case_info_parse_status ndl_toc_url yuhikaku_toc_url hanrei_id'.split()
NF=F[:8]+F[9:20]; PFX=[COMMENT,269,'2025-02',BOOK,PARENT]

def dump(obj): return (json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n').encode()
def sha(data):return hashlib.sha256(data).hexdigest()
def record(num,citation,cid):return dict(entry_no=num,toc_case_info=citation,hanrei_id=cid)
def entry(url,num,toc,pub,cases):return dict(ndl_book_url=PARENT,ndl_toc_url=url,entry_no=num,toc=toc,yuhikaku_toc_url=pub,cases=cases)
def fixture():
    rows=[dict(zip(F,PFX+[RAW1,'First case',CASE1,'1',COURT,None,ERA,40,1965,6,30,None,KIND,SUCCESS,A,None,'1001'])),dict(zip(F,PFX+[RAW2,'Second case',CASE2,'2',COURT,None,ERA,40,1965,2,30,None,KIND,INVALID,B,None,None]))]
    for num,cid in [('3\u2460','2001'),('3\u2460','2002'),('3\u2461',None)]:rows.append(dict(zip(F,PFX+[None,'Added case',COMPACT,num,COURT,None,REIWA,5,2023,6,1,CHAMBER,KIND,SUCCESS,None,PUB,cid])))
    entries=[entry(A,'1',None,None,[record('1',None,'1001')]),entry(B,'2',None,None,[record('2',None,None)]),entry(None,'3\u2460\u2461',{'toc_heading':'Added case'},PUB,[record('3\u2460',COMPACT,'2001'),record('3\u2460',COMPACT,'2002'),record('3\u2461',COMPACT,None)])]
    return dict(payload=dict(schema_version=4,data_version=5,creator='piccoripico',license=copy.deepcopy(v.EXPECTED_LICENSE),sources=copy.deepcopy(v.EXPECTED_SOURCES),rows=rows),supplement=dict(data_version=5,entries=entries),main=[[r[k] for k in NF] for r in rows[:2]],books=[PFX[:4]+['記事ラベル末尾の書名表記',3,'記事の巻号表記',None,'audit-parent']],refs=[PFX[:4]+[RAW1,CASE1,A],PFX[:4]+[RAW2,CASE2,B],PFX[:4]+[RAW3,None,C]],raw_refs=[[A,COMMENT,RAW1],[B,COMMENT,RAW2],[C,COMMENT,RAW3]],title=TITLE,extra_bib=False)

def write_wb(path,names,headers,rows,final=False,option=None):
    wb=Workbook();wb.remove(wb.active)
    for i,(name,head,body) in enumerate(zip(names,headers,rows)):
        ws=wb.create_sheet(name); ws.append(head)
        for row in body:ws.append(row)
        if i==0:
            ws.freeze_panes='A2' if option!='unfrozen' else 'A3'
            end='V' if final else 'S'
            ws.add_table(Table(displayName='Contents' if final else 'Primary',ref=f'A1:{end}{len(body)+1 if option!="filter" else len(body)}'))
            if option=='formula':ws['G2']='=1+1'
            if option=='date_style':ws['B2'].number_format='yyyy-mm-dd'
        if final and option=='extra_sheet':wb.create_sheet('Unexpected')
    wb.save(path)

def materialize(root,d,option):
    inputs=root/'inputs';out=root/'dist';inputs.mkdir(parents=True);out.mkdir()
    parts=''.join(f'<d:hasPart r:resource={quoteattr(u)} s:comment={quoteattr(c)} s:label={quoteattr(t)}/>' for u,c,t in d['raw_refs'])
    rdf=(f'<r:RDF xmlns:r="{n.R}" xmlns:n="{n.N}" xmlns:d="{n.D}" xmlns:s="{n.S}"><n:BibResource><d:title>{escape(d["title"])}</d:title><n:volume><r:Description><r:value>{escape(VOLUME)}</r:value></r:Description></n:volume><d:issued>2025</d:issued>{parts}<d:tableOfContents><r:Description><d:title>Direct heading</d:title></r:Description></d:tableOfContents></n:BibResource>' + ('<n:BibResource><d:title>Second conflicting resource</d:title></n:BibResource>' if d['extra_bib'] else '')+f'<n:BibAdminResource r:about={quoteattr(PARENT)}/></r:RDF>').encode()
    raw={'rdf':('ndl.rdf',rdf),'supplement':('supplement.json',dump(d['supplement']))}
    lock={}
    for role,(name,data) in raw.items():
        (inputs/name).write_bytes(data);lock[role]=dict(file=name,bytes=len(data),sha256=sha(data))
    if option=='lock_hash':lock['rdf']['sha256']='0'*64
    if option=='lock_path':lock['rdf']['file']='../ndl.rdf'
    if option=='lock_bool':lock['rdf']['bytes']=True
    (root/'inputs.lock.json').write_bytes(dump(lock))
    if option=='post_lock':(inputs/'ndl.rdf').write_bytes(rdf+b' ')
    parents=[['audit-parent',d['title'],VOLUME,'2025',len(d['raw_refs']),1,PARENT,None]]
    edges=[['audit-parent',i+1,u,c] for i,(u,c,t) in enumerate(d['raw_refs'])]
    direct=[['audit-parent',d['title'],1,'Direct heading',PARENT]]
    heads=[n.HEADERS[name].split('|') for name in n.NAMES]
    write_wb(out/v.INTERMEDIATE,n.NAMES,heads,[d['main'],d['books'],d['refs'],parents,edges,direct])
    p=d['payload'];plain=dump(p)
    if option=='missing_lf':plain=plain[:-1]
    if option=='pretty':plain=(json.dumps(p,ensure_ascii=False,indent=2)+'\n').encode()
    if option=='crlf':plain=plain[:-1]+b'\r\n'
    if option=='utf16':plain=plain.decode().encode('utf-16')
    if option=='bom':plain=b'\xef\xbb\xbf'+plain
    if option=='duplicate_key':plain=plain.replace(b'"schema_version":4',b'"schema_version":4,"schema_version":4',1)
    if option=='nan':plain=plain.replace(b'"schema_version":4',b'"schema_version":NaN',1)
    bio=io.BytesIO()
    with gzip.GzipFile(filename='payload.json' if option=='filename' else '',fileobj=bio,mode='wb',mtime=1 if option=='mtime' else 0,compresslevel=1 if option in ('level1','spoof_level') else 9) as f:f.write(plain)
    packed=bio.getvalue()
    if option=='spoof_level':packed=packed[:8]+b'\x02'+packed[9:]
    if option=='gzip_members':packed+=gzip.compress(b'',compresslevel=9,mtime=0)
    if option=='alternative_encoding':
        compressor=zlib.compressobj(9,zlib.DEFLATED,-15,8,zlib.Z_FIXED)
        packed=bytes.fromhex('1f8b08000000000002ff')+compressor.compress(plain)+compressor.flush()+struct.pack('<II',zlib.crc32(plain),len(plain))
        assert packed!=gzip.compress(plain,compresslevel=9,mtime=0)
    if option=='bad_crc':packed=packed[:-8]+bytes([packed[-8]^1])+packed[-7:]
    if option=='bad_isize':packed=packed[:-4]+bytes([packed[-4]^1])+packed[-3:]
    if option=='truncated_gzip':packed=packed[:-1]
    if option=='invalid_deflate':packed=packed[:10]+bytes([(packed[10]&~6)|6])+packed[11:]
    if option=='padding':packed+=b'\x00'*5
    if option=='trailing':packed+=b'trailing'
    if option=='bad_xfl':packed=packed[:8]+b'\x00'+packed[9:]
    if option=='bad_os':packed=packed[:9]+b'\x03'+packed[10:]
    if option=='nonempty_member':packed+=gzip.compress(plain,compresslevel=9,mtime=0)
    if option=='reserved_flag':packed=packed[:3]+b'\x20'+packed[4:]
    (out/v.NAME).write_bytes(packed)
    manifest=dict(schema_version=4,data_version=5,payload=dict(file=v.NAME,gzip_bytes=len(packed),json_bytes=len(plain),sha256=sha(packed)))
    if option=='manifest_bool':manifest['schema_version']=True
    if option=='manifest_float':manifest['data_version']=5.0
    if option=='manifest_size_float':manifest['payload']['gzip_bytes']=float(len(packed))
    if option=='manifest_hash':manifest['payload']['sha256']='0'*64
    if option=='manifest_extra':manifest['extra']=1
    (out/'manifest.json').write_bytes((json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode() if option=='manifest_pretty' else dump(manifest))
    head=heads[0].copy();head.insert(8,'\u63b2\u8f09\u756a\u53f7');head+=['\u6709\u6590\u95a3Online\u76ee\u6b21URL','hanrei_id\uff08\u88c1\u5224\u6240\u30a6\u30a7\u30d6\u30b5\u30a4\u30c8\uff09']
    write_wb(out/v.EXCEL,[n.NAMES[0]],[head],[[[r.get(k) for k in F] for r in p['rows']]],True,option)
    if option=='extra_file':(out/'extra.txt').write_text('extra')
    if option=='excel_only':
        from openpyxl import load_workbook
        wb=load_workbook(out/v.EXCEL);wb.active['G2']='incorrect';wb.save(out/v.EXCEL)
    return out

# Each tuple is fixed before any execution. OPEN is not a pass/fail assertion.
CASES=[]
def add(id,expect,description,option=None,mut=None):CASES.append(dict(id=id,expect=expect,description=description,option=option,mut=mut))
add('C00','GO','Positive control')
for i,(op,desc) in enumerate([('manifest_bool','Manifest schema bool'),('manifest_float','Manifest data version float equal in value'),('manifest_size_float','Manifest gzip size float equal in value'),('manifest_hash','Manifest wrong digest'),('manifest_extra','Manifest unexpected field'),('duplicate_key','Duplicate JSON key'),('nan','Nonfinite JSON constant'),('mtime','gzip mtime nonzero'),('filename','gzip embedded filename'),('lock_hash','Input lock wrong hash'),('lock_path','Input lock role filename path traversal'),('lock_bool','Input lock byte length bool'),('post_lock','RDF bytes changed after locking'),('formula','Final Excel formula'),('unfrozen','Final Excel wrong freeze'),('filter','Final Excel wrong filter range'),('extra_sheet','Final Excel unexpected sheet'),('extra_file','Unexpected distribution file'),('excel_only','Final Excel cell differs from JSON')],1):add(f'M{i:02}','REJECT',desc,op)
for i,(op,desc) in enumerate([('missing_lf','JSON final LF missing'),('pretty','JSON redundant whitespace'),('crlf','JSON CRLF instead of LF'),('utf16','JSON UTF-16 instead of UTF-8'),('level1','gzip level 1 instead of 9')],1):add(f'F{i:02}','REJECT',desc,op)
add('F06','REJECT','Candidate canonical UTF-8 forbids BOM','bom')
add('M20','REJECT','Unexpected metadata key',mut=lambda d:d['payload'].__setitem__('extra',1))
add('M21','REJECT','Unexpected row field',mut=lambda d:d['payload']['rows'][0].__setitem__('extra',1))
add('M22','REJECT','JSON integer field bool',mut=lambda d:d['payload']['rows'][0].__setitem__('issue',True))
add('M23','REJECT','Leading zero hanrei_id',mut=lambda d:d['payload']['rows'][0].__setitem__('hanrei_id','01001'))
add('M24','REJECT','JSON-only wrong year',mut=lambda d:d['payload']['rows'][0].__setitem__('year',1966))
add('M25','REJECT','JSON output row missing',mut=lambda d:d['payload']['rows'].pop(0))
add('M26','REJECT','Missing source URLs',mut=lambda d:d['payload']['rows'][0].__setitem__('ndl_toc_url',None))
add('M27','REJECT','Reference article missing',mut=lambda d:d['refs'].pop())
add('M28','REJECT','Supplement omits main article',mut=lambda d:(d['supplement']['entries'].pop(0),d['payload']['rows'].pop(0)))
add('M29','REJECT','Declared second slot missing',mut=lambda d:(d['supplement']['entries'][2]['cases'].pop(),d['payload']['rows'].pop()))
add('M30','REJECT','Duplicate same-slot ID',mut=lambda d:(d['supplement']['entries'][2]['cases'][1].__setitem__('hanrei_id','2001'),d['payload']['rows'][3].__setitem__('hanrei_id','2001')))
add('M31','REJECT','Same-slot ID and null coexist',mut=lambda d:(d['supplement']['entries'][2]['cases'][1].__setitem__('hanrei_id',None),d['payload']['rows'][3].__setitem__('hanrei_id',None)))
add('M32','REJECT','Descending same-slot IDs',mut=lambda d:(d['supplement']['entries'][2]['cases'].__setitem__(slice(0,2),list(reversed(d['supplement']['entries'][2]['cases'][:2]))),d['payload']['rows'].__setitem__(slice(2,4),list(reversed(d['payload']['rows'][2:4])))))
add('N01','REJECT','NDL year changed in intermediate and both final formats, raw fixed',mut=lambda d:(d['main'][0].__setitem__(12,1966),d['payload']['rows'][0].__setitem__('year',1966)))
add('N02','REJECT','NDL heading changed in intermediate and both final formats, raw fixed',mut=lambda d:(d['main'][0].__setitem__(6,'Invented heading'),d['payload']['rows'][0].__setitem__('toc_heading','Invented heading')))
def n03(d):
    new=CASE1.replace('40.','41.'); d['main'][0][7]=new;d['main'][0][11]=41;d['main'][0][12]=1966;d['refs'][0][5]=new;d['payload']['rows'][0].update(toc_case_info=new,era_year=41,year=1966)
add('N03','REJECT','NDL citation and year changed consistently, raw fixed',mut=n03)
add('N04','REJECT','Invalid calendar warning removed in intermediate and outputs',mut=lambda d:(d['main'][1].__setitem__(17,SUCCESS),d['payload']['rows'][1].__setitem__('case_info_parse_status',SUCCESS)))
add('N05','REJECT','Raw citation candidate omitted from main, reference citation blanked, supplement and final omitted',mut=lambda d:(d['main'].pop(0),d['refs'][0].__setitem__(5,None),d['supplement']['entries'].pop(0),d['payload']['rows'].pop(0)))
def n06(d):
    for arr in (d['main'],d['refs'],d['books']):
        for r in arr:r[3]='Invented book title'
    for r in d['payload']['rows']:r['book_title']='Invented book title'
add('N06','REJECT','Book title replaced consistently, raw title suffix fixed',mut=n06)
add('N07','REJECT','Intermediate reference count falsely changed',mut=lambda d:d['books'][0].__setitem__(5,999))
add('N08','REJECT','Non-main reference article issue changed',mut=lambda d:d['refs'][2].__setitem__(1,999))
add('R01','REJECT','RDF required hasPart comment absent, input lock and raw sheets coherent',mut=lambda d:d['raw_refs'][0].__setitem__(1,''))
add('R02','REJECT','RDF required parent title empty, lock and raw sheets coherent',mut=lambda d:d.__setitem__('title',''))
add('R03','REJECT','RDF contains two BibResource elements in one RDF record',mut=lambda d:d.__setitem__('extra_bib',True))
add('B01','GO','Fictitious hanrei_id coherently locked in supplement and output; content review outside generation scope',mut=lambda d:(d['supplement']['entries'][0]['cases'][0].__setitem__('hanrei_id','99999999'),d['payload']['rows'][0].__setitem__('hanrei_id','99999999')))
add('B02','GO','ID removed consistently; content review outside generation scope',mut=lambda d:(d['supplement']['entries'][0]['cases'][0].__setitem__('hanrei_id',None),d['payload']['rows'][0].__setitem__('hanrei_id',None)))
add('B03','GO','Supplement-only article removed coherently; completeness of source research outside generation scope',mut=lambda d:(d['supplement']['entries'].pop(),d['payload']['rows'].__delitem__(slice(2,None))))
add('B04','GO','Generation-only boundary: article order follows the fixed supplement; external order truth requires content review',mut=lambda d:(d['supplement']['entries'].reverse(),d['payload']['rows'].__setitem__(slice(None),d['payload']['rows'][2:]+d['payload']['rows'][1:2]+d['payload']['rows'][:1])))


# Additional specification-derived cases, including independent RDF input checks.
add('R04','REJECT','Blank required article label',mut=lambda d:d['raw_refs'][0].__setitem__(2,''))
add('R05','REJECT','Whitespace-only required parent title',mut=lambda d:d.__setitem__('title','  '))
add('N09','REJECT','Intermediate main court changed and copied to output',mut=lambda d:(d['main'][0].__setitem__(8,'Invented court'),d['payload']['rows'][0].__setitem__('court','Invented court')))
add('N10','REJECT','Reference book source basis changed',mut=lambda d:d['books'][0].__setitem__(4,'Invented basis'))
add('N11','REJECT','Reference book issue source basis changed',mut=lambda d:d['books'][0].__setitem__(6,'Invented basis'))
add('N12','REJECT','Reference book series marker changed',mut=lambda d:d['books'][0].__setitem__(7,'百選'))
add('N13','REJECT','Reference article order changed',mut=lambda d:d['refs'].reverse())
add('N14','REJECT','Intermediate main row order changed',mut=lambda d:d['main'].reverse())
add('F07','REJECT','Manifest contains noncanonical formatting','manifest_pretty')
add('F08','REJECT','Concatenated gzip members','gzip_members')
add('F09','REPRO_REJECT','Level-1 compressed bytes with level-9 XFL byte: reject in same-environment reproducibility','spoof_level')
add('G01','GO','Valid alternate level-9 DEFLATE encoding with canonical header and identical content','alternative_encoding')
for ident,option,desc in [
    ('G02','bad_crc','Invalid CRC32'),('G03','bad_isize','Invalid ISIZE'),
    ('G04','truncated_gzip','Truncated gzip trailer'),('G05','invalid_deflate','Invalid DEFLATE block type'),
    ('G06','padding','Trailing zero padding'),('G07','trailing','Trailing nonzero bytes'),
    ('G08','bad_xfl','Wrong XFL'),('G09','bad_os','Wrong OS byte'),
    ('G10','nonempty_member','Second nonempty gzip member'),('G11','reserved_flag','Reserved header flag')]:
    add(ident,'REJECT',desc,option)

add('X01','REJECT','Integer Excel cell presented as date','date_style')

# Predetermined failure markers; no unrelated earlier rejection earns a pass.
REASONS = {
 'M01':'manifest_contract','M02':'manifest_contract','M03':'manifest_contract','M04':'manifest_contract','M05':'manifest_contract',
 'M06':'duplicate JSON key','M07':'NaN','M08':'gzip_header','M09':'gzip_header',
 'M10':'fixed_input','M11':'input_lock_role_name','M12':'input_lock_types','M13':'fixed_input',
 'M14':'数式混入','M15':'release workbook layout','M16':'release workbook filter','M17':'release workbook sheets','M18':'distribution_files','M19':'release workbook values',
 'M20':'metadata_contract','M21':'exact_columns','M22':'field_type','M23':'hanrei_id_value','M24':'row field source match','M25':'row field source match','M26':'source_url_present','M27':'reference','M28':'NDL main coverage','M29':'slot coverage','M30':'public_key_unique','M31':'same-slot IDs','M32':'same-slot IDs',
 'F01':'json_canonical','F02':'json_canonical','F03':'json_canonical','F04':'json_canonical','F05':'gzip_header','F06':'json_canonical','F07':'manifest_canonical','F08':'gzip_stream','F09':'reproduction_gzip',
 'G02':'gzip_stream','G03':'gzip_stream','G04':'gzip_stream','G05':'gzip_stream','G06':'gzip_stream','G07':'gzip_stream','G08':'gzip_header','G09':'gzip_header','G10':'gzip_stream','G11':'gzip_header',
 'N01':'main derivation','N02':'main derivation','N03':'reference derivation','N04':'main derivation','N05':'reference derivation','N06':'book derivation','N07':'book derivation','N08':'reference derivation','N09':'main derivation','N10':'book derivation','N11':'book derivation','N12':'book derivation','N13':'reference derivation','N14':'main derivation',
 'R01':'RDF article required','R02':'RDF parent title','R03':'RDF record cardinality','R04':'RDF article required','R05':'RDF parent title','X01':'Excel date type',
}

class IndependentVerifierTests(unittest.TestCase):
    def test_contract(self):
        for case in CASES:
            with self.subTest(case=case['id'], description=case['description']):
                with tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp); data=fixture()
                    if case['mut']:case['mut'](data)
                    out=materialize(root,data,case['option'])
                    if case['expect'] in ('GO','REPRO_REJECT'):
                        with contextlib.redirect_stdout(io.StringIO()):
                            result=v.verify(root,out)
                        self.assertEqual(result['result'],'GO_GENERATION_ONLY')
                        if case['expect']=='REPRO_REJECT':
                            repeat=root/'repeat'
                            shutil.copytree(out,repeat)
                            with self.assertRaisesRegex(AssertionError,REASONS[case['id']]):
                                v.verify_reproducibility(root,out,repeat)
                    else:
                        with contextlib.redirect_stdout(io.StringIO()):
                            with self.assertRaises((AssertionError,ValueError)) as failure:
                                v.verify(root,out)
                        self.assertIn(REASONS[case['id']],str(failure.exception))

    def test_reproducibility(self):
        # Two independent fixtures use the same locked input; layout changes are not hidden by equal JSON.
        for option, reason in [(None,None),('same_path','reproduction_distinct'),
                               ('alternative_encoding','reproduction_gzip'),('spoof_level','reproduction_gzip'),
                               ('hidden_reference','reproduction_workbook'),('bad_crc','gzip_stream')]:
            with self.subTest(option=option), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                first=materialize(root,fixture(),None)
                second=materialize(root/'independent',fixture(),option)
                if option=='same_path':second=first
                if option=='hidden_reference':
                    from openpyxl import load_workbook
                    wb=load_workbook(second/v.INTERMEDIATE)
                    try:
                        wb.worksheets[1].sheet_state='hidden'
                        wb.save(second/v.INTERMEDIATE)
                    finally:
                        wb.close()
                with contextlib.redirect_stdout(io.StringIO()):
                    if reason is None:
                        result=v.verify_reproducibility(root,first,second)
                        self.assertEqual(result['result'],'GO_REPRODUCIBILITY')
                    else:
                        with self.assertRaisesRegex(AssertionError,reason):
                            v.verify_reproducibility(root,first,second)

if __name__=='__main__':unittest.main()
