"""Rebuild the optional two-turn experiment. Python 3.11+, standard library only.

From the extracted repository run python3 -I -B threads.py to audit without a
model. For fresh inference run with --stage and use local-threads as the
working directory instead of local-main in the README. Run --check afterward.
The additional run is separate from both single-message evaluations.
"""
import argparse, hashlib, importlib.util, json, re, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def check(ok, message):
    if not ok: raise ValueError(message)

def module(path):
    spec=importlib.util.spec_from_file_location('local_verify',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def trials(pairs):
    check(len(pairs)==12,'Expected 12 designed pairs')
    orders,ledger,index=[],[],[]
    for j,(num,kind,a,b,c,d) in enumerate(pairs):
        check(num==f'{j+1:02d}' and kind==('early' if j<8 else 'late' if j<10 else 'split'),'Pair order changed')
        check((a==c and b!=d) if kind=='late' else (a!=c and b==d),'Pair control changed')
        for q in range(2):
            # Alternate ordering. The classifier receives the message only.
            member=(q+j)%2
            x,y=[(a,b),(c,d)][member]
            index.append((num+('a' if q==0 else 'b'),kind,member==0))
            for m in (x,y,x+'　'+y):
                idx=f'T{len(orders)+1:02d}'
                orders.append(dict(case=idx,shop='纸桥',order='B'+idx,due='216.00',message=m))
                for suffix in ['a','b']:
                    ledger.append(dict(shop='纸桥',order='B'+idx,txn=idx+suffix,amount='108.00',state='posted'))
    return dict(orders=orders,ledger=ledger), index

def menu(rows,index):
    out=[]
    for j,(name,kind,gold) in enumerate(index):
        block=rows[3*j:3*j+3]
        first,last,joint=(bool(r['alert']) for r in block)
        decisions=[last,first or last,joint,first or last or joint]
        for row in block:
            check(row['net']==row['due']==21600 and row['state']=='matched','Ledger mismatch')
            check(row['action']=='REVIEW_ONLY' and len(row['entries'])==2,'Unexpected action')
            check(all(e['cents']==10800 and e['posted'] and not e['repeat'] for e in row['entries']),'Unexpected posting')
        out.append(dict(name=name,kind=kind,risky=gold,flags=decisions,reasons=[r['alert'] for r in block]))
    return out

def score(out):
    for k,title in enumerate(('latest','either','joined','union')):
        flagged=[r for r in out if r['flags'][k]]
        misses=[r['name'] for r in out if r['risky'] and not r['flags'][k]]
        other=[r['name'] for r in flagged if not r['risky']]
        both=sum(all(z['flags'][k]==z['risky'] for z in out[j:j+2]) for j in range(0,len(out),2))
        sub=[sum(z['risky'] and z['kind']==kind for z in flagged) for kind in ('early','late','split')]
        print(title,'risk',12-len(misses),'/12, benign',len(other),'/12, exact pairs',both,'/12')
        print('  Risk found (early/8, late/2, split/2):',sub,'misses:',misses,'extra warnings:',other)

def read_doc():
    text=(ROOT/'docs'/'threads.html').read_text(encoding='utf-8')
    payload=re.findall(r'<script type="application/json" id="trial">(.*?)</script>',text,re.S)
    check(len(payload)==1,'Missing trial data')
    return json.loads(payload[0])

def evaluate(base,archive,staged=None):
    v=module(base/'verify.py')
    src,index=trials(archive['pairs'])
    check(v.digest(v.encoded(src))==archive['checks']['case_sha256'],'Recorded inputs differ')
    data={'cases':src,'trace':archive['trace']}
    with tempfile.TemporaryDirectory() as tmp:
        if staged is None:
            proj=v.stage(Path(tmp),data,True)
        else:
            proj=staged/'project'
            for name in ['review.py','manifest.json','run.mjs']:
                check((proj/name).read_bytes()==(base/name).read_bytes(),'Different skill or host')
        m=v.load_module(proj)
        payload=m.load()
        check(payload==src,'Input set changed')
        trace=m.read(m.TRACE)
        check(trace['model']==archive['trace']['model'] and trace['revision']==archive['trace']['revision'],'Wrong model')
        check(trace['args']==archive['trace']['args'] and trace['harness']==archive['trace']['harness'],'Runtime arguments or Harness changed')
        rows=m.merge(src,trace)
        if staged is None:
            checks=m.deliver(src)
            check(checks==archive['checks'],'One or more stored artifacts differ')
        else:
            checks=m.read(m.CHECKS)
            for name,path in [('case',m.IN),('trace',m.TRACE),('html',m.REPORT),('csv',m.QUEUE)]:
                check(m.hash_file(path)==checks[name+'_sha256'],'Run digest mismatch')
        page=m.REPORT.read_text(encoding='utf-8')
        items=json.loads(re.search(r'<script type="application/json" id="bundle">(.*?)</script>',page,re.S)[1])
        check(items==rows,'Browser payload changed')
        check(checks['messages']==72 and checks['ledger_rows']==144 and checks['review_only']==72,'Unexpected batch size')
        return menu(rows,index)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--stage',action='store_true')
    action.add_argument('--check',action='store_true')
    args=parser.parse_args()
    a=read_doc()
    folder=ROOT/'local-threads'
    if args.stage:
        folder.mkdir(mode=0o700)
        module(ROOT/'verify.py').stage(folder,{'cases':trials(a['pairs'])[0]},False)
        print('Staged 72 synthetic inputs. Continue as in README using local-threads.')
        return
    out=evaluate(ROOT,a,folder if args.check else None)
    if not args.check: check(a['results']==out,'Viewer results differ from replay')
    score(out)
    print('PASS: 24 conversations, 72 views, 144 synthetic postings, review only.')

if __name__=='__main__': main()
