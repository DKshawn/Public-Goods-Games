"""Descriptive H1 template, not a significance test. Read an anonymous JSON export."""
import collections
import json
import sys

def outcomes(export):
    by_id=collections.defaultdict(dict)
    for row in export['rounds']:
        by_id[row['id']][row['round']]=row
    result=[]
    for person in export['participants']:
        rows=by_id[person['id']]
        if not all(t in rows and rows[t]['amount'] is not None for t in range(5,9)) or 9 not in rows:
            continue
        first=rows[9]
        if first['moved'] or sum(rows[t]['amount'] for t in range(5,9))<=16:
            continue
        window=[rows.get(t,{}).get('amount') for t in range(9,17)]
        zeros=[t for t,v in enumerate(window,9) if v==0]
        result.append(dict(id=person['id'],arm=first['arm'],role=first['role'],protected=person['protected'],
                           first_observed_zero=min(zeros,default=None),complete=None not in window))
    return result

if __name__=='__main__':
    with open(sys.argv[1]) as f: print(json.dumps(outcomes(json.load(f)),indent=2))
