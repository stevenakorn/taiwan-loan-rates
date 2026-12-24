"""抓聯徵中心、集保結算所、銀行局的公開資料，寫成 data/market.json 與 data/prepay.json。
用法: python3 tools/extra.py <data 資料夾>。每個來源各自檢查，不合格就保留舊資料，不影響其他來源。"""
import sys,os,re,io,csv,json,time,datetime,urllib.request
D=sys.argv[1] if len(sys.argv)>1 else 'data'
JCIC='https://www.jcic.org.tw/openapi/api/';TDCC='https://openapi.tdcc.com.tw/v1/opendata/'
BANK='https://www.banking.gov.tw/webdowndoc?file=/stat/itopendata/banking11828.csv'
def get(u):
    for k in range(3):
        try:
            r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (loan-rate-site; daily update)','Accept':'application/json, text/csv, */*'})
            return urllib.request.urlopen(r,timeout=60).read()
        except Exception:
            if k==2: raise
            time.sleep(5)
def rows(u): return [{k.strip('\ufeff'):(v or '').replace('\u3000','').strip() for k,v in r.items()} for r in json.loads(get(u).decode('utf-8-sig'))]
def need(c,m):
    if not c: raise ValueError(m)
def val(x,lo,hi):
    v=float(x);need(lo<=v<=hi,f'數值超出範圍 {x}');return v
def load(f):
    try: return json.load(open(os.path.join(D,f),encoding='utf8'))
    except FileNotFoundError: return {}
def save(f,o):
    p=os.path.join(D,f);s='{\n'+',\n'.join(json.dumps(k)+':'+json.dumps(v,ensure_ascii=False,separators=(',',':')) for k,v in o.items())+'\n}\n'
    if not os.path.exists(p) or open(p,encoding='utf8').read()!=s: open(p,'w',encoding='utf8').write(s);print('CHANGED',f)
def ym(r): return (int(r['年']),int(r['月']))
def col(r,k): return next(v for q,v in r.items() if k in q)
def pick(api,key,rate,num=None,amt=None,lo=.5,hi=20,least=5):
    """最新一月與去年同月。回傳 [年,月], [[類別, 人數, 平均每人萬元, 利率, 去年同月利率]]"""
    R=rows(JCIC+api);t=max(map(ym,R));old={col(r,key):r for r in R if ym(r)==(t[0]-1,t[1])};out=[]
    for r in R:
        if ym(r)!=t: continue
        k=col(r,key);n=int(col(r,num));need(n>=0,'人數');o=old.get(k)
        if n==0: continue
        out.append([k,n,round(float(col(r,amt))/n/10),round(val(col(r,rate),lo,hi),3),round(val(col(o,rate),lo,hi),3) if o else None])
    need(len(out)>=least,f'{api} 只有 {len(out)} 筆');return list(t),out
def mort():
    a=dict(rate='平均利率',num='人數',amt='授信餘額')
    t,loc=pick('NewMortgage_Location','縣市',least=18,**a);t2,ins=pick('NewMortgage_Institution','會員分類',least=4,**a);t3,age=pick('NewMortgage_Age','年齡',**a)
    need(t==t2==t3,'房貸三張表的月份不一致')
    for x in loc+ins: x[0]=re.sub(r'^[A-Z]','',x[0])
    need(any(x[0]=='全體銀行' for x in ins),'缺全體銀行');return {'ym':t,'loc':loc,'inst':ins,'age':age}
def credit():
    t,a=pick('Credit_New_Age','年齡','平均利率','總人數','總金額');return {'ym':t,'age':a}
def car():
    t,a=pick('Auto_New_Age','年齡','平均利率','總人數','總金額');return {'ym':t,'age':a}
def ltv():
    R=rows(JCIC+'Housingloan_Gender_Flow');t=max(map(ym,R));o=[t,(t[0]-1,t[1])];z=[]
    for q in o:
        S=[r for r in R if ym(r)==q];need(len(S)==2,'核貸成數應有兩列');n=[int(r['樣本數']) for r in S];w=lambda k:sum(float(col(r,k))*m for r,m in zip(S,n))/sum(n)
        z.append([round(val(w('算術平均'),30,95),1),round(w('平均鑑估值')/10),sum(n)])
    return {'ym':list(t),'now':z[0],'old':z[1]}
T=[10,20,30,60,90,120,150,180,365]
def taibir():
    o={}
    for n,k in (('2-19','p'),('2-20','s')):
        R=sorted(rows(TDCC+n),key=lambda r:r['資料日期']);need(len(R)>=15,'TAIBIR 筆數不足')
        f=lambda r:[round(val(next(v for q,v in r.items() if q.startswith(f'{t}天期')),.05,12),4) for t in T]
        o[k]=f(R[-1]);o[k+'0']=f(R[0]);d=[f'{x[:4]}/{x[4:6]}/{x[6:]}' for x in (R[-1]['資料日期'],R[0]['資料日期'])]
        need(o.setdefault('d',d)==d,'初級與次級日期不一致')
    return {'asof':o['d'][0],'from':o['d'][1],'days':T,**{k:o[k] for k in ('p','p0','s','s0')}}
def prepay():
    b=get(BANK)
    try: t=b.decode('utf-8-sig')
    except UnicodeDecodeError: t=b.decode('big5',errors='replace')
    R=[r for r in csv.reader(io.StringIO(t)) if len(r)==8 and r[0].strip().isdigit()];need(len(R)>=30,f'違約金表只有 {len(R)} 家，內容開頭 {t[:120]!r}')
    c=lambda s:re.sub(r'\s*\n\s*','\n',s.replace('\r','').strip())
    return {'asof':max('/'.join(x.strip() for x in r[5:8]) for r in R),'banks':[[r[1].strip()]+[c(x) for x in r[2:5]] for r in R]}
M=load('market.json')
for k,f in (('mort',mort),('credit',credit),('car',car),('ltv',ltv),('taibir',taibir)):
    try:
        v=f();o=M.get(k);key=lambda x:x.get('ym') or x.get('asof');need(not o or key(v)>=key(o),'比現有資料舊')
        M[k]=v;print('OK',k,key(v))
    except Exception as e: print('::warning::'+k,'保留舊資料:',repr(e)[:300])
if M: save('market.json',M)
try:
    v=prepay();o=load('prepay.json');need(not o or v['asof']>=o['asof'],'比現有資料舊');save('prepay.json',v);print('OK prepay',v['asof'],len(v['banks']))
except Exception as e: print('::warning::prepay 保留舊資料:',repr(e)[:300])
# 太久沒更新才讓流程顯示失敗，提醒網站主人
now=datetime.date.today();bad=[k for k in ('mort','credit','car','ltv','taibir') if k not in M]
if 'taibir' in M and (now-datetime.date(*map(int,M['taibir']['asof'].split('/')))).days>20: bad.append('taibir 過舊')
if 'mort' in M and (now.year-M['mort']['ym'][0])*12+now.month-M['mort']['ym'][1]>9: bad.append('mort 過舊')
if bad: sys.exit('STOP 需要檢查: '+'、'.join(bad))
