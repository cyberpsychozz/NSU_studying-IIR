import json, re, time, difflib, random, platform, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from rouge_score import rouge_scorer
OUT = Path('/content/validation_research_2026_12_09')
OUT.mkdir(exist_ok=True)
SEED = CONFIG['seed']
random.seed(SEED); np.random.seed(SEED)
validation = pd.DataFrame(INPUTS['validation'])
assert validation['id'].astype(str).tolist()==CONFIG['validation_ids']
assert len(validation)==12
scorer=rouge_scorer.RougeScorer(['rougeL'],use_stemmer=True)
def rouge(pred,ref):
    return scorer.score(str(ref),str(pred))['rougeL'].fmeasure
BASE=float(INPUTS['prior_config']['validation_rougeL'])
BASE_ROWS=INPUTS['prior_result']['predictions']
assert [r['id'] for r in BASE_ROWS]==CONFIG['validation_ids']
assert abs(np.mean([rouge(r['prediction'],r['reference']) for r in BASE_ROWS])-BASE)<1e-12
RESULTS=[]
FEATURE_LOG=[]
COMMON_CAPITALS=set('A An The I He She They It His Her Their Its We You This That These Those In On At By For From To After Before When While However Unfortunately Yes No Okay Please Summary Maybe And But Also As Both All'.lower().split())
CALENDAR=set('monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december am pm today tomorrow yesterday tonight noon midnight'.split())
STOP=set('a an the i you he she it we they his her their my your our its this that these those of to in on at for from with and or but is are was were be been being have has had do does did will would can could should shall may might not no yes so as by about than then there here very just'.split())

def source_features(dialogue,prediction):
    speakers=list(dict.fromkeys(re.findall(r'^([^:\n]{1,40}):',dialogue,re.M)))
    pattern=r'(?<!\w)(?:'+'|'.join(re.escape(s) for s in speakers)+r')\s*:'
    format_bad=float(bool(re.search(pattern,prediction))) if speakers else 0.0
    src_tokens=scorer._tokenizer.tokenize(dialogue)
    pred_tokens=scorer._tokenizer.tokenize(prediction)
    longest=difflib.SequenceMatcher(None,src_tokens,pred_tokens,autojunk=False).find_longest_match().size
    copy=(longest/max(1,len(pred_tokens))) if longest>=12 else 0.0
    src_lower=set(re.findall(r"[a-z]+",dialogue.lower()))
    caps=set(re.findall(r'\b[A-Z][a-z]+\b',prediction))
    caps={s.lower() for s in caps if s.lower() not in COMMON_CAPITALS and s.lower() not in CALENDAR}
    unsupported_caps=sorted(caps-src_lower)
    numbers=lambda s:set(x.replace(',','') for x in re.findall(r'\b\d[\d,]*(?::\d+)?\b',s))
    pred_num,src_num=numbers(prediction),numbers(dialogue)
    pred_cal=set(re.findall(r'[a-z]+',prediction.lower()))&CALENDAR
    src_cal=set(re.findall(r'[a-z]+',dialogue.lower()))&CALENDAR
    content=[t for t in pred_tokens if t not in STOP]
    content_precision=sum(t in set(src_tokens) for t in content)/max(1,len(content))
    return dict(dialogue_format=format_bad,long_copy=copy,
        unsupported_number=len(pred_num-src_num)/max(1,len(pred_num)),
        unsupported_capitalized_token=len(unsupported_caps)/max(1,len(caps)),
        unsupported_calendar=len(pred_cal-src_cal)/max(1,len(pred_cal)),
        source_content_precision_reward=content_precision,
        unsupported_names=unsupported_caps,unsupported_numbers=sorted(pred_num-src_num),unsupported_dates=sorted(pred_cal-src_cal),longest_copied_tokens=longest)

WEIGHTS=CONFIG['hypotheses'][0]['weights']
def select_candidate(dialogue,texts,policy):
    # No references are accepted by this function.
    consensus=[float(np.mean([rouge(t,other) for j,other in enumerate(texts) if i!=j])) for i,t in enumerate(texts)]
    features=[source_features(dialogue,t) for t in texts]
    scores=[]
    for score,f in zip(consensus,features):
        if policy=='format_only':
            score-=WEIGHTS['dialogue_format']*f['dialogue_format']
        elif policy=='format_and_source':
            for k,w in WEIGHTS.items():
                score+= (1 if k=='source_content_precision_reward' else -1)*w*f[k]
        elif policy!='consensus_only':raise ValueError(policy)
        scores.append(float(score))
    index=int(np.argmax(scores))
    return index,dict(consensus=consensus,features=features,selection_scores=scores)

def flush():
    (OUT/'runs.json').write_text(json.dumps(RESULTS,ensure_ascii=False,indent=2))
    (OUT/'config.json').write_text(json.dumps(CONFIG,ensure_ascii=False,indent=2))
    (OUT/'sources.json').write_text(json.dumps(SOURCES,ensure_ascii=False,indent=2))
    (OUT/'selection_features.json').write_text(json.dumps(FEATURE_LOG,ensure_ascii=False,indent=2))
    pd.DataFrame([{k:v for k,v in r.items() if k not in ['predictions','method_config','plans']} for r in RESULTS]).to_csv(OUT/'comparison.csv',index=False)

def measure(label,predictions,generation_seconds,selection_seconds,method_config,plans=None):
    assert len(predictions)==12
    rows=[]
    for i,(pred,(_,row)) in enumerate(zip(predictions,validation.iterrows())):
        value=rouge(pred,row['summary'])
        delta=value-BASE_ROWS[i]['rougeL']
        rows.append(dict(id=str(row['id']),prediction=pred,reference=row['summary'],rougeL=value,delta_vs_prior=delta))
    deltas=[r['delta_vs_prior'] for r in rows]
    record=dict(label=label,rougeL=float(np.mean([r['rougeL'] for r in rows])),delta=float(np.mean(deltas)),wins=sum(d>1e-12 for d in deltas),ties=sum(abs(d)<=1e-12 for d in deltas),losses=sum(d< -1e-12 for d in deltas),generation_seconds=generation_seconds,selection_seconds=selection_seconds,method_config=method_config,predictions=rows)
    if plans is not None:record['plans']=plans
    RESULTS.append(record);flush()
    print('RESULT',json.dumps({k:v for k,v in record.items() if k not in ['predictions','method_config','plans']}),flush=True)
    return record

OLD_POOL=INPUTS['candidates']
old_generation_seconds=sum(r['seconds'] for r in OLD_POOL)
CACHED_RESULTS={}
for policy in ['consensus_only','format_only','format_and_source']:
    preds=[];start=time.perf_counter()
    for i,(_,row) in enumerate(validation.iterrows()):
        texts=[r['predictions'][i]['prediction'] for r in OLD_POOL]
        idx,features=select_candidate(row['dialogue'],texts,policy)
        preds.append(texts[idx]);FEATURE_LOG.append(dict(method='cached_'+policy,id=str(row['id']),selected=OLD_POOL[idx]['label'],**features))
    elapsed=time.perf_counter()-start
    if policy=='consensus_only':
        assert preds==[r['prediction'] for r in BASE_ROWS]
    CACHED_RESULTS[policy]=measure('cached_'+policy,preds,old_generation_seconds,elapsed,{'policy':policy,'weights':WEIGHTS,'pool':[r['label'] for r in OLD_POOL],'generation_reused':True})
print('CACHED_RERANKING_COMPLETE',flush=True)
