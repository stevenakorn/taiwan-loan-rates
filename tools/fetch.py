"""從央行公開資料抓利率，寫成 update.py 要的格式。用法: python3 tools/fetch.py <輸出資料夾>"""
import sys,re,io,csv,html,hashlib,urllib.request,zipfile,os
from xml.etree import ElementTree as ET
from urllib.parse import urljoin
D=sys.argv[1]
def get(u):
    r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (loan-rate-site; daily update)','Accept':'*/*'})
    return urllib.request.urlopen(r,timeout=90).read()
def save(f,rows):
    b='\n'.join(rows); open(os.path.join(D,f),'w',encoding='utf8').write('sha='+hashlib.sha256(b.encode()).hexdigest()+'\n'+b)
# 每日牌告：先用 CSV，失敗或空白才用 API（API 偶爾會回傳空白）
def from_csv():
    t=get('https://www.cbc.gov.tw/public/data/OpenData/Rate.csv').decode('utf-8-sig')
    return [[c.strip() for c in r] for r in csv.reader(io.StringIO(t)) if len(r)>=14 and r[0].strip().isdigit()]
def from_api():
    t=get('https://cpx.cbc.gov.tw/api/OpenData/DataSet?set_id=9464&index=0').decode('utf-8-sig')
    return [[html.unescape(m[1] or '').strip() for m in re.findall(r'<Key>(.*?)</Key><Value(?:>(.*?)</Value>|[^>]*/>)',x)] for x in t.split('<ArrayOfKeyValueOfstringstring>')[1:]]
R=[]
for name,f in (('CSV',from_csv),('API',from_api)):
    try: R=f()
    except Exception as e: print('WARN',name,repr(e))
    print(name,len(R),'筆')
    if len(R)>=1000: break
if len(R)<1000: sys.exit(f'STOP 央行資料筆數異常 {len(R)}')
B={};K={'61':0,'73':1,'62':2};post=''
for r in R:
    if '郵政' in r[2] and r[3]=='40' and r[5]=='00720' and r[8]=='00000': post=r[13]
    if r[3] in K: B.setdefault(r[1][:3],['','',''])[K[r[3]]]=(r[13] or r[12])+'@'+r[10]
save('raw-rates.txt',['asof='+R[0][0],'post2='+post]+[k+','+','.join(B[k]) for k in sorted(B)])
print('每日牌告',R[0][0],len(R),'筆')
# 每月新承做利率與重貼現率；失敗不影響每日更新
try:
    base='https://www.cbc.gov.tw';link=None
    for p in ('/tw/lp-302-1.html','/tw/lp-302-1-2-20.html','/tw/lp-302-1-3-20.html'):
        for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>',get(base+p).decode('utf8'),re.S):
            h=re.search(r'href="([^"]+)"',m[1])
            if h and '五大銀行新承做放款平均利率' in m[1]+m[2]: link=urljoin(base+p,html.unescape(h[1])); break
        if link: break
    pg=get(link).decode('utf8')
    x=next(h[1] for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>',pg,re.S) for h in [re.search(r'href="([^"]*dl-[^"]+)"',m[1])] if h and re.search('xlsx',m[1]+m[2],re.I))
    z=zipfile.ZipFile(io.BytesIO(get(urljoin(link,html.unescape(x)))));N='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    ss=[''.join(t.text or '' for t in s.iter(N+'t')) for s in ET.fromstring(z.read('xl/sharedStrings.xml')).iter(N+'si')]
    M='JanFebMarAprMayJunJulAugSepOctNovDec';y=0;out=[]
    for r in ET.fromstring(z.read('xl/worksheets/sheet1.xml')).iter(N+'row'):
        c={}
        for q in r.iter(N+'c'):
            v=q.find(N+'v')
            if v is not None: c[re.sub(r'\d','',q.get('r'))]=ss[int(v.text)] if q.get('t')=='s' else v.text
        k=re.sub(r'[^\d\s]','',c.get('A','')).split();e=c.get('N','').strip()[:3];i=M.find(e) if len(e)==3 else -1
        if len(k)==2 and int(k[0])>80: y=int(k[0])+1911
        if y and i>=0 and i%3==0 and c.get('C'): out.append(','.join([str(y),str(i//3+1)]+[f'{float(c[w]):.3f}' for w in 'CEGIL']))
    rate=[]
    for tr in re.findall(r'<tr.*?</tr>',get(base+'/tw/lp-640-1.html').decode('utf8'),re.S):
        td=[re.sub(r'<[^>]+>|\s','',html.unescape(t)) for t in re.findall(r'<td.*?</td>',tr,re.S)]
        if td and re.fullmatch(r'\d{4}/\d+/\d+',td[0]): rate.append(f'rate={td[0]},{float(td[1]):.3f}')
    assert out and rate
    save('raw-monthly.txt',out[-3:]+rate[:3]);print('每月資料',out[-1],rate[0])
except Exception as e: print('WARN 每月資料略過:',repr(e))
