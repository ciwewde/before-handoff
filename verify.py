"""Verify stored traces in place or stage a clean local run. Standard library, Python 3.11+."""
import argparse, csv, hashlib, importlib.util, io, json, os, re, shutil, sys, tempfile
from pathlib import Path
from statistics import median

BASE = Path(__file__).resolve().parent
def require(ok, msg):
    if not ok: raise RuntimeError(msg)
def encoded(value):
    return json.dumps(value, ensure_ascii=False, indent=2)+'\n'
def digest(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()
def write(p,s):
    with p.open('x', encoding='utf-8', newline='') as f: f.write(s)
def template():
    html=(BASE/'review.html').read_text(encoding='utf-8')
    parts=re.findall(r'(<script type="application/json" id="bundle">)(.*?)(</script>)',html,re.S)
    require(len(parts)==1,'bundle element missing')
    before,payload,after=parts[0]
    return html.replace(before+payload+after,before+'@@DATA@@'+after),json.loads(payload)
def stage(folder,data,replay):
    root=folder/'project'
    for d in [root,folder/'evidence',folder/'sandbox_tmp']: d.mkdir()
    for name in ['run.mjs','manifest.json','review.py']:shutil.copyfile(BASE/name,root/name)
    write(root/'review-template.html',template()[0])
    write(root/'cases.json',encoded(data['cases']))
    if replay:write(folder/'evidence'/'trace.json',json.dumps(data['trace'],ensure_ascii=False,separators=(',',':'))+'\n')
    return root
def load_module(root):
    spec=importlib.util.spec_from_file_location('review_local',root/'review.py')
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def audit(mode,data,folder=None):
    from copy import deepcopy
    with tempfile.TemporaryDirectory() as temp:
        if folder:
            root=folder/'project'
            for f in ['review.py','run.mjs','manifest.json']:
                require((BASE/f).read_bytes()==(root/f).read_bytes(),'staged source differs')
        else:root=stage(Path(temp),data,True)
        worker=load_module(root)
        src,trace=worker.load(),worker.read(worker.TRACE)
        require(src==data['cases'],'test inputs differ')
        require(worker.hash_file(worker.IN)==data['checks']['case_sha256'],'unexpected case bytes')
        rows=worker.merge(src,trace)
        key=data['labels']
        require(set(key)=={x['case'] for x in rows} and len(key)==len(rows),'IDs differ')
        if not folder:
            checks=worker.deliver(src)
            require(checks==data['checks'],'stored file digest differs')
            if mode=='main':
                require(template()[1]==rows and worker.REPORT.read_bytes()==(BASE/'review.html').read_bytes(),'published HTML differs')
        else:
            checks=worker.read(worker.CHECKS)
            for name,path in [('case',worker.IN),('trace',worker.TRACE),('html',worker.REPORT),('csv',worker.QUEUE)]:
                require(checks[name+'_sha256']==worker.hash_file(path),'output bytes differ')
            actual=json.loads(re.search(r'<script type="application/json" id="bundle">(.*?)</script>',worker.REPORT.read_text(encoding='utf-8'),re.S)[1])
            require(rows==actual,'report did not match the fresh trace')
        labels={cid:(item[0] if mode=='main' else item) for cid,item in key.items()}
        money={cid:(('matched' if v[2] in ['split','exact'] else v[2]),v[3]) for cid,v in key.items()} if mode=='main' else {cid:('matched',19900) for cid in key}
        def check_amounts(batch):
            for row in batch:
                require(money[row['case']]==(row['state'],row['net']) and row['action']=='REVIEW_ONLY','ledger differs for '+row['case'])
        check_amounts(rows)
        with worker.QUEUE.open(encoding='utf-8-sig',newline='') as f: records=list(csv.reader(f))[1:]
        require([r[0] for r in records]==[r['case'] for r in sorted(rows,key=lambda x:x['level'])],'export order')
        for rec in records:
            state,value=money[rec[0]]
            require(rec[-1]=='REVIEW_ONLY' and rec[4]==('' if value is None else str(value)) and rec[5]==state,'CSV differs')
            require(not re.match(r'^[\s\ufeff]*[=+@＝＋＠－-]',rec[9]),'unsafe CSV')
        for tag in 'ABCD?':
            edited=deepcopy(trace)
            for m in edited['rows']:m['model']=tag
            changed=worker.merge(src,edited)
            check_amounts(changed)
            if tag=='?': require(all(x['level']==0 for x in changed),'abstention error')
        for n in range(5):
            b,t=deepcopy(src),deepcopy(trace)
            if n==0:t['rows'][0]['model']='OK'
            if n==1:t['rows'].pop()
            if n==2:t['rows'][1]=t['rows'][0]
            if n==3:t['inputs']='changed'
            if n==4:b['orders'][0]['message']='tampered'
            try:worker.merge(b,t)
            except ValueError:continue
            raise RuntimeError('Bad trace passed')
        for q in ['=2+2','   =1','+123','@cmd','－1','\t＝1','0000123']:
            require(worker.safe(q).startswith("'"),'CSV guard')
        times=sorted(x['wall'] for x in rows)
        important={cid for cid,a in labels.items() if a=='A' or (a in 'BC' and money[cid][0]!='matched')}
        top=lambda ordered:len(important&{r['case'] for r in ordered[:12]})
        print(mode,len(rows),'records,',len(src['ledger']),'ledger rows, all amounts verified,',len(rows)*5,'changed classifications, 5 bad traces rejected')
        print('Inference subprocesses incl. reload, ms: total',sum(times),'median',median(times),'p95',times[(95*len(times)+99)//100-1])
        print('Priority cases',len(important),'in first 12 unsorted',top(rows))
        for col in ['kw','model','alert']:
            flags={r['case'] for r in rows if (bool(r[col]) if col=='alert' else r[col]=='A')}
            actual={c for c,a in labels.items() if a=='A'}
            print(col,'risk detected',len(actual&flags),'/',len(actual),'extra flags',len(flags-actual),'missed',sorted(actual-flags))
            if col=='alert': continue
            good=sum(r[col]==labels[r['case']] for r in rows)
            f1=[]
            for a in 'ABCD':
                tp=sum(r[col]==a==labels[r['case']] for r in rows)
                f1.append(2*tp/(sum(r[col]==a for r in rows)+sum(v==a for v in labels.values())))
            sorted_rows=sorted(rows,key=lambda r:worker.rank(r[col],r['state']))
            print(col,'correct',good,'macro F1',round(sum(f1)/len(f1),4),'priority in first 12',top(sorted_rows))
            print('Errors',', '.join(r['case']+' '+labels[r['case']]+'>'+r[col] for r in rows if r[col]!=labels[r['case']]))
        print('PASS')

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group()
    group.add_argument('--stage',choices=['main','stress'])
    group.add_argument('--check',choices=['main','stress'])
    args=cli.parse_args()
    raw=json.loads((BASE/'records.json').read_text(encoding='utf-8'))
    if args.stage:
        folder=BASE/('local-'+args.stage)
        folder.mkdir(mode=0o700)
        stage(folder,raw[args.stage],False)
        print('Synthetic inputs staged in',folder.name+'. No downloads. No model started.')
    elif args.check:
        audit(args.check,raw[args.check],BASE/('local-'+args.check))
    else:
        for mode in ['main','stress']:audit(mode,raw[mode])

if __name__=='__main__': main()
