"""No-reference lexical source coverage, with only the allowed source documents."""
import json
import math
import time
from collections import Counter

import prose_checks as pc


def run(p):
    p.CONFIG.update(json.loads((p.ROOT/'config.json').read_text()))
    def content(text):
        return [t for t in p.e.SCORER._tokenizer.tokenize(text) if t not in p.e.STOP]
    docs=[content(d['dialogue']) for d in p.e.DATA]
    df=Counter(t for doc in docs for t in set(doc))
    idf=lambda t:math.log((1+len(docs))/(1+df.get(t,0)))+1
    def vector(words):
        return {t:min(n,3)*idf(t) for t,n in Counter(words).items()}
    def cosine(a,b):
        return sum(v*b.get(t,0) for t,v in a.items())/max(1e-12,math.sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values())))
    def weighted_f1(source,candidate):
        a,b=set(source),set(candidate)
        shared=sum(idf(t) for t in a&b)
        precision=shared/max(1e-12,sum(idf(t) for t in b))
        recall=shared/max(1e-12,sum(idf(t) for t in a))
        return 2*precision*recall/max(1e-12,precision+recall)
    pool=[dict(label=r['label'],predictions=r['predictions']) for r in p.e.INPUTS['candidates']]+[p.MATCHED]+list(p.GENERATED.values())
    start=time.perf_counter();outputs={k:[] for k in ['source_consensus_pool','tfidf_source_cosine','idf_source_f1']};logs=[]
    for i,d in enumerate(p.e.DATA):
        by_text={}
        for r in pool:
            text=r['predictions'][i]['prediction']
            if not pc.reasons(p.e,d['dialogue'],text):by_text.setdefault(text,r['label'])
        texts=list(by_text)
        if not texts:texts=[p.PREVIOUS['predictions'][i]['prediction']]
        consensus=p.e.consensus_and_source(d['dialogue'],texts) if len(texts)>1 else [0.]
        src=vector(docs[i])
        scores={'source_consensus_pool':consensus,
                'tfidf_source_cosine':[cosine(src,vector(content(t))) for t in texts],
                'idf_source_f1':[weighted_f1(docs[i],content(t)) for t in texts]}
        row=dict(id=d['id'],candidate_labels=[by_text.get(t,'previous_fixed_method') for t in texts],candidates=texts,selections={})
        for policy,values in scores.items():
            index=max(range(len(texts)),key=lambda j:values[j])
            outputs[policy].append(texts[index]);row['selections'][policy]=dict(index=index,scores=values)
        logs.append(row)
    for policy,texts in outputs.items():
        r=p.e.measure(policy,texts,time.perf_counter()-start,dict(policy=policy,pool=[r['label'] for r in pool],idf_fit='12original source dialogues only',prose_gate=True,generation_reused=True))
        r['strict_format_failures']=sum(bool(pc.reasons(p.e,d['dialogue'],x['prediction'])) for d,x in zip(p.e.DATA,r['predictions']))
    (p.e.OUT/'source_coverage_features.json').write_text(json.dumps(dict(idf={t:idf(t) for t in df},rows=logs),ensure_ascii=False,indent=2))
    return p.save()
