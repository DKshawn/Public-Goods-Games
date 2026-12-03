"""Pure experiment rules. Stored IDs are internal seat numbers, never credentials."""
import random
import secrets
import statistics
import time

def require(ok, message):
    if not ok:
        raise ValueError(message)

def amount(v):
    return type(v) is int and 0 <= v <= 20

def payoff(own,group_total):
    return round(20-own+.4*group_total,1)

# Each question specifies the participant's contribution and the other four's combined contribution.
QUIZ_CASES=({'own':10,'others':15},{'own':0,'others':20})
QUIZ_ANSWERS=[payoff(case['own'],case['own']+case['others']) for case in QUIZ_CASES]

def alias():
    return secrets.token_hex(5).upper()

def start(s):
    people = s['people']
    require(len(people) == s['size'] and all(p['ready'] and not p['left'] for p in people), '全員の同意と準備が必要です')
    rng = random.Random(s['seed'])
    order = list(range(len(people)))
    rng.shuffle(order)
    for i, n in enumerate(order):
        people[n].update(group=i//5, origin=i//5, protected=(i%5==0), label=alias())
    s.update(round=1, phase='open', opened=time.time(), votes={})

def exchange(s, history):
    rng = random.Random(s['seed'] + 9)
    groups = {g:[p for p in s['people'] if p['group']==g] for g in range(s['size']//5)}
    # Islands are blocks of six ORIGINAL groups, fixed from initial seating.
    for base in range(0,len(groups),6):
        rank = []
        for g in range(base,base+6):
            obs = [r['amount'] for r in history if r['group']==g and r['round']<=s['window'] and r['amount'] is not None]
            low = sum(p['type']=='low' for p in groups[g])
            rank.append((low, statistics.mean(obs) if obs else -1,rng.random(),g))
        rank.sort()
        pairs = [rank[i:i+2] for i in (0,2,4)]
        arms = list(s['arms'])
        rng.shuffle(arms)
        for pair,arm in zip(pairs,arms):
            rng.shuffle(pair)
            x,y = [item[-1] for item in pair]
            event = dict(island=base//6,arm=arm,X=x,Y=y,strata=pair,pools=[],movers=[],reason='固定')
            selected = []
            for role,g in [('X',x),('Y',y)]:
                members = groups[g]
                for p in members:
                    p.update(arm=arm,role=role)
                eligible = [p for p in members if not p['protected'] and not p['left'] and (arm=='B' or (arm=='A' and p['type']==('low' if role=='X' else 'high')))]
                event['pools'].append([p['id'] for p in eligible])
                selected.append(rng.choice(eligible) if eligible else None)
            if all(selected):
                for p,dest in zip(selected,[y,x]):
                    p.update(group=dest,label=alias())
                event.update(movers=[p['id'] for p in selected],reason='交換済')
            elif arm!='C':
                event['reason']='適格者不足・割付維持'
            s['audit'].append(event)

def vote(s,p,v,round_no):
    require(s['phase']=='open' and not s['paused'] and round_no==s['round'] and p['ready'] and not p['left'], 'このラウンドは受付していません')
    require(amount(v) and str(p['id']) not in s['votes'], '未送信の整数を選んでください')
    s['votes'][str(p['id'])]=[v,round(time.time()-s['opened'],3)]

def settle(s, allow_missing):
    require(allow_missing or len(s['votes'])==s['size'],'未回答があります。欠測として締切を選択してください')
    rows=[]
    for g in range(s['size']//5):
        members=[p for p in s['people'] if p['group']==g]
        values=[s['votes'].get(str(p['id']),[None,None])[0] for p in members]
        total=sum(values) if None not in values else None
        for p,v in zip(members,values):
            feedback=dict(total=total,mean=total/5 if total is not None else None,own=v,
                          score=payoff(v,total) if total is not None else None,
                          members=dict(zip([m['label'] for m in members],values)))
            rows.append(dict(id=p['id'],round=s['round'],group=g,origin=p['origin'],island=g//6,
                             moved=p['origin']!=g,arm=p.get('arm'),role=p.get('role'),label=p['label'],
                             amount=v,status='active' if v is not None else ('withdrawn' if p['left'] else 'missing'),
                             peers=[m['id'] for m in members if m!=p],feedback=feedback,
                             elapsed=s['votes'].get(str(p['id']),[None,None])[1]))
    s['phase']='feedback'
    return rows

def practice_round(s,p,value):
    require(s['phase']=='lobby' and not p['ready'] and 'quiz' not in p,'練習は終了しました')
    require(amount(value),'0〜20の整数を選んでください')
    if 'practice' in p:
        require(p['practice']['own']==value,'練習の拠出は確定済みです')
        return
    others=16
    p['practice']=dict(own=value,others=others,score=payoff(value,value+others))

def answer_quiz(s,p,data):
    require(s['phase']=='lobby' and not p['ready'] and 'practice' in p,'先に練習を行ってください')
    quiz=data.get('quiz')
    skipped=s.get('mode')=='demo' and 'quiz' in data and quiz is None
    require(skipped or quiz==QUIZ_ANSWERS,'自分の拠出額を20点から引き、5人の拠出合計の0.4倍を足して、もう一度回答してください。')
    require('quiz' not in p or p['quiz']==quiz,'理解問題は回答済みです')
    p['quiz']=quiz
    if not s['single'] and not s['conditional']:
        responses(s,p,{})

def responses(s,p,data):
    require(not p['ready'] and s['phase']=='lobby' and 'quiz' in p,'先に理解問題を完了してください')
    pre=data.get('pre') if s['single'] else None
    curve=data.get('curve') if s['conditional'] else None
    require(not s['single'] or amount(pre),'単発回答が必要です')
    require(not s['conditional'] or (isinstance(curve,list) and len(curve)==11 and all(map(amount,curve))),'条件表を完成してください')
    score=pre if pre is not None else statistics.mean(curve) if curve else None
    kind='unknown' if score is None else 'low' if score<=4 else 'high' if score>=16 else 'middle'
    p.update(ready=True,pre=pre,curve=curve,type=kind)

def admit(s):
    p=dict(id=len(s['people']),ready=False,left=False,consent='ja-draft-2',accepted=time.time())
    s['people'].append(p)
    return p
