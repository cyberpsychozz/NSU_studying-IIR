"""Validation-only experiments. Model operations require a Google Colab GPU."""
import json
import re
import time
import random
import hashlib
import difflib
import platform
from pathlib import Path

import numpy as np
import pandas as pd
from rouge_score import rouge_scorer

ROOT = Path('/content/preprocessing_research_2026_12_10')
OUT = ROOT / 'results'
OUT.mkdir(parents=True, exist_ok=True)
CONFIG = json.loads((ROOT / 'engine_config.json').read_text())
INPUTS = json.loads((ROOT / 'inputs.json').read_text())
PRIOR = json.loads((ROOT / 'prior_research_runs.json').read_text())
DATA = INPUTS['validation']
assert len(DATA) == 12
assert [str(r['id']) for r in DATA] == CONFIG['validation_ids']
SCORER = rouge_scorer.RougeScorer(['rougeL'], use_stemmer=True)
RUNS, FEATURES, LIKELIHOODS = [], [], []
BASE_ROWS = INPUTS['prior_result']['predictions']
BASE = CONFIG['baseline']
MODEL = TOKENIZER = None
POOL = [{'label':r['label'], 'texts':[p['prediction'] for p in r['predictions']],
         'generation_seconds':r['seconds']} for r in INPUTS['candidates']]
STOP = set('a an the i you he she it we they his her their my your our its this that these those of to in on at for from with and or but is are was were be been being have has had do does did will would can could should shall may might not no yes so as by about than then there here very just'.split())
COMMON_CAPITALS = set('A An The I He She They It His Her Their Its We You This That These Those In On At By For From To After Before When While However Unfortunately Yes No Okay Please Summary Maybe And But Also As Both All'.lower().split())
CALENDAR = set('monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december am pm today tomorrow yesterday tonight noon midnight'.split())


def rouge(pred, ref):
    return SCORER.score(str(ref), str(pred))['rougeL'].fmeasure


def speakers(dialogue):
    return list(dict.fromkeys(re.findall(r'^([^:\n]{1,40}):', dialogue, re.M)))


def format_reasons(dialogue, text):
    """Only source and candidate are accepted; never a reference."""
    names = speakers(dialogue)
    pattern = r'(?<!\w)(?:' + '|'.join(re.escape(s) for s in names) + r')\s*:'
    reasons = []
    if not text.strip():
        reasons.append('empty')
    if names and re.search(pattern, text):
        reasons.append('speaker_colon')
    lines = [s.strip() for s in dialogue.splitlines() if s.strip()]
    if sum(line in text for line in lines) >= 2:
        reasons.append('copied_multiple_turns')
    return reasons


def source_features(dialogue, text):
    src = SCORER._tokenizer.tokenize(dialogue)
    pred = SCORER._tokenizer.tokenize(text)
    longest = difflib.SequenceMatcher(None, src, pred, autojunk=False).find_longest_match().size
    src_words = set(re.findall(r'[a-z]+', dialogue.lower()))
    caps = {s.lower() for s in re.findall(r'\b[A-Z][a-z]+\b', text)} - COMMON_CAPITALS - CALENDAR
    nums = lambda s: set(x.replace(',', '') for x in re.findall(r'\b\d[\d,]*(?::\d+)?\b', s))
    pn, sn = nums(text), nums(dialogue)
    pc = set(re.findall(r'[a-z]+', text.lower())) & CALENDAR
    sc = src_words & CALENDAR
    content = [t for t in pred if t not in STOP]
    return dict(dialogue_format=float(bool(format_reasons(dialogue, text))),
                long_copy=longest/max(1,len(pred)) if longest >= 12 else 0.,
                unsupported_number=len(pn-sn)/max(1,len(pn)),
                unsupported_capitalized_token=len(caps-src_words)/max(1,len(caps)),
                unsupported_calendar=len(pc-sc)/max(1,len(pc)),
                source_content_precision_reward=sum(t in set(src) for t in content)/max(1,len(content)),
                unsupported_names=sorted(caps-src_words), unsupported_numbers=sorted(pn-sn),
                unsupported_dates=sorted(pc-sc), longest_copied_tokens=longest,
                rejection_reasons=format_reasons(dialogue,text))


def flush():
    for name,obj in [('runs',RUNS),('selection_features',FEATURES),('likelihoods',LIKELIHOODS),('config',CONFIG)]:
        (OUT/f'{name}.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
    pd.DataFrame([{k:v for k,v in r.items() if k not in ['predictions','method']} for r in RUNS]).to_csv(OUT/'comparison.csv',index=False)


def measure(label, texts, seconds, method):
    assert len(texts)==len(DATA)
    rows=[]
    for i,(r,text) in enumerate(zip(DATA,texts)):
        value=rouge(text,r['summary'])
        rows.append(dict(id=str(r['id']),prediction=text,reference=r['summary'],rougeL=value,
                         delta_vs_prior=value-BASE_ROWS[i]['rougeL'],**source_features(r['dialogue'],text)))
    delta=[r['delta_vs_prior'] for r in rows]
    result=dict(label=label,rougeL=float(np.mean([r['rougeL'] for r in rows])),
                delta=float(np.mean(delta)),wins=sum(d>1e-12 for d in delta),
                ties=sum(abs(d)<=1e-12 for d in delta),losses=sum(d< -1e-12 for d in delta),
                format_failures=sum(bool(r['rejection_reasons']) for r in rows),
                long_copy_cases=sum(r['longest_copied_tokens']>=12 for r in rows),
                elapsed_seconds=seconds,method=method,predictions=rows)
    RUNS.append(result);flush()
    print('RESULT',label,round(result['rougeL'],6),'format failures',result['format_failures'],flush=True)
    return result


def table():
    return pd.DataFrame([{k:v for k,v in r.items() if k not in ['predictions','method']} for r in RUNS]).sort_values('rougeL',ascending=False)


def load_model():
    global MODEL,TOKENIZER,TORCH
    import os
    import torch
    import transformers
    from transformers import AutoTokenizer,AutoModelForCausalLM
    assert 'COLAB_RELEASE_TAG' in os.environ or Path('/content').is_dir(), 'Use Google Colab only'
    assert torch.cuda.is_available(), 'Google Colab GPU required'
    TORCH=torch
    random.seed(CONFIG['seed']);np.random.seed(CONFIG['seed'])
    torch.manual_seed(CONFIG['seed']);torch.cuda.manual_seed_all(CONFIG['seed'])
    TOKENIZER=AutoTokenizer.from_pretrained(CONFIG['model_id'],revision=CONFIG['model_revision'])
    MODEL=AutoModelForCausalLM.from_pretrained(CONFIG['model_id'],revision=CONFIG['model_revision'],torch_dtype=torch.float16).to('cuda').eval()
    TOKENIZER.pad_token=TOKENIZER.eos_token
    assert MODEL.config._commit_hash==CONFIG['model_revision']
    env=dict(model=CONFIG['model_id'],revision=MODEL.config._commit_hash,gpu=torch.cuda.get_device_name(0),
             torch=torch.__version__,transformers=transformers.__version__,python=platform.python_version(),seed=CONFIG['seed'])
    (OUT/'environment.json').write_text(json.dumps(env,indent=2))
    print(env,flush=True)
    spec=INPUTS['candidates'][0]
    check=[]
    for i in [0,7]:
        text=generate(spec['instruction'].format(dialogue=DATA[i]['dialogue']),spec['system'],spec['config'])
        check.append(dict(id=DATA[i]['id'],exact_match=text==spec['predictions'][i]['prediction']))
    (OUT/'replay_checks.json').write_text(json.dumps(check,indent=2))
    assert all(c['exact_match'] for c in check), 'Replay mismatch: stop experiments'
    print('Exact replay passed',flush=True)


def encode_prompt(user,system='You are a helpful assistant.'):
    return TOKENIZER.apply_chat_template([{'role':'system','content':system},{'role':'user','content':user}],
        tokenize=True,add_generation_prompt=True,return_tensors='pt').to('cuda')


def generate(user,system='You are a helpful assistant.',config=None,processors=None):
    ids=encode_prompt(user,system)
    kwargs=dict(config or CONFIG['generation'])
    if processors is not None:
        kwargs['logits_processor']=processors
    with TORCH.inference_mode():
        out=MODEL.generate(input_ids=ids,attention_mask=TORCH.ones_like(ids),pad_token_id=TOKENIZER.eos_token_id,**kwargs)
    return TOKENIZER.decode(out[0,ids.shape[1]:],skip_special_tokens=True).strip()


def consensus_and_source(dialogue,texts):
    cons=[float(np.mean([rouge(t,o) for j,o in enumerate(texts) if i!=j])) for i,t in enumerate(texts)]
    result=[]
    for score,text in zip(cons,texts):
        f=source_features(dialogue,text)
        for key,w in CONFIG['selection']['source_weights'].items():
            score+=(1 if key=='source_content_precision_reward' else -1)*w*f[key]
        result.append(float(score))
    return result


def select(dialogue,texts,scores,hard_gate=True):
    eligible=[i for i,t in enumerate(texts) if not hard_gate or not format_reasons(dialogue,t)]
    if not eligible:
        return None
    return max(eligible,key=lambda i:scores[i])


def format_diagnostics():
    rows=[]
    for r in PRIOR:
        rows.append(dict(label=r['label'],rougeL=r['rougeL'],
                         format_failures=sum(bool(format_reasons(d['dialogue'],p['prediction'])) for d,p in zip(DATA,r['predictions']))))
    for p in POOL:
        rows.append(dict(label=p['label'],rougeL=float(np.mean([rouge(t,d['summary']) for t,d in zip(p['texts'],DATA)])),
                         format_failures=sum(bool(format_reasons(d['dialogue'],t)) for d,t in zip(DATA,p['texts']))))
    return pd.DataFrame(rows)


def constrained_generation(spec_index=0,label='constrained_beam6'):
    from transformers import LogitsProcessor,LogitsProcessorList
    class SourceConstraint(LogitsProcessor):
        def __init__(self,dialogue,prompt_len):
            self.prompt_len=prompt_len
            self.patterns=[]
            for name in speakers(dialogue):
                for prefix in ['', ' ', '\n']:
                    seq=TOKENIZER.encode(prefix+name+':',add_special_tokens=False)
                    if len(seq)>1:
                        self.patterns.append(seq)
            tokens=TOKENIZER.encode(dialogue,add_special_tokens=False)
            n=CONFIG['hypotheses'][2]['max_matching_source_token_ngram']
            self.continuations={}
            for i in range(len(tokens)-n+1):
                self.continuations.setdefault(tuple(tokens[i:i+n-1]),set()).add(tokens[i+n-1])
            self.n=n
        def __call__(self,input_ids,scores):
            for row,ids in enumerate(input_ids[:,self.prompt_len:].tolist()):
                banned=set()
                for seq in self.patterns:
                    if len(ids)>=len(seq)-1 and ids[-(len(seq)-1):]==seq[:-1]:
                        banned.add(seq[-1])
                if len(ids)>=self.n-1:
                    banned.update(self.continuations.get(tuple(ids[-(self.n-1):]),set()))
                if banned:
                    scores[row,list(banned)]=-float('inf')
            return scores
    spec=INPUTS['candidates'][spec_index]
    texts=[];start=time.perf_counter()
    for i,d in enumerate(DATA):
        user=spec['instruction'].format(dialogue=d['dialogue'])
        ids=encode_prompt(user,spec['system'])
        processors=LogitsProcessorList([SourceConstraint(d['dialogue'],ids.shape[1])])
        text=generate(user,spec['system'],spec['config'],processors)
        texts.append(text)
        (OUT/(label+'_progress.json')).write_text(json.dumps(texts,ensure_ascii=False,indent=2))
        print(label,i+1,'/12',flush=True)
    seconds=time.perf_counter()-start
    measure(label,texts,seconds,dict(CONFIG['hypotheses'][2],matched_original=spec['label'],generation_config=spec['config']))
    POOL.append(dict(label=label,texts=texts,generation_seconds=seconds))


def hard_gate_experiments():
    # Fixed fallback candidates are the constrained generation, independent of references.
    fallback=next(p for p in POOL if p['label']=='constrained_beam6')
    for name,pool in [('old3',POOL[:3]),('expanded4',POOL[:4])]:
        texts=[];log=[];start=time.perf_counter()
        for i,d in enumerate(DATA):
            candidates=[p['texts'][i] for p in pool]
            scores=consensus_and_source(d['dialogue'],candidates)
            idx=select(d['dialogue'],candidates,scores)
            text=candidates[idx] if idx is not None else fallback['texts'][i]
            texts.append(text)
            log.append(dict(id=d['id'],selected=pool[idx]['label'] if idx is not None else 'fixed_constrained_fallback',
                            rejected=[bool(format_reasons(d['dialogue'],t)) for t in candidates],scores=scores,
                            fallback_valid=not bool(format_reasons(d['dialogue'],text))))
        FEATURES.append(dict(method='hard_gate_'+name,rows=log))
        measure('hard_gate_'+name,texts,time.perf_counter()-start,dict(policy='hard_gate_source_consensus',pool=[p['label'] for p in pool],fallback='constrained_beam6'))


def completion_logprob(prefix_ids,text):
    """Score only completion tokens; never score prompt tokens or a reference."""
    tokens=TOKENIZER(text,add_special_tokens=False,return_tensors='pt').input_ids.to('cuda')
    if not tokens.shape[1]:
        return -100.,0
    all_ids=TORCH.cat([prefix_ids,tokens],dim=1)
    n=prefix_ids.shape[1]
    with TORCH.inference_mode():
        logits=MODEL(input_ids=all_ids,attention_mask=TORCH.ones_like(all_ids),use_cache=False).logits[0,n-1:-1].float()
        values=TORCH.log_softmax(logits,dim=-1).gather(1,tokens[0,:,None]).squeeze(1)
    return float(values.mean().item()),int(tokens.shape[1])


LIKELIHOOD_PROMPT='Summarize the following dialogue in one or two concise third-person sentences. Preserve the people, actions and final decisions. Output only the summary.\n\nDialogue:\n{dialogue}\n\nSummary:'


def likelihood_experiments(pool_label='old3',pool=None):
    pool=pool or POOL[:3]
    start=time.perf_counter();records=[]
    # No references are read in this scoring loop.
    for i,d in enumerate(DATA):
        dialogue=d['dialogue']
        cp=encode_prompt(LIKELIHOOD_PROMPT.format(dialogue=dialogue))
        up=encode_prompt(LIKELIHOOD_PROMPT.format(dialogue='(No dialogue provided.)'))
        reverse_empty=encode_prompt('Reconstruct the original dialogue from this summary.\n\nSummary:\n(No summary provided.)\n\nOriginal dialogue:')
        reverse_base,_=completion_logprob(reverse_empty,dialogue)
        candidates=[]
        for p in pool:
            text=p['texts'][i]
            cond,n=completion_logprob(cp,text)
            uncond,_=completion_logprob(up,text)
            reverse_prefix=encode_prompt('Reconstruct the original dialogue from this summary.\n\nSummary:\n'+text+'\n\nOriginal dialogue:')
            rev,_=completion_logprob(reverse_prefix,dialogue)
            candidates.append(dict(label=p['label'],conditional=cond,unconditional=uncond,pmi=cond-0.5*uncond,
                                   reverse_support=rev-reverse_base,tokens=n))
        records.append(dict(id=d['id'],candidates=candidates))
        print('Likelihood',pool_label,i+1,'/12',flush=True)
    LIKELIHOODS.append(dict(pool=pool_label,rows=records,seconds=time.perf_counter()-start))
    for policy in ['conditional','pmi','reverse_support']:
        texts=[];log=[]
        for i,(d,row) in enumerate(zip(DATA,records)):
            candidates=[p['texts'][i] for p in pool]
            scores=[c[policy] for c in row['candidates']]
            idx=select(d['dialogue'],candidates,scores)
            fallback=next(p for p in POOL if p['label']=='constrained_beam6')['texts'][i]
            texts.append(candidates[idx] if idx is not None else fallback)
            log.append(dict(id=d['id'],selected=pool[idx]['label'] if idx is not None else 'fixed_constrained_fallback',scores=scores))
        FEATURES.append(dict(method=pool_label+'_'+policy,rows=log))
        measure(pool_label+'_'+policy,texts,time.perf_counter()-start,dict(policy=policy,pool=[p['label'] for p in pool],hard_gate=True,pmi_alpha=0.5))
    flush()


def contrastive_generation(alpha=0.25,label='context_aware_decoding',stop_at_chat_boundaries=False):
    """Context-aware decoding using the same model with and without source."""
    ratio=0.1;texts=[];start=time.perf_counter();traces=[]
    stop_ids={TOKENIZER.eos_token_id}
    if stop_at_chat_boundaries:
        stop_ids.update(TOKENIZER.convert_tokens_to_ids(t) for t in ['<|endoftext|>','<|im_start|>'])
    for i,d in enumerate(DATA):
        positive=encode_prompt(LIKELIHOOD_PROMPT.format(dialogue=d['dialogue']))
        negative=encode_prompt(LIKELIHOOD_PROMPT.format(dialogue='(No dialogue provided.)'))
        pos_cache=neg_cache=None;generated=[];stopped_on=None
        with TORCH.inference_mode():
            for step in range(64):
                a=MODEL(input_ids=positive,past_key_values=pos_cache,use_cache=True)
                b=MODEL(input_ids=negative,past_key_values=neg_cache,use_cache=True) if alpha else None
                pos_cache=a.past_key_values
                if b is not None:neg_cache=b.past_key_values
                lp=TORCH.log_softmax(a.logits[0,-1].float(),dim=-1)
                ln=TORCH.log_softmax(b.logits[0,-1].float(),dim=-1) if b is not None else lp
                score=(1+alpha)*lp-alpha*ln
                score[lp<lp.max()+np.log(ratio)]=-float('inf')
                # Prevent a generated three-token loop, using generated text only.
                if len(generated)>=2:
                    for j in range(len(generated)-2):
                        if generated[j:j+2]==generated[-2:]:
                            score[generated[j+2]]=-float('inf')
                next_id=int(score.argmax().item())
                if next_id in stop_ids:
                    stopped_on=next_id
                    break
                generated.append(next_id)
                positive=negative=TORCH.tensor([[next_id]],device='cuda')
        text=TOKENIZER.decode(generated,skip_special_tokens=True).strip()
        texts.append(text)
        traces.append(dict(id=d['id'],generated_token_ids=generated,stopped_on=stopped_on,
                           stop_token=TOKENIZER.decode([stopped_on]) if stopped_on is not None else None))
        (OUT/(label+'_progress.json')).write_text(json.dumps(texts,ensure_ascii=False,indent=2))
        print(label,i+1,'/12',flush=True)
    seconds=time.perf_counter()-start
    (OUT/(label+'_token_trace.json')).write_text(json.dumps(traces,indent=2))
    measure(label,texts,seconds,dict(CONFIG['hypotheses'][3],alpha=alpha,no_repeat_ngram_size=3,stop_ids=sorted(stop_ids)))
    POOL.append(dict(label=label,texts=texts,generation_seconds=seconds))
    (OUT/'candidate_pool.json').write_text(json.dumps(POOL,ensure_ascii=False,indent=2))


def export_results():
    import shutil
    flush()
    summary=dict(baseline=BASE,best=max(({k:v for k,v in r.items() if k not in ['predictions','method']} for r in RUNS),key=lambda r:r['rougeL']),
                 examples=12,warning='Repeated validation only. Likelihood and source overlap do not prove factual correctness.',
                 input_sha256=hashlib.sha256((ROOT/'inputs.json').read_bytes()).hexdigest())
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    shutil.make_archive(str(ROOT/'colab_results'),'zip',OUT)
    return table()
