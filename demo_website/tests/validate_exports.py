"""Independently validate saved CSVs and key feature arithmetic (not model performance)."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from backend.contracts import Event,difficulty_label
from backend.features import PREDICTORS

def rows(path):
    with path.open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))

def validate(root):
    event_ids=set()
    summary={}
    for mode in ['human','synthetic']:
        attempts=rows(root/mode/'attempts.csv')
        features=rows(root/mode/'task_features.csv')
        events=rows(root/mode/'events.csv')
        amap={a['task_attempt_id']:a for a in attempts}
        fmap={f['task_attempt_id']:f for f in features}
        assert len(amap)==len(attempts)==len(fmap)==len(features)
        assert set(amap)==set(fmap)
        grouped=defaultdict(list)
        for e in events:
            assert e['study_mode']==mode and e['event_id'] not in event_ids
            event_ids.add(e['event_id'])
            # Export v2 adds study metadata; only original allowlisted wire fields
            # belong in the event contract. Legacy v1 exports remain supported.
            payload={k:e[k] for k in Event.model_fields}
            payload['metadata']=json.loads(payload['metadata'])
            payload['timestamp']=int(payload['timestamp'])
            payload['sequence_no']=int(payload['sequence_no'])
            payload['element_key']=payload['element_key'] or None
            Event.model_validate(payload)
            a=amap[e['task_attempt_id']]
            assert e['participant_id']==a['participant_id'] and e['session_id']==a['session_id']
            for key in ('study_phase','protocol_version','consent_policy_version','instrument_version'):
                if key in e: assert e[key]==a[key]
            grouped[e['task_attempt_id']].append(payload)
        for id,a in amap.items():
            f=fmap[id]
            assert f['study_mode']==mode==a['study_mode']
            g=sorted(grouped[id],key=lambda e:e['sequence_no'])
            assert [e['sequence_no'] for e in g]==list(range(1,len(g)+1))
            assert all(x['timestamp']<=y['timestamp'] for x,y in zip(g,g[1:]))
            if mode=='synthetic':
                assert f['difficulty_binary']==f['difficulty_rating_1_5']==''
                assert f.get('difficulty_rating_1_7','')==''
            else:
                assert not f['scenario_id']
            if f['capture_valid']=='False':
                assert all(f[p]=='' for p in PREDICTORS)
                continue
            assert g[0]['event_type']=='task_start' and g[-1]['event_type']=='task_end'
            assert sum(e['event_type']=='task_start' for e in g)==sum(e['event_type']=='task_end' for e in g)==1
            assert int(f['duration_ms'])==g[-1]['timestamp'] and g[0]['timestamp']==0
            assert int(f['click_count'])==sum(e['event_type']=='click' for e in g)
            assert int(f['keypress_count'])==sum(e['event_type']=='keydown' for e in g)
            unique={e['element_key'] for e in g if e['event_type'] in {'click','focusin','input_change'} and e['element_key']}
            assert int(f['unique_interacted_elements'])==len(unique)
            errors={(e['metadata']['validation_cycle_id'],e['element_key'],e['metadata']['rule']) for e in g if e['event_type']=='validation_error'}
            assert int(f['validation_error_count'])==len(errors)
            submits=[e['metadata']['submit_attempt_id'] for e in g if e['event_type']=='submit_attempt']
            results=[e for e in g if e['event_type']=='submit_result']
            assert len(submits)==len(set(submits))==len(results)
            assert set(submits)=={e['metadata']['submit_attempt_id'] for e in results}
            assert int(f['submit_attempt_count'])==len(submits)
            assert int(f['failed_submit_count'])==sum(e['metadata']['result']!='success' for e in results)
        if mode=='human':
            ratings=rows(root/mode/'ratings.csv')
            assert len({r['task_attempt_id'] for r in ratings})==len(ratings)
            for r in ratings:
                assert r['study_mode']=='human' and r['task_attempt_id'] in amap
                rating=int(r['difficulty_rating_1_5']) if r['difficulty_rating_1_5'] else None
                expected=difficulty_label(rating)
                assert r['difficulty_binary']==('' if expected is None else str(expected))
                newer=r.get('difficulty_rating_1_7','')
                if newer:
                    assert 1<=int(newer)<=7 and rating is None and r['difficulty_binary']==''
                    assert r.get('instrument_version')=='eyenalyzer-style-1-7-v1'
                row=fmap[r['task_attempt_id']]
                for key in ('difficulty_rating_1_5','difficulty_binary','difficulty_rating_1_7'):
                    assert row.get(key,'')==r.get(key,'')
            for f in rows(root/mode/'labeled_training.csv'):
                assert f['study_mode']=='human' and f['capture_valid']=='True' and f['difficulty_binary'] in {'0','1'}
        summary[mode]={'events':len(events),'attempts':len(attempts),'task_features':len(features)}
    result={'status':'passed','unique_events':len(event_ids),'rows':summary,'checks':'saved CSV schema, references, ordering, boundaries, core arithmetic, submission pairing, nulls and study-mode separation'}
    (root/'saved_csv_verification.json').write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]/'exports')
    args=p.parse_args()
    print(json.dumps(validate(args.root),indent=2))
