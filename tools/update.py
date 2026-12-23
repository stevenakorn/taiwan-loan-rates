"""用法: python3 update.py <資料夾> ；資料夾內要有 rates.json monthly.json history.csv policy.json，
以及 raw-rates.txt（rates-js 的輸出）與可省略的 raw-monthly.txt（monthly-js 的輸出）。
任何檢查不過就不改檔案並以代碼 1 結束。"""
import sys,json,re,csv,hashlib,os
D=sys.argv[1];J=lambda f:json.load(open(os.path.join(D,f),encoding='utf8'))
IGN={'326','020','023','092','098'}
def die(m): print('STOP',m); sys.exit(1)
def raw(f):
    t=open(os.path.join(D,f),encoding='utf8').read().replace('\r','').strip().split('\n')
    b='\n'.join(x.strip() for x in t[1:])
    if t[0].strip()!='sha='+hashlib.sha256(b.encode()).hexdigest(): die(f+' 指紋不符，抄寫有誤，請重抄')
    return b.split('\n')
def roc(d):
    if not re.fullmatch(r'\d{7}',d): die('日期格式 '+d)
    return f'{int(d[:3])+1911}/{d[3:5]}/{d[5:]}'
def num(x):
    m=re.fullmatch(r'\d{5}|\d{4}\.',x)
    if not m: die('利率格式 '+x)
    v=round(float(x)/1000,3)
    if not .3<=v<=9: die('利率超出範圍 '+x)
    return v
def dump(f,o):
    s='{\n'+',\n'.join(json.dumps(k,ensure_ascii=False)+':'+('[\n'+',\n'.join(json.dumps(x,ensure_ascii=False,separators=(',',':')) for x in v)+'\n]' if isinstance(v,list) else json.dumps(v,ensure_ascii=False)) for k,v in o.items())+'\n}\n'
    p=os.path.join(D,f);old=open(p,encoding='utf8').read();json.loads(s)
    if s!=old: open(p,'w',encoding='utf8').write(s); print('CHANGED',f)
    return s!=old
old=J('rates.json');mon=J('monthly.json');pol=J('policy.json');L=raw('raw-rates.txt')
asof=roc(L[0].split('=')[1]);post=num(L[1].split('=')[1])
if asof<old['asof']: die(f'資料日 {asof} 比現有 {old["asof"]} 舊')
new={}
for l in L[2:]:
    c,*v=l.split(',')
    if len(v)!=3: die('欄位數 '+l)
    new[c]=[None if not x else [num(x.split('@')[0]),roc(x.split('@')[1])] for x in v]
names={b[0]:b for b in old['banks']};miss=[b[1] for b in old['banks'] if b[0] not in new];extra=[c for c in new if c not in names and c not in IGN]
if len(miss)>3: die('缺少機構過多: '+'、'.join(miss))
rows=[];note=[];hist=[];seen={(r['code'],r['item'],r['rate'],r['effective']) for r in csv.DictReader(open(os.path.join(D,'history.csv'),encoding='utf8'))}
KEY=('quarter','month','base');ZH=('房貸季指標','房貸月指標','基準利率')
if abs(post-old['post2'])>.3: die(f'郵局利率變動過大 {old["post2"]}→{post}')
def add(c,k,v,d):
    if (c,k,f'{v:.3f}',d) not in seen: hist.append(f'{c},{k},{v:.3f},{d},{asof}')
if post!=old['post2']: note.append(f'郵局二年期機動 {old["post2"]:.3f}→{post:.3f}'); add('700','post2',post,asof)
for b in old['banks']:
    n=new.get(b[0])
    if not n: rows.append(b); continue
    for i in range(3):
        o,x=b[3+i],n[i]
        if o and not x: note.append(f'{b[1]} {ZH[i]} 從央行檔案消失，保留舊值'); n[i]=o; continue
        if x:
            if o and abs(o[0]-x[0])>.6: die(f'{b[1]} {ZH[i]} 變動過大 {o[0]}→{x[0]}')
            if x!=o: note.append(f'{b[1]} {ZH[i]} {o[0] if o else "新"}→{x[0]}（{x[1]} 生效）')
            add(b[0],KEY[i],*x)
    rows.append(b[:3]+n)
M=[list(x) for x in mon['months']];P=[list(x) for x in mon['policy']]
if os.path.exists(os.path.join(D,'raw-monthly.txt')):
    for l in raw('raw-monthly.txt'):
        if l.startswith('rate='):
            d,v=l[5:].split(',');d='-'.join(q.zfill(2) for q in d.split('/'));v=float(v)
            if d>P[-1][0]:
                if abs(v-P[-1][1])>.51: die('重貼現率變動過大 '+l)
                note.append(f'重貼現率 {P[-1][1]}→{v}（{d}）'); P.append([d,v]); P.sort()
            continue
        q=l.split(',');r=[int(q[0]),int(q[1])]+[float(z) for z in q[2:]]
        if len(r)!=7 or not all(.5<=z<=9 for z in r[2:]): die('月資料異常 '+l)
        i=next((i for i,z in enumerate(M) if z[:2]==r[:2]),None)
        if i is not None:
            if M[i]!=r: note.append(f'央行修正 {r[0]}/{r[1]} 月資料'); M[i]=r
        elif r[0]*12+r[1]==M[-1][0]*12+M[-1][1]+1: M.append(r); note.append(f'新增 {r[0]}/{r[1]} 月資料，房貸 {r[2]}%')
        else: die('月份不連續 '+l)
a=dump('rates.json',dict(asof=asof,post2=post,banks=rows));b=dump('monthly.json',dict(months=M,policy=P))
if hist: open(os.path.join(D,'history.csv'),'a',encoding='utf8').write('\n'.join(hist)+'\n'); print('CHANGED history.csv',len(hist))
print('資料日',asof,'機構',len(rows))
for x in note: print('NOTE',x)
if miss: print('WARN 缺少',miss)
if extra: print('WARN 新機構代號',extra)
if post!=pol['qingan']['post2']: print('POLICY 郵局利率已變，青安利率試算',[[k,round(post+.555-.5+.125*i,3)] for i,(k,_) in enumerate(pol['qingan']['rates'])],'須對照財政部公告')
if P[-1][0].replace('-','/')>pol['ltvFrom'] : print('POLICY 央行政策利率已變，須核對信用管制與推測區')
