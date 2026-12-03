"""Local public goods laboratory. Python 3.10+ standard library."""
import hashlib
import json
import logging
import os
import random
import secrets
import sqlite3
import threading
import time
from contextlib import closing, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from game import QUIZ_ANSWERS, QUIZ_CASES, admit, answer_quiz, exchange, practice_round, require, responses, settle, start, vote

ROOT=Path(__file__).resolve().parent
DATA=Path(os.getenv('PG_DATA',ROOT/'private'))
DATA.mkdir(mode=0o700,exist_ok=True)
KEY=os.getenv('PG_HOST_KEY') or secrets.token_urlsafe(24)
MODES=('demo','practice','formal')
FIELDS=('responsible','ethics','payment','contact','retention','withdrawal')
PHASE_SECONDS={'open':10,'feedback':10}
DATABASE_WRITERS={mode:threading.Lock() for mode in MODES}
INITIALIZED=set()
SCHEMA_LOCK=threading.Lock()

def approval():
    path=DATA/'approval.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def database(mode):
    require(mode in MODES,'モードが無効です')
    path=DATA/(mode+'.sqlite')
    db=sqlite3.connect(path,timeout=30)
    with SCHEMA_LOCK:
        if path not in INITIALIZED:
            db.execute('pragma journal_mode=wal').fetchone()
            db.execute('create table if not exists rooms(code primary key, state text)')
            db.execute('create table if not exists rounds(code, n integer, data text, primary key(code,n))')
            db.execute("create index if not exists room_deadlines on rooms(json_extract(state,'$.deadline'))")
            INITIALIZED.add(path)
    return db

def history(db,code):
    return [r for (v,) in db.execute('select data from rounds where code=? order by n',(code,)) for r in json.loads(v)]

def round_monitor(db,s,n):
    groups=[[] for _ in range(s['size']//5)] if n else []
    live=n==s['round'] and s['phase']=='open'
    if live:
        for p in s['people']:
            choice=s['votes'].get(str(p['id']))
            status='active' if choice is not None else 'withdrawn' if p['left'] else 'pending'
            groups[p['group']].append(dict(label=p['label'],amount=choice[0] if choice is not None else None,
                                           status=status,score=None))
    elif n:
        record=db.execute('select data from rounds where code=? and n=?',(s['code'],n)).fetchone()
        require(record is not None,'このラウンドは未確定です')
        for seat in json.loads(record[0]):
            groups[seat['group']].append(dict(label=seat['label'],amount=seat['amount'],
                                              status=seat['status'],score=seat['feedback']['score']))
    return dict(round=n,settled=bool(n and not live),groups=groups)

def save_room(db,s):
    db.execute('update rooms set state=? where code=?',(json.dumps(s),s['code']))

def reset_clock(s):
    duration=PHASE_SECONDS.get(s['phase'])
    s['deadline']=time.time()+duration if duration and not s['paused'] else None
    s['remaining']=duration if duration and s['paused'] else None

def set_paused(s,paused):
    if paused!=s['paused'] and s['phase'] in PHASE_SECONDS:
        if paused:
            s['remaining']=max(0,s['deadline']-time.time())
            s['deadline']=None
        else:
            s['deadline']=time.time()+s['remaining']
            s['remaining']=None
    s['paused']=paused

def clock_state(s):
    return dict(deadline=s.get('deadline'),remaining=s.get('remaining'),serverTime=time.time())

def expired(s):
    return s.get('deadline') is not None and time.time()>=s['deadline']

def submit_demo_choices(s):
    for bot in s['people'][:-1]:
        if str(bot['id']) not in s['votes']:
            vote(s,bot,(bot['id']+s['round'])%21,s['round'])

def advance_room(db,s,allow_missing):
    require(not s['paused'],'一時停止中です')
    if s['phase']=='lobby':
        start(s)
    elif s['phase']=='open':
        if s['mode']=='demo':
            submit_demo_choices(s)  # Rooms already open before this update may still have pending bots.
        rows=settle(s,allow_missing)
        db.execute('insert into rounds values(?,?,?)',(s['code'],s['round'],json.dumps(rows)))
    elif s['phase']=='feedback':
        if s['round']==s['rounds']:
            s['phase']='done'
        else:
            if s['round']==8: exchange(s,history(db,s['code']))
            s.update(round=s['round']+1,phase='open',votes={},opened=time.time())
    else:
        raise ValueError('実験は終了しました')
    if s['phase']=='open' and s['mode']=='demo':
        submit_demo_choices(s)
    reset_clock(s)

def start_legacy_clocks(db):
    # Active rooms saved by older versions receive a full first interval.
    with db:
        db.execute('begin immediate')
        rows=db.execute("""select state from rooms where json_type(state,'$.deadline') is null
                          and json_extract(state,'$.phase') in ('open','feedback')""").fetchall()
        for (state,) in rows:
            s=json.loads(state)
            reset_clock(s)
            save_room(db,s)

def advance_due_rooms(db):
    due=db.execute("select code from rooms where json_extract(state,'$.deadline')<=?",(time.time(),)).fetchall()
    for (code,) in due:
        with db:
            db.execute('begin immediate')
            s=json.loads(db.execute('select state from rooms where code=?',(code,)).fetchone()[0])
            if expired(s):
                advance_room(db,s,True)
                s['rev']+=1
                save_room(db,s)

def dispatch(d,key):
    mode=d.get('mode','practice')
    op=d.get('op')
    if op=='entry':
        ticket=digest(d.get('ticket',''))
        for room_mode in ('practice','formal'):
            if not (DATA/(room_mode+'.sqlite')).exists(): continue
            with closing(database(room_mode)) as db:
                row=db.execute('select state from rooms where code=?',(d.get('code',''),)).fetchone()
            if row:
                room=json.loads(row[0])
                if ticket in room['tickets']:
                    cfg=approval() if room_mode=='formal' else {}
                    return dict(mode=room_mode,rounds=room['rounds'],terms={k:cfg.get(k) for k in FIELDS} if room_mode=='formal' else {})
        raise PermissionError
    if op=='info':
        cfg=approval() if mode=='formal' else {}
        return {k:cfg.get(k) for k in FIELDS}
    host=secrets.compare_digest(key.encode(),KEY.encode())
    if op in ('create','host','advance','pause','resume','export'):
        if not host: raise PermissionError
    require(mode in MODES,'モードが無効です')
    read_only=op in ('state','host','export','personalHistory','roundResults')
    # SQLite allows one writer per file. Queue simultaneous submissions before opening their transactions.
    with (nullcontext() if read_only else DATABASE_WRITERS[mode]), closing(database(mode)) as db,db:
        db.execute('begin' if read_only else 'begin immediate')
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
                    practice_round(s,p,i%21)
                    answer_quiz(s,p,dict(quiz=QUIZ_ANSWERS))
                    if not p['ready']: responses(s,p,dict(pre=i%21,curve=[i%21]*11))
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
            return {k:s[k] for k in ('phase','round','rounds','paused','size','rev','arms','window')} | dict(joined=len(people),ready=sum(p['ready'] and not p['left'] for p in people),submitted=len(s['votes']),monitor=round_monitor(db,s,s['round'])) | clock_state(s)
        elif op=='roundResults':
            if not (host or (mode=='demo' and p)): raise PermissionError
            n=d.get('round')
            require(type(n) is int and 1<=n<=s['round']-int(s['phase']=='open'),'このラウンドは未確定です')
            return round_monitor(db,s,n)
        elif op=='export':
            clean=[{k:v for k,v in p.items() if k!='token'} for p in people]
            return dict(config={k:v for k,v in s.items() if k not in ('people','tickets','votes','audit')},participants=clean,allocation=s['audit'],rounds=history(db,code))
        elif op in ('advance','pause','resume','demoNext','demoSkip','demoPause','demoResume','demoEnd'):
            if op.startswith('demo') and (not p or mode!='demo'): raise PermissionError
            require(d.get('rev')==s['rev'] and not expired(s),'画面を更新してください')
            require(s['phase']!='done','実験は終了しました')
            if op in ('pause','resume','demoPause','demoResume'):
                require(op.startswith('demo') or s['phase'] in ('open','feedback'),'進行中のみ操作できます')
                set_paused(s,op in ('pause','demoPause'))
            elif op=='demoEnd':
                s['paused']=False
                if s['phase']=='open': advance_room(db,s,True)
                s['phase']='done'
                reset_clock(s)
            else:
                if op=='demoSkip' and s['phase']=='lobby' and not p['ready']:
                    p.setdefault('quiz',None)
                    p.update(ready=True,pre=None,curve=None,type='unknown',demoSkippedPreparation=True)
                advance_room(db,s,op=='demoSkip' or (op=='advance' and d.get('missing') is True))
            s['rev']+=1
            result={}
        else:
            if not p: raise PermissionError
            if op=='personalHistory':
                after=d.get('after',0)
                require(type(after) is int and 0<=after<=s['rounds'],'ラウンドが無効です')
                rows=db.execute("""
                    select n, json_extract(seat.value,'$.amount'), json_extract(seat.value,'$.feedback.score')
                    from rounds, json_each(rounds.data) as seat
                    where code=? and n>? and json_extract(seat.value,'$.id')=? order by n
                """,(code,after,p['id']))
                return [dict(round=n,own=v,score=score) for n,v,score in rows]
            if mode=='demo' and op in ('practiceRound','quiz','ready','vote'):
                require(not s['paused'],'一時停止中です')
                s['rev']+=1
            if op=='practiceRound': practice_round(s,p,d.get('value'))
            elif op=='quiz': answer_quiz(s,p,d)
            elif op=='ready': responses(s,p,d)
            elif op=='vote':
                require(not expired(s),'この回の回答は締め切りました')
                vote(s,p,d.get('value'),d.get('round'))
            elif op=='leave': p['left']=True
            elif op=='state':
                last=s['round']-int(s['phase']=='open')
                record=db.execute('select data from rounds where code=? and n=?',(code,last)).fetchone()
                fb=next((r['feedback'] | dict(ownLabel=r['label']) for r in json.loads(record[0]) if r['id']==p['id']),None) if record else None
                result={k:s[k] for k in ('phase','round','rounds','paused','single','conditional','rev')} | dict(ready=p['ready'],submitted=str(p['id']) in s['votes'],feedback=fb,previous=last)
                if s['phase']=='open' and result['submitted']:
                    result['submittedValue']=s['votes'][str(p['id'])][0]
                if mode=='demo':
                    result['counts']=dict(joined=len(people),ready=sum(x['ready'] for x in people),submitted=len(s['votes']))
                    if d.get('monitor') is True:
                        result['monitor']=round_monitor(db,s,s['round'])
                if not p['ready'] and s['phase']=='lobby':
                    result['stage']='pre' if 'quiz' in p else 'quiz' if 'practice' in p else 'practice'
                    if result['stage']=='quiz':
                        result.update(quizCases=QUIZ_CASES,practice=p['practice'])
                return result | clock_state(s)
            else: raise ValueError('操作が無効です')
            result={}
        save_room(db,s)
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
        files={'/':'index.html','/teacher':'index.html','/demo':'index.html','/app.js':'app.js','/dashboard.js':'dashboard.js','/style.css':'style.css','/settings':'SETTINGS.md'}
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

    def serve_forever(self,poll_interval=0.5):
        for mode in MODES:
            if (DATA/(mode+'.sqlite')).exists():
                with closing(database(mode)) as db:
                    start_legacy_clocks(db)
        stop=threading.Event()
        worker=threading.Thread(target=self.run_clocks,args=(stop,),daemon=True)
        worker.start()
        try:
            super().serve_forever(poll_interval)
        finally:
            stop.set()
            worker.join()

    @staticmethod
    def run_clocks(stop):
        connections={}
        try:
            while not stop.wait(0.1):
                for mode in MODES:
                    try:
                        if mode not in connections:
                            if not (DATA/(mode+'.sqlite')).exists(): continue
                            connections[mode]=database(mode)
                        advance_due_rooms(connections[mode])
                    except sqlite3.Error:
                        logging.exception('Could not advance %s room clock',mode)
        finally:
            for db in connections.values(): db.close()

if __name__=='__main__':
    if 'PG_HOST_KEY' not in os.environ:
        keyfile=DATA/'host-key'
        keyfile.write_text(KEY)
        keyfile.chmod(0o600)
    LabServer((os.getenv('PG_BIND','127.0.0.1'),int(os.getenv('PORT','3000'))),Handler).serve_forever()
