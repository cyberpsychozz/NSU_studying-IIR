"""Adaptive follow-ups registered after observing the first constraint results."""
import json
import time
import math
import numpy as np


def resume_active_session(s):
    """Refresh one updated function without discarding already measured runs."""
    import ast
    source=(s.ROOT/'study.py').read_text()
    nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in ['constrained_generation','contrastive_generation']]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(s.ROOT/'study.py'),'exec'),s.__dict__)
    s.CONFIG.update(json.loads((s.ROOT/'config.json').read_text()))


def deduplicated_source_consensus(s):
    texts=[];log=[];start=time.perf_counter()
    for i,d in enumerate(s.DATA):
        by_text={}
        for p in s.POOL:
            text=p['texts'][i]
            if not s.format_reasons(d['dialogue'],text):
                by_text.setdefault(text,p['label'])
        candidates=list(by_text)
        if not candidates:
            candidates=[next(p for p in s.POOL if p['label']=='constrained_beam6')['texts'][i]]
        scores=s.consensus_and_source(d['dialogue'],candidates) if len(candidates)>1 else [0.]
        idx=int(np.argmax(scores));texts.append(candidates[idx])
        log.append(dict(id=d['id'],selected=by_text.get(candidates[idx],'fixed_fallback'),distinct_valid_candidates=len(candidates),scores=scores))
    s.FEATURES.append(dict(method='deduplicated_source_consensus',rows=log))
    s.measure('deduplicated_source_consensus',texts,time.perf_counter()-start,dict(pool=[p['label'] for p in s.POOL],deduplication='exact text',hard_gate=True))


def choice_judge(s):
    """Position-balanced teacher-forced choices using only the same frozen model."""
    texts=[];log=[];start=time.perf_counter()
    for i,d in enumerate(s.DATA):
        candidates=list(dict.fromkeys(p['texts'][i] for p in s.POOL if not s.format_reasons(d['dialogue'],p['texts'][i])))
        if not candidates:
            candidates=[next(p for p in s.POOL if p['label']=='constrained_beam6')['texts'][i]]
        totals=[0.]*len(candidates);rounds=[]
        for shift in range(len(candidates)):
            order=list(range(shift,len(candidates)))+list(range(shift))
            options='\n'.join(chr(65+j)+'. '+candidates[k] for j,k in enumerate(order))
            prompt=('Select the most accurate short summary of the dialogue. Prefer the summary that preserves '
                    'who did what and the final outcome. Reject invented events, reversed roles, and missed negations. '
                    'Answer with only the letter of the best option.\n\nDialogue:\n'+d['dialogue']+'\n\nOptions:\n'+options+'\n\nAnswer:')
            prefix=s.encode_prompt(prompt)
            scores=[s.completion_logprob(prefix,chr(65+j))[0] for j in range(len(order))]
            normalizer=max(scores)+math.log(sum(math.exp(x-max(scores)) for x in scores))
            for j,k in enumerate(order):totals[k]+=math.exp(scores[j]-normalizer)/len(candidates)
            rounds.append(dict(order=order,scores=scores))
        selected=int(np.argmax(totals));texts.append(candidates[selected])
        log.append(dict(id=d['id'],candidates=candidates,selection_scores=totals,rounds=rounds,selected=selected))
        print('Position-balanced judge',i+1,'/12',flush=True)
    s.FEATURES.append(dict(method='position_balanced_choice_judge',rows=log))
    s.measure('position_balanced_choice_judge',texts,time.perf_counter()-start,
              dict(hard_gate=True,pool=[p['label'] for p in s.POOL],rotations='all cyclic positions',deduplication='exact text',model='same frozen SmolLM2'))


def uncertainty(s):
    rng=np.random.default_rng(s.CONFIG['seed'])
    # Descriptive paired bootstrap on the repeatedly used validation set, not a held-out guarantee.
    results=[]
    for r in s.RUNS:
        delta=np.array([p['delta_vs_prior'] for p in r['predictions']])
        samples=delta[rng.integers(0,len(delta),size=(10000,len(delta)))].mean(axis=1)
        lo,hi=np.quantile(samples,[.025,.975])
        results.append(dict(label=r['label'],delta=r['delta'],paired_bootstrap_95=[float(lo),float(hi)],
                            caveat='Descriptive only: 12 reused validation examples; model selection bias is not corrected.'))
    (s.OUT/'uncertainty.json').write_text(json.dumps(results,indent=2))
    return results
