"""End-to-end HTTP exercise in throwaway storage, plus a real Chromium UI check."""
import concurrent.futures
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from analyze import outcomes

def run(base):
    def call(op,key='',status=200,**data):
        try:
            response=urlopen(Request(base+'/api',json.dumps(dict(op=op,**data)).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key}),timeout=60)
        except HTTPError as e: response=e
        with response:
            value=json.load(response)
            assert response.status==status,(op,response.status,status,value)
            return value
    def create(**kw): return call('create','test-host',**kw)
    call('create',status=403)
    call('create','test-host',mode='formal',status=400)
    room=create(size=150)
    code=room['code']
    def cmd(op,key='',**kw):return call(op,key,code=code,**kw)
    cmd('join',ticket=room['tickets'][0],agree=False,status=400)
    assert cmd('host','test-host')['joined']==0
    keys=[]
    for i,ticket in enumerate(room['tickets']):
        key=cmd('join',ticket=ticket,agree=True)['token']
        keys.append(key)
        if i==0:
            cmd('join',ticket=ticket,agree=True,status=403)
            cmd('ready',key,quiz=[1,2],status=400)
        cmd('ready',key,quiz=[20,28],pre=20*(i%2),curve=list(range(0,21,2)))
    for op in ('host','export','pause','advance'):cmd(op,keys[0],status=403)
    cmd('state',status=403)
    call('state',keys[0],code=create(size=30)['code'],status=403)
    call('state',keys[0],mode='demo',code=code,status=403)
    rev=0
    def action(op='advance',**kw):
        nonlocal rev
        cmd(op,'test-host',rev=rev,**kw)
        rev+=1
    action()
    action('pause')
    cmd('vote',keys[0],value=1,round=1,status=400)
    action('resume')
    for n in range(1,25):
        cmd('vote',keys[0],round=n-1,value=1,status=400)
        if n==1:cmd('vote',keys[0],round=n,value=21,status=400)
        gate=threading.Barrier(150,timeout=45) if n==9 else None
        def submit(i):
            if gate: gate.wait()
            if n==12 and i==1:return
            value=0 if n==10 else 5+i%6
            cmd('vote',keys[i],round=n,value=value)
        with concurrent.futures.ThreadPoolExecutor(max_workers=150 if gate else 12) as pool:list(pool.map(submit,range(150)))
        personal=cmd('state',keys[0])
        assert personal['previous']==n-1 and 'votes' not in personal and 'arm' not in personal
        cmd('vote',keys[0],round=n,value=2,status=400)
        if n==12:cmd('advance','test-host',rev=rev,status=400)
        action(missing=n==12)
        assert cmd('state',keys[0])['feedback']['own']==(0 if n==10 else 5)
        action()
    exp=cmd('export','test-host')
    assert len(exp['rounds'])==3600 and len(exp['allocation'])==15
    assert {e['arm'] for e in exp['allocation']}==set('ABC')
    assert all('token' not in p for p in exp['participants']) and 'tickets' not in exp['config']
    by={(r['round'],r['id']):r for r in exp['rounds']}
    for e in exp['allocation']:
        if e['arm']=='C':assert not e['movers']
        if e['movers']:
            a,b=e['movers']
            assert by[9,a]['group']==e['Y'] and by[9,b]['group']==e['X']
            if e['arm']=='A':assert exp['participants'][a]['type']=='low' and exp['participants'][b]['type']=='high'
    for n in range(1,25):
        rows=[by[n,i] for i in range(150)]
        for g in range(30):
            group=[r for r in rows if r['group']==g]
            assert len(group)==5
            vals=[r['amount'] for r in group]
            for r in group:
                assert r['feedback']['score']==(None if None in vals else round(20-r['amount']+.4*sum(vals),1))
                assert len(r['peers'])==4
        for r in rows:
            old=by[1,r['id']]
            assert (r['label']==old['label'])==(r['group']==old['group'])
            if n!=9 and n>1:assert r['group']==by[n-1,r['id']]['group']
    assert by[12,1]['amount'] is None and by[12,1]['status']=='missing'
    assert all(r['first_observed_zero']==10 for r in outcomes(exp))
    assert cmd('host','test-host')['phase']=='done'
    print('HTTP PASS: 150 synthetic seats, 24 rounds, 3600 rows (150 synchronized clients at R9; 12 otherwise); consent, quiz, auth, pause, stale round, duplicates, missingness, payouts, arms, IDs, H1, export',flush=True)
    browser_test(base,create,call)

def browser_test(base,create,call):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':390,'height':844})
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(base)
        assert page.locator('#enter').is_disabled()
        page.locator('#no').click()
        assert page.get_by_role('heading',name='参加を終了しました').is_visible()
        page.goto(base+'/teacher')
        page.locator('#key').fill('test-host')
        page.locator('#size').select_option('30')
        page.locator('#single').uncheck()
        page.locator('#conditional').uncheck()
        page.locator('#create').click()
        page.locator('textarea').wait_for(state='attached')
        code=page.locator('h1').inner_text().split()[-1]
        tickets=page.locator('textarea').input_value().splitlines()
        student=browser.new_page()
        student.goto(base)
        student.locator('#room').fill(code)
        student.locator('#ticket').fill(tickets[0])
        student.locator('#agree').check()
        student.locator('#enter').click()
        student.locator('#q1').fill('20')
        student.locator('#q2').fill('28')
        student.locator('#ready').click()
        for t in tickets[1:]:
            k=call('join',code=code,ticket=t,agree=True)['token']
            call('ready',k,code=code,quiz=[20,28])
        page.locator('#advance').click()
        student.locator('#picker').wait_for()
        assert student.locator('#send').is_disabled()
        student.locator('#picker button[value="20"]').press('Enter')
        student.locator('#send').click()
        student.get_by_text('送信済みです。',exact=False).wait_for()
        page.on('dialog',lambda d:d.accept())
        page.locator('#missing').click()
        student.get_by_text('第1回の結果').wait_for()
        page.locator('#advance').click()
        student.locator('#picker').wait_for()
        assert student.locator('#send').is_disabled()
        with page.expect_download():page.locator('#export').click()
        page.goto(base+'/demo')
        page.locator('#agree').check()
        page.locator('#enter').click()
        page.locator('#q1').fill('20')
        page.locator('#q2').fill('28')
        for id in ['pre']+['c'+str(i) for i in range(11)]:page.locator('#'+id).select_option('10')
        page.locator('#ready').click()
        page.locator('#next').click()
        page.locator('#picker button[value="0"]').click()
        page.locator('#send').click()
        page.locator('#next').click()
        page.get_by_text('第1回の結果').wait_for()
        assert not errors,errors
        browser.close()
        print('Chromium PASS: decline, teacher create, student ticket/quiz, keyboard choice, feedback, fresh next-round selection, download, touch-width demo cycle')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        base='http://127.0.0.1:'+str(port)
        proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name('server.py'))],env={**os.environ,'PG_DATA':temp,'PG_HOST_KEY':'test-host','PORT':str(port),'PG_BIND':'127.0.0.1'})
        try:
            for _ in range(100):
                try:
                    with urlopen(base):break
                except OSError:time.sleep(.05)
            run(base)
        finally:proc.terminate();proc.wait()
