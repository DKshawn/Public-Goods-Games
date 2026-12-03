"""Deterministic R9 edge cases in addition to HTTP/browser tests."""
from copy import deepcopy
from game import admit, exchange, responses, start

def test(arms,pre,expected):
    s=dict(size=30,seed=74,people=[],phase='lobby',audit=[],arms=arms,window=8,single=True,conditional=False)
    for i in range(30):
        p=admit(s)
        responses(s,p,dict(quiz=[20,28],pre=pre(i)))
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

if __name__=='__main__':
    test('AAA',lambda i:10,False)
    test('AAA',lambda i:i%21,True)
    test('BBB',lambda i:10,True)
    test('CCC',lambda i:10,False)
    print('PASS: feasible A both directions, empty A preserves ITT, B type-independent, C fixed, protected seats, seed replay')
