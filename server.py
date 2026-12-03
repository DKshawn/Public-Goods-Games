"""Local public goods laboratory. Python 3.10+ standard library."""
import hashlib
import json
import os
import random
import secrets
import sqlite3
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from game import admit, exchange, require, responses, settle, start, vote

ROOT=Path(__file__).resolve().parent
DATA=Path(os.getenv('PG_DATA',ROOT/'private'))
DATA.mkdir(mode=0o700,exist_ok=True)
KEY=os.getenv('PG_HOST_KEY') or secrets.token_urlsafe(24)
MODES=('demo','practice','formal')
FIELDS=('responsible','ethics','payment','contact','retention','withdrawal')

def approval():
    path=DATA/'approval.json'
    return json.loads(path.read_text()) if path.exists() else {}

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def database(mode):
    require(mode in MODES,'モードが無効です')
    db=sqlite3.connect(DATA/(mode+'.sqlite'),timeout=30)
    db.execute('create table if not exists rooms(code primary key, state text)')
    db.execute('create table if not exists rounds(code, n integer, data text, primary key(code,n))')
    return db

def history(db,code):
    return [r for (v,) in db.execute('select data from rounds where code=? order by n',(code,)) for r in json.loads(v)]

def dispatch(d,key):
    mode=d.get('mode','practice')
    op=d.get('op')
    if op=='info':
        cfg=approval() if mode=='formal' else {}
        return {k:cfg.get(k) for k in FIELDS}
    host=secrets.compare_digest(key.encode(),KEY.encode())
    if op in ('create','host','advance','pause','resume','export'):
        if not host: raise PermissionError
    with closing(database(mode)) as db,db:
        db.execute('begin immediate')
        code=d.get('code','')
        if op in ('create','demo'):
            require((op=='demo')==(mode=='demo'),'入口が異なります')
            if mode=='formal':
                a=approval()
                require(a.get('approved') is True and all(isinstance(a.get(k),str) and a[k].strip() for k in FIELDS),'正式実施は承認待ちです')
            size=30 if mode=='demo' else d.get('size',150)
            rounds=d.get('rounds',24)
            arms=d.get('arms','ABC')
            require(size in (30,60,90,120,150) and (mode!='formal' or size==150) and type(rounds)==int and 1<=rounds<=24 and arms in ('ABC','AAA','BBB','CCC') and d.get('window',6) in (6,8),'設定が無効です')
            code=secrets.token_hex(4).upper()
            tickets=[secrets.token_urlsafe(14) for _ in range(size)]
            s=dict(code=code,mode=mode,size=size,rounds=rounds,arms=arms,window=d.get('window',6),
                   single=d.get('single',True),conditional=d.get('conditional',True),seed=secrets.randbits(52),
                   people=[],tickets=list(map(digest,tickets)),audit=[],phase='lobby',paused=False,round=0,rev=0,votes={})
            if mode=='demo':
                require(d.get('agree') is True,'デモへの同意が必要です')
                for i in range(size-1):
                    p=admit(s)
                    responses(s,p,dict(quiz=[20,28],pre=i%21,curve=[i%21]*11))
                tickets=tickets[-1:]
                s['tickets']=[digest(tickets[0])]
            db.execute('insert into rooms values(?,?)',(code,json.dumps(s)))
            return dict(code=code,tickets=tickets)
        row=db.execute('select state from rooms where code=?',(code,)).fetchone()
        if not row: raise PermissionError
        s=json.loads(row[0])
        people=s['people']
        token=digest(key)
        p=next((p for p in people if p.get('token')==token and not p['left']),None)
        if mode=='formal' and (op=='join' or (op=='advance' and s['phase']=='lobby')):
            a=approval()
            require(a.get('approved') is True and all(isinstance(a.get(k),str) and a[k].strip() for k in FIELDS),'正式実施は承認待ちです')
        if op=='join':
            require(d.get('agree') is True and s['phase']=='lobby','同意後、開始前に参加してください')
            ticket=digest(d.get('ticket',''))
            if ticket not in s['tickets']: raise PermissionError
            s['tickets'].remove(ticket)
            p=admit(s)
            credential=secrets.token_urlsafe(32)
            p['token']=digest(credential)
            result=dict(token=credential)
        elif op=='host':
            return {k:s[k] for k in ('phase','round','rounds','paused','size','rev','arms','window')} | dict(joined=len(people),ready=sum(p['ready'] and not p['left'] for p in people),submitted=len(s['votes']))
        elif op=='export':
            clean=[{k:v for k,v in p.items() if k!='token'} for p in people]
            return dict(config={k:v for k,v in s.items() if k not in ('people','tickets','votes','audit')},participants=clean,allocation=s['audit'],rounds=history(db,code))
        elif op in ('advance','pause','resume','demoNext'):
            if op=='demoNext' and (not p or mode!='demo'): raise PermissionError
            require(d.get('rev')==s['rev'],'画面を更新してください')
            if op in ('pause','resume'):
                require(s['phase'] in ('open','feedback'),'進行中のみ操作できます')
                s['paused']=op=='pause'
            else:
                require(not s['paused'],'一時停止中です')
                if s['phase']=='lobby': start(s)
                elif s['phase']=='open':
                    if mode=='demo':
                        require(str(p['id']) in s['votes'],'先に選択してください')
                        for bot in people[:-1]:
                            vote(s,bot,(bot['id']+s['round'])%21,s['round'])
                    rows=settle(s,d.get('missing') is True)
                    db.execute('insert into rounds values(?,?,?)',(code,s['round'],json.dumps(rows)))
                elif s['phase']=='feedback':
                    if s['round']==s['rounds']: s['phase']='done'
                    else:
                        if s['round']==8: exchange(s,history(db,code))
                        s.update(round=s['round']+1,phase='open',votes={},opened=time.time())
                else: raise ValueError('実験は終了しました')
            s['rev']+=1
            result={}
        else:
            if not p: raise PermissionError
            if op=='ready': responses(s,p,d)
            elif op=='vote': vote(s,p,d.get('value'),d.get('round'))
            elif op=='leave': p['left']=True
            elif op=='state':
                last=s['round']-int(s['phase']=='open')
                record=db.execute('select data from rounds where code=? and n=?',(code,last)).fetchone()
                fb=next((r['feedback'] for r in json.loads(record[0]) if r['id']==p['id']),None) if record else None
                return {k:s[k] for k in ('phase','round','rounds','paused','single','conditional','rev')} | dict(ready=p['ready'],submitted=str(p['id']) in s['votes'],feedback=fb,previous=last)
            else: raise ValueError('操作が無効です')
            result={}
        db.execute('update rooms set state=? where code=?',(json.dumps(s),code))
        return result

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,kind,body):
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        path=self.path.split('?')[0]
        files={'/':'index.html','/teacher':'index.html','/demo':'index.html','/app.js':'app.js','/style.css':'style.css','/settings':'SETTINGS.md'}
        if path not in files: return self.reply(404,'text/plain',b'404')
        name=files[path]
        kind={'html':'text/html','js':'text/javascript','css':'text/css','md':'text/plain'}[name.split('.')[-1]]
        self.reply(200,kind+'; charset=utf-8',(ROOT/name).read_bytes())
    def do_POST(self):
        try:
            require(self.path=='/api' and self.headers.get_content_type()=='application/json','JSON required')
            n=int(self.headers.get('Content-Length','0'))
            require(0<n<32000,'invalid size')
            data=json.loads(self.rfile.read(n))
            require(isinstance(data,dict),'invalid request')
            result=dispatch(data,self.headers.get('Authorization','').removeprefix('Bearer '))
            status=200
        except PermissionError: status,result=403,dict(error='権限または参加券を確認してください')
        except (ValueError,TypeError,KeyError,AttributeError) as e: status,result=400,dict(error=str(e))
        self.reply(status,'application/json',json.dumps(result).encode())

class LabServer(ThreadingHTTPServer):
    request_queue_size=256

if __name__=='__main__':
    if 'PG_HOST_KEY' not in os.environ:
        keyfile=DATA/'host-key'
        keyfile.write_text(KEY)
        keyfile.chmod(0o600)
    LabServer((os.getenv('PG_BIND','127.0.0.1'),int(os.getenv('PORT','3000'))),Handler).serve_forever()
