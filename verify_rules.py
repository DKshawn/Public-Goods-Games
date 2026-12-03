"""Deterministic R9 edge cases in addition to HTTP/browser tests."""
from copy import deepcopy
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from game import admit, answer_quiz, exchange, practice_round, responses, start

def test(arms,pre,expected):
    s=dict(size=30,seed=74,people=[],phase='lobby',audit=[],arms=arms,window=8,single=True,conditional=False)
    for i in range(30):
        p=admit(s)
        practice_round(s,p,10)
        answer_quiz(s,p,dict(quiz=[20,28]))
        responses(s,p,dict(pre=pre(i)))
    start(s)
    # Direct fixture ensures both types in every unprotected pool.
    if expected and arms=='AAA':
        for g in range(6):
            for i,p in enumerate([p for p in s['people'] if p['group']==g and not p['protected']]):
                p['type']='low' if i%2 else 'high'
    before=deepcopy(s)
    exchange(s,[])
    exchange(before,[])
    assert s['audit']==before['audit']
    for e in s['audit']:
        assert len(e['movers'])==(2 if expected else 0)
        if expected:
            a,b=[s['people'][i] for i in e['movers']]
            assert a['origin']==e['X'] and b['origin']==e['Y']
            assert a['group']==b['origin'] and b['group']==a['origin']
            assert not a['protected'] and not b['protected']
            if arms=='AAA':assert (a['type'],b['type'])==('low','high')
        elif arms=='AAA': assert '不足' in e['reason']
    assert all(sum(p['group']==g for p in s['people'])==5 for g in range(6))

def test_quiz():
    answers=dict(pre=0,curve=[0]*11)
    def rejected(action,room,participant,submission):
        before=deepcopy(participant)
        try:
            action(room,participant,submission)
        except ValueError:
            assert participant==before
        else:
            raise AssertionError((room['mode'],submission))

    for mode in ('demo','practice','formal'):
        room=dict(mode=mode,phase='lobby',single=True,conditional=True)
        invalid=[{},dict(quiz=[1,2]),dict(quiz=[20,None])]
        if mode!='demo':
            invalid.append(dict(quiz=None))
        participant=dict(ready=False)
        rejected(answer_quiz,room,participant,dict(quiz=[20,28]))
        practice_round(room,participant,0)
        rejected(responses,room,participant,answers)
        for override in invalid:
            rejected(answer_quiz,room,participant,override)
        answer_quiz(room,participant,dict(quiz=[20,28]))
        responses(room,participant,answers)
        assert participant['ready'] and participant['quiz']==[20,28]

    room=dict(mode='demo',phase='lobby',single=True,conditional=True)
    participant=dict(ready=False)
    practice_round(room,participant,20)
    answer_quiz(room,participant,dict(quiz=None))
    for incomplete in (dict(pre=None),dict(curve=[0]*10)):
        rejected(responses,room,participant,answers | incomplete)
    responses(room,participant,answers)
    assert participant['ready'] and participant['quiz'] is None and participant['pre']==0 and participant['curve']==[0]*11

def test_deadlines():
    import server
    with TemporaryDirectory() as folder, patch.object(server,'DATA',Path(folder)), patch('time.time',return_value=100) as now:
        room=server.dispatch(dict(op='demo',mode='demo',rounds=1,agree=True),'')
        def call(op,key='',**data):
            return server.dispatch(dict(mode='demo',code=room['code'],op=op,**data),key)
        key=call('join',ticket=room['tickets'][0],agree=True)['token']
        call('demoSkip',key,rev=0)
        with closing(server.database('demo')) as db:
            assert call('state',key)['deadline']==110
            now.return_value=103.25
            call('demoPause',key,rev=1)
            now.return_value=501
            server.advance_due_rooms(db)
            assert call('state',key)['remaining']==6.75
            call('demoResume',key,rev=2)
            now.return_value=507.75
            try:
                call('vote',key,value=0,round=1)
            except ValueError:
                pass
            else:
                raise AssertionError('A vote was accepted at the deadline')
            server.advance_due_rooms(db)
            server.advance_due_rooms(db)
            feedback=call('state',key)
            assert feedback['phase']=='feedback' and feedback['deadline']==517.75 and feedback['feedback']['own'] is None
            server.start_legacy_clocks(db)
            assert call('state',key)['deadline']==517.75
            # Simulate a pre-timer room reopened while paused.
            with db:
                db.execute("update rooms set state=json_set(json_remove(state,'$.deadline','$.remaining'),'$.paused',json('true'))")
            server.start_legacy_clocks(db)
            assert call('state',key)['remaining']==10
            call('demoResume',key,rev=feedback['rev'])
            now.return_value+=10
            server.advance_due_rooms(db)
            assert call('state',key)['phase']=='done' and db.execute('select count(*) from rounds').fetchone()==(1,)

if __name__=='__main__':
    test_deadlines()
    test_quiz()
    test('AAA',lambda i:10,False)
    test('AAA',lambda i:i%21,True)
    test('BBB',lambda i:10,True)
    test('CCC',lambda i:10,False)
    print('PASS: demo-only quiz skip, required pre-task responses, feasible A both directions, empty A preserves ITT, B type-independent, C fixed, protected seats, seed replay')
