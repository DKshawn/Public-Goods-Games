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

def run(base,test_data):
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
    assert cmd('entry',ticket=room['tickets'][0])==dict(mode='practice',rounds=24,terms={})
    cmd('entry',ticket='incorrect',status=403)
    cmd('join',ticket=room['tickets'][0],agree=False,status=400)
    assert cmd('host','test-host')['joined']==0
    keys=[]
    for i,ticket in enumerate(room['tickets']):
        key=cmd('join',ticket=ticket,agree=True)['token']
        keys.append(key)
        if i==0:
            cmd('join',ticket=ticket,agree=True,status=403)
            cmd('quiz',key,quiz=[20,28],status=400)
            cmd('ready',key,pre=0,curve=[0]*11,status=400)
        cmd('practiceRound',key,value=i%21)
        if i==0:
            cmd('quiz',key,quiz=[1,2],status=400)
            cmd('quiz',key,quiz=None,status=400)
        cmd('quiz',key,quiz=[20,28])
        cmd('ready',key,pre=20*(i%2),curve=list(range(0,21,2)))
    for op in ('host','export','pause','advance','demoPause','demoResume','demoSkip','demoEnd'):cmd(op,keys[0],status=403)
    cmd('roundResults',keys[0],round=1,status=403)
    assert 'monitor' not in cmd('state',keys[0],monitor=True)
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
        if n==12:
            live=cmd('host','test-host')['monitor']
            assert not live['settled'] and len(live['groups'])==30 and all(len(g)==5 for g in live['groups'])
            assert sum(m['status']=='pending' for g in live['groups'] for m in g)==1
        assert personal['previous']==n-1 and 'votes' not in personal and 'arm' not in personal
        cmd('vote',keys[0],round=n,value=2,status=400)
        if n==12:cmd('advance','test-host',rev=rev,status=400)
        action(missing=n==12)
        feedback=cmd('state',keys[0])['feedback']
        assert feedback['members'][feedback['ownLabel']]==feedback['own']==(0 if n==10 else 5)
        if n==12:
            assert cmd('personalHistory',keys[1],after=11)==[dict(round=12,own=None,score=None)]
        action()
    exp=cmd('export','test-host')
    assert len(exp['rounds'])==3600 and len(exp['allocation'])==15
    assert {e['arm'] for e in exp['allocation']}==set('ABC')
    assert all('token' not in p for p in exp['participants']) and 'tickets' not in exp['config']
    by={(r['round'],r['id']):r for r in exp['rounds']}
    for n in (8,9,10,12):
        archived=cmd('roundResults','test-host',round=n)
        assert archived['round']==n and archived['settled']
        for group,members in enumerate(archived['groups']):
            expected={r['label']:(r['amount'],r['feedback']['score'],r['status']) for r in exp['rounds'] if r['round']==n and r['group']==group}
            assert {p['label']:(p['amount'],p['score'],p['status']) for p in members}==expected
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
    browser_test(base,create,call,test_data)

def browser_test(base,create,call,test_data):
    from playwright.sync_api import expect,sync_playwright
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
        page.evaluate("Object.defineProperty(navigator,'clipboard',{configurable:true,value:undefined})")
        page.locator('#copyJoin').click()
        join_url=page.get_by_role('textbox',name='参加リンク').input_value()
        assert join_url==base+'/?room='+code
        page.locator('#ticketsLabel').click()
        page.locator('textarea').focus()
        interruptions=[]
        def interrupt_two_polls(route):
            if route.request.post_data_json.get('op')=='host' and len(interruptions)<2:
                interruptions.append(1)
                route.fulfill(status=503,json=dict(error='Test interruption'))
            else: route.continue_()
        page.route('**/api',interrupt_two_polls)
        student=browser.new_page()
        student.on('pageerror',lambda e:errors.append(str(e)))
        student.goto(join_url)
        assert student.locator('#room').input_value()==code and student.locator('#kind').count()==0
        student.locator('#ticket').fill(tickets[0])
        student.locator('#agree').check()
        student.locator('#enter').click()
        expect(student.get_by_role('heading',name='練習',exact=True)).to_be_visible()
        assert student.locator('#send').is_disabled() and student.locator('#q1').count()==0
        student.locator('#picker button[value="6"]').press('Enter')
        student.locator('#send').click()
        expect(student.get_by_text('22.8 点です。',exact=False)).to_be_visible()
        student.reload()
        first=student.get_by_label('あなたの拠出額は10点、他の4人の拠出額は合わせて15点です。この回のあなたの得点は何点ですか？',exact=True)
        first.fill('10')
        assert student.locator('#skipQuiz').count()==0
        student.get_by_label('あなたの拠出額は0点、他の4人の拠出額は合わせて20点です。この回のあなたの得点は何点ですか？',exact=True).fill('28')
        student.locator('#q2').press('Enter')
        expect(student.get_by_role('alert')).to_contain_text('もう一度回答してください')
        first.fill('20')
        first.press('Enter')
        page.bring_to_front()
        expect(page.locator('#readyCount')).to_have_text('1',timeout=40000)
        assert len(interruptions)==2
        expect(page.locator('#error')).to_be_empty()
        expect(page.locator('textarea')).to_be_focused()
        expect(page.locator('textarea')).to_be_visible()
        page.unroute('**/api',interrupt_two_polls)
        for t in tickets[1:]:
            k=call('join',code=code,ticket=t,agree=True)['token']
            call('practiceRound',k,code=code,value=0)
            call('quiz',k,code=code,quiz=[20,28])
        page.locator('#advance').click()
        student.bring_to_front()
        student.locator('#picker').wait_for()
        assert not student.locator('#leave, .demo-controls').count()
        student.locator('#participation').click()
        student.get_by_role('button',name='参加を中止する').click()
        expect(student.locator('#confirmation button[value="cancel"]')).to_be_focused()
        student.keyboard.press('Escape')
        student.get_by_role('link',name='実験に戻る').click()
        expect(student.locator('#picker')).to_be_visible()
        assert student.locator('#send').is_disabled()
        student.locator('#picker button[value="20"]').press('Enter')
        student.locator('#send').click()
        student.get_by_text('送信済みです。',exact=False).wait_for()
        page.on('dialog',lambda d:d.accept())
        page.locator('#missing').click()
        expect(page.locator('#missing')).to_have_count(0)
        page.locator('#pause').click()
        expect(page.locator('#pause')).to_have_text('再開')
        student.get_by_text('第1回の結果',exact=True).wait_for()
        active_monitor=call('host','test-host',code=code)['monitor']
        own_seat=next(r for r in call('export','test-host',code=code)['rounds'] if r['id']==0)
        assert active_monitor['round']==own_seat['round']==1 and own_seat['amount']==20,active_monitor['round']
        assert any(p['label']==own_seat['label'] and p['amount']==20 for p in active_monitor['groups'][own_seat['group']])
        page.locator('#liveGroup').select_option(label=str(own_seat['group']+1))
        expect(page.locator('#liveMembers tr').filter(has_text=own_seat['label']).locator('td').nth(1)).to_have_text('20')
        page.get_by_role('button',name='Dashboard').click()
        expect(page.locator('#dashboardResults tbody tr')).to_have_count(6)
        page.locator('#dashboardGroup').select_option(label=str(own_seat['group']+1))
        expect(page.locator('#dashboardResults tbody tr')).to_have_count(5)
        page.keyboard.press('Escape')
        page.locator('#pause').click()
        page.locator('#advance').click()
        student.locator('#picker').wait_for()
        assert student.locator('#send').is_disabled()
        with page.expect_download():page.locator('#export').click()
        page.goto(base+'/demo')
        page.locator('#agree').check()
        page.locator('#enter').click()
        page.locator('#picker button[value="0"]').click()
        page.locator('#send').click()
        with page.expect_request(lambda r: r.method=='POST' and r.post_data_json.get('op')=='quiz') as submitted_quiz:
            page.get_by_role('button',name='理解問題をスキップする').press('Enter')
        assert submitted_quiz.value.post_data_json['quiz'] is None
        page.locator('#ready').click()
        assert page.locator('#pre').evaluate("el => el === document.activeElement && el.validity.valueMissing")
        for id in ['pre']+['c'+str(i) for i in range(11)]:page.locator('#'+id).select_option('10')
        with page.expect_request(lambda r: r.method=='POST' and r.post_data_json.get('op')=='ready') as ready:
            page.locator('#ready').press('Enter')
        page.locator('#next').click()
        participant=call('export','test-host',mode='demo',code=ready.value.post_data_json['code'])['participants'][-1]
        assert participant['practice']==dict(own=0,others=16,score=26.4)
        assert participant['quiz'] is None and participant['pre']==10 and participant['curve']==[10]*11
        page.locator('#picker button[value="0"]').click()
        page.locator('#send').click()
        page.locator('#next').click()
        page.get_by_text('第1回の結果').wait_for()
        expect(page.locator('.member-row.mine')).to_contain_text('あなた')
        assert page.locator('.member-row').count()==5
        assert page.locator('.member-row.mine strong').inner_text()=='0 点'
        assert page.locator('details#personalHistory').count()==0
        contributions=[int(value.split()[0]) for value in page.locator('.member-row strong').all_inner_texts()]
        assert contributions==sorted(contributions,reverse=True)
        expect(page.locator('#personalHistory tbody td').first).to_have_text('0 点')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.locator('#next').click()
        page.locator('#picker button[value="8"]').click()
        page.locator('#demoPause').click()
        expect(page.locator('#send')).to_be_disabled()
        expect(page.locator('#demoSkip')).to_be_disabled()
        page.get_by_role('button',name='教員画面を見る').click()
        expect(page.get_by_role('heading',name='教員画面')).to_be_visible()
        expect(page.locator('#liveMembers tbody tr')).to_have_count(5)
        page.get_by_role('button',name='Dashboard').click()
        expect(page.locator('#dashboardResults tbody tr')).to_have_count(6)
        page.locator('#dashboardRound').select_option('1')
        page.locator('#dashboardGroup').select_option(label='6')
        expect(page.locator('#dashboardResults tbody tr')).to_have_count(5)
        assert page.locator('#dashboardResults tbody td').last.inner_text()!='—'
        assert page.evaluate("const d=document.querySelector('#dashboard'); d.scrollWidth<=d.clientWidth && document.documentElement.scrollWidth<=innerWidth")
        page.set_viewport_size({'width':1280,'height':800})
        expect(page.locator('#dashboardResults tbody tr')).to_have_count(5)
        assert page.evaluate("const d=document.querySelector('#dashboard'); d.scrollWidth<=d.clientWidth && document.documentElement.scrollWidth<=innerWidth")
        page.get_by_role('button',name='閉じる').click()
        page.get_by_role('button',name='学生画面を見る').click()
        expect(page.locator('#groupMonitor')).to_be_hidden()
        page.locator('#demoPause').click()
        expect(page.locator('#picker button[value="8"]')).to_have_attribute('aria-pressed','true')
        page.locator('#demoSkip').click()
        page.locator('#confirmAction').click()
        expect(page.get_by_role('heading',name='第2回の結果')).to_be_visible()
        expect(page.locator('.member-row.mine strong')).to_have_text('欠測')
        expect(page.locator('.member-row strong').last).to_have_text('欠測')
        expect(page.locator('.result-score dd')).to_have_text('未確定')
        expect(page.locator('#personalHistory tbody tr')).to_have_count(2)
        page.locator('#demoEnd').click()
        page.locator('#confirmation button[value="cancel"]').click()
        expect(page.locator('#next')).to_be_visible()
        page.locator('#demoEnd').click()
        page.locator('#confirmAction').click()
        expect(page.get_by_role('heading',name='デモが終了しました')).to_be_visible()
        page.reload()
        page.locator('#restartDemo').click()
        page.locator('#agree').check()
        page.locator('#enter').click()
        page.get_by_role('button',name='確認して開始').click()
        expect(page.locator('#picker')).to_be_visible()
        expect(page.locator('.round-step[aria-current="step"]')).to_have_text('1')

        # Use only the test service's temporary directory for this approved-room fixture.
        terms={k:'試験用の説明 '+k for k in ('responsible','ethics','payment','contact','retention','withdrawal')}
        (test_data/'approval.json').write_text(json.dumps(dict(approved=True,**terms),ensure_ascii=False),encoding='utf-8')
        formal=create(mode='formal',single=False,conditional=False)
        page.goto(base)
        page.locator('#room').fill(formal['code'])
        page.locator('#ticket').fill(formal['tickets'][0])
        expect(page.get_by_text(terms['responsible'],exact=True)).to_be_visible()
        assert page.locator('#kind').count()==0 and page.locator('#enter').is_disabled()
        page.locator('#agree').check()
        page.locator('#enter').click()
        expect(page.get_by_role('heading',name='練習',exact=True)).to_be_visible()
        page.locator('#picker button[value="20"]').click()
        page.locator('#send').click()
        expect(page.get_by_role('heading',name='理解問題')).to_be_visible()
        assert page.locator('#skipQuiz').count()==0
        page.locator('#q1').fill('20')
        page.locator('#q2').fill('28')
        page.locator('#checkQuiz').click()
        expect(page.get_by_role('heading',name='本実験の開始をお待ちください')).to_be_visible()
        assert call('host','test-host',mode='formal',code=formal['code'])['ready']==1
        # A two-round demo exercises the actual server clock, including the final result interval.
        timed_room=call('demo',mode='demo',rounds=2,agree=True)
        timed_code=timed_room['code']
        token=call('join',mode='demo',code=timed_code,ticket=timed_room['tickets'][0],agree=True)['token']
        page.goto(base+'/demo')
        page.evaluate("(s) => sessionStorage.setItem('pg-v1/demo',JSON.stringify(s))",dict(mode='demo',code=timed_code,key=token))
        page.reload()
        page.locator('#demoSkip').click()
        clock=page.get_by_role('timer',name='回答締切まで')
        bar=page.get_by_role('progressbar',name='回答締切まで')
        expect(bar).to_be_visible()
        assert bar.evaluate('p=>p.max===10 && p.value>8')
        expect(clock).to_have_text('10 秒')
        page.locator('#picker button[value="7"]').click()
        expect(clock).to_have_text('8 秒')
        page.locator('#demoPause').click()
        frozen=clock.inner_text()
        page.reload()
        expect(clock).to_have_text(frozen)
        held=bar.evaluate('p=>p.value')
        page.wait_for_timeout(1400)
        expect(clock).to_have_text(frozen)
        assert held==bar.evaluate('p=>p.value')
        page.locator('#demoPause').click()
        expect(clock).to_have_text(frozen)
        page.locator('#picker button[value="7"]').click()
        page.locator('#send').click()
        expect(page.get_by_role('timer',name='次のラウンドまで')).to_have_text('10 秒',timeout=11000)
        expect(page.locator('.member-row.mine strong')).to_have_text('7 点')
        expect(clock).to_have_text('10 秒',timeout=11500)
        expect(page.locator('.round-step[aria-current="step"]')).to_have_text('2')
        page.locator('#picker button[value="9"]').click()
        page.reload()
        expect(page.get_by_role('timer',name='終了まで')).to_have_text('10 秒',timeout=11500)
        expect(page.locator('.member-row.mine strong')).to_have_text('欠測')
        expect(page.get_by_role('heading',name='デモが終了しました')).to_be_visible(timeout=11500)
        assert page.get_by_role('timer').count()==0
        print('Clock PASS: two automatic answer/result cycles, pause across reload, missing response, final completion')
        assert not errors,errors
        browser.close()
        print('Chromium PASS: entry, quiz, reconnect, withdrawal confirmation, demo views/pause/skip/end/restart, feedback, own history and export')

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
            run(base,Path(temp))
        finally:proc.terminate();proc.wait()
