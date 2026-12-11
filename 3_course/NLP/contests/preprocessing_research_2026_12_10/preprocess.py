"""Conservative, source-only dialogue preprocessing. All model calls stay in Colab."""
import json
import re
import time
import hashlib
import platform
from pathlib import Path

import engine as e

ROOT=Path('/content/preprocessing_research_2026_12_10')
CONFIG=json.loads((ROOT/'config.json').read_text())
SOURCES=json.loads((ROOT/'sources.json').read_text())
PRIOR=json.loads((ROOT/'prior_runs.json').read_text())
PREVIOUS=next(r for r in PRIOR if r['label']=='hard_gate_old3')
MATCHED=next(r for r in PRIOR if r['label']=='constrained_beam6')
e.BASE=PREVIOUS['rougeL']
e.BASE_ROWS=PREVIOUS['predictions']
TRANSFORM_LOG=[]
GENERATED={}

# No lexical corpus, POS tagger or additional model is loaded.
CONTRACTIONS={
    "can't":"cannot", "cannot":"cannot", "won't":"will not", "don't":"do not",
    "doesn't":"does not", "didn't":"did not", "isn't":"is not", "aren't":"are not",
    "wasn't":"was not", "weren't":"were not", "haven't":"have not", "hasn't":"has not",
    "hadn't":"had not", "couldn't":"could not", "wouldn't":"would not", "shouldn't":"should not",
    "i'm":"I am", "i've":"I have", "i'll":"I will", "we're":"we are", "we've":"we have",
    "we'll":"we will", "you're":"you are", "you've":"you have", "you'll":"you will",
    "they're":"they are", "they've":"they have", "they'll":"they will",
    'dont':'do not','doesnt':'does not','didnt':'did not','cant':'cannot',
}
CHAT={'u':'you','pls':'please','plz':'please','thx':'thanks','w8':'wait','cu':'see you'}
CUE=re.compile(r"\b(?:no|not|never|cannot|neither|without)\b|\b\w+n['’]t\b|\bbad luck\b",re.I)


def turns(dialogue):
    result=[]
    for line in dialogue.split('\n'):
        match=re.match(r'^([^:\n]{1,40}):(.*)$',line)
        result.append((match.group(1),match.group(2)) if match else (None,line))
    return result


def normalize(text):
    text=text.replace('’',"'")
    pattern=r'(?<!\w)(?:'+'|'.join(re.escape(w) for w in sorted(CONTRACTIONS,key=len,reverse=True))+r')(?!\w)'
    text=re.sub(pattern,lambda m:CONTRACTIONS[m.group().lower()],text,flags=re.I)
    pattern=r'\b(?:'+'|'.join(CHAT)+r')\b'
    return re.sub(pattern,lambda m:CHAT[m.group().lower()],text,flags=re.I)


def map_utterances(dialogue,fn):
    return '\n'.join((name+':'+fn(text,name)) if name is not None else fn(text,None) for name,text in turns(dialogue))


def quote_narration(dialogue):
    transformed=[]
    for name,text in turns(dialogue):
        if name is None:
            transformed.append(text)
        else:
            verb='asked' if '?' in text else 'said'
            # JSON quoting is reversible, including embedded quotes and whitespace.
            transformed.append(name+' '+verb+', '+json.dumps(text,ensure_ascii=False)+'.')
    return '\n'.join(transformed)


def anchor_first_person(text,name):
    if name is None:return text
    text=text.replace('’',"'")
    for pattern,replacement in [(r"\bi'm\b",name+' is'),(r"\bi've\b",name+' has'),(r"\bi'll\b",name+' will')]:
        text=re.sub(pattern,lambda _:replacement,text,flags=re.I)
    # First-person identity is certain. Second-person addressee and third-person coreference are not.
    for pattern,replacement in [(r'\bmyself\b',name),(r'\bmy\b',name+"'s"),(r'\bme\b',name),(r'\bi\b',name)]:
        text=re.sub(pattern,lambda _:replacement,text,flags=re.I)
    return text


def anchored_narration(dialogue):
    return '\n'.join((name+(' asked: ' if '?' in text else ' said: ')+anchor_first_person(text,name)) if name else text for name,text in turns(dialogue))


def entity_inventory(dialogue):
    names=e.speakers(dialogue)
    spans=list(dict.fromkeys(m.group() for m in re.finditer(r'\b[A-Z][A-Za-z]+(?:\s+[A-Z][a-z]+)?\b',dialogue)))
    spans=[s for s in spans if s.lower() not in e.COMMON_CAPITALS and s not in names][:24]
    nums=list(dict.fromkeys(m.group() for m in re.finditer(r'\b\d[\d,]*(?::\d+)?(?:\s?(?:am|pm))?\b',dialogue,re.I)))
    dates=list(dict.fromkeys(m.group() for m in re.finditer(r'\b(?:'+'|'.join(sorted(e.CALENDAR))+r')\b',dialogue,re.I)))
    return ('Source spellings only; this list does not state any relationships or agreements.\n'
            +'Speakers: '+', '.join(names)+'\n'
            +'Other capitalized spans: '+', '.join(spans)+'\n'
            +'Numbers and times: '+', '.join(nums)+'\n'
            +'Calendar words: '+', '.join(dates))


def transform(dialogue,label):
    if label=='chat_normalized':
        return map_utterances(dialogue,lambda text,_:normalize(text))
    if label=='narrative_quotes':
        return quote_narration(dialogue)
    if label=='first_person_anchored':
        return anchored_narration(dialogue)
    if label=='entity_inventory':
        return dialogue+'\n\n'+entity_inventory(dialogue)
    if label=='negative_cue_inventory':
        lines=[line for line in dialogue.splitlines() if CUE.search(line)][:6]
        return dialogue+'\n\nVerbatim source turns containing negative cues; interpret each in context:\n'+'\n'.join(lines)
    if label=='normalized_quotes':
        return quote_narration(map_utterances(dialogue,lambda text,_:normalize(text)))
    if label=='anchored_entity_inventory':
        return anchored_narration(dialogue)+'\n\n'+entity_inventory(dialogue)
    raise ValueError(label)


def check_transformations():
    records=[]
    for d in e.DATA:
        source=d['dialogue']
        names=e.speakers(source)
        numbers=re.findall(r'\b\d[\d,]*(?::\d+)?\b',source)
        for hypothesis in CONFIG['hypotheses']:
            label=hypothesis['label'];value=transform(source,label)
            assert all(name in value for name in names)
            assert all(number in value for number in numbers)
            assert len(turns(source))==len(source.split('\n'))
            if label=='narrative_quotes':
                # Check that every source utterance can be recovered byte-for-byte.
                for (name,text),line in zip(turns(source),value.split('\n')):
                    if name:
                        payload=line[len(name)+len(' asked, ' if '?' in text else ' said, '):-1]
                        assert json.loads(payload)==text
            records.append(dict(id=d['id'],label=label,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                                source_characters=len(source),transformed_characters=len(value),transformed_input=value))
    (e.OUT/'transformations.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
    return e.pd.DataFrame([{k:v for k,v in x.items() if k not in ['source_sha256','transformed_input']} for x in records])


def setup(reuse=None):
    import torch,transformers
    assert torch.cuda.is_available(),'Google Colab GPU required'
    if reuse is not None and getattr(reuse,'MODEL',None) is not None:
        assert reuse.MODEL.config._commit_hash==CONFIG['revision']
        e.MODEL,e.TOKENIZER,e.TORCH=reuse.MODEL,reuse.TOKENIZER,torch
        print('Reused the same frozen model in the same Colab runtime',flush=True)
    else:
        e.load_model()
    environment=dict(model=CONFIG['model_id'],revision=e.MODEL.config._commit_hash,gpu=torch.cuda.get_device_name(0),
                     torch=torch.__version__,transformers=transformers.__version__,python=platform.python_version(),seed=CONFIG['seed'])
    (e.OUT/'environment.json').write_text(json.dumps(environment,indent=2))
    replay=[]
    spec=e.INPUTS['candidates'][0]
    for i in [0,7]:
        result=e.generate(spec['instruction'].format(dialogue=e.DATA[i]['dialogue']),spec['system'],spec['config'])
        replay.append(dict(id=e.DATA[i]['id'],exact_match=result==spec['predictions'][i]['prediction']))
    (e.OUT/'replay_checks.json').write_text(json.dumps(replay,indent=2))
    assert all(r['exact_match'] for r in replay),'Environment drift: stop before experiments'
    (e.OUT/'research_config.json').write_text(json.dumps(CONFIG,ensure_ascii=False,indent=2))
    (e.OUT/'sources.json').write_text(json.dumps(SOURCES,ensure_ascii=False,indent=2))
    print(environment,flush=True)
    e.measure('previous_best_cached',[p['prediction'] for p in PREVIOUS['predictions']],0.,{'cached':True,'label':'hard_gate_old3'})
    e.measure('matched_raw_constrained_cached',[p['prediction'] for p in MATCHED['predictions']],0.,{'cached':True,'label':'constrained_beam6'})


def constraint(original,prompt_len):
    from transformers import LogitsProcessor
    class SourceConstraint(LogitsProcessor):
        def __init__(self):
            self.patterns=[]
            for name in e.speakers(original):
                for prefix in ['', ' ', '\n']:
                    seq=e.TOKENIZER.encode(prefix+name+':',add_special_tokens=False)
                    if len(seq)>1:self.patterns.append(seq)
            tokens=e.TOKENIZER.encode(original,add_special_tokens=False)
            self.continuations={}
            for i in range(len(tokens)-11):
                self.continuations.setdefault(tuple(tokens[i:i+11]),set()).add(tokens[i+11])
        def __call__(self,input_ids,scores):
            for row,ids in enumerate(input_ids[:,prompt_len:].tolist()):
                banned=set()
                for seq in self.patterns:
                    if len(ids)>=len(seq)-1 and ids[-(len(seq)-1):]==seq[:-1]:banned.add(seq[-1])
                if len(ids)>=11:banned.update(self.continuations.get(tuple(ids[-11:]),set()))
                if banned:scores[row,list(banned)]=-float('inf')
            return scores
    return SourceConstraint()


def run(label,spec_index=0,result_label=None):
    from transformers import LogitsProcessorList
    spec=e.INPUTS['candidates'][spec_index]
    texts=[];start=time.perf_counter();row_times=[]
    result_label=result_label or label
    for i,d in enumerate(e.DATA):
        t0=time.perf_counter();value=transform(d['dialogue'],label)
        prompt=spec['instruction'].format(dialogue=value)
        ids=e.encode_prompt(prompt,spec['system'])
        processors=LogitsProcessorList([constraint(d['dialogue'],ids.shape[1])])
        result=e.generate(prompt,spec['system'],spec['config'],processors)
        texts.append(result);row_times.append(time.perf_counter()-t0)
        print(result_label,i+1,'/12',flush=True)
        (e.OUT/(result_label+'_progress.json')).write_text(json.dumps(texts,ensure_ascii=False,indent=2))
    elapsed=time.perf_counter()-start
    method=dict(preprocessing=label,original_generator=spec['label'],generation_config=spec['config'],source_constraint='same original-source12token and speaker-colon constraints',row_seconds=row_times)
    record=e.measure(result_label,texts,elapsed,method)
    matched_deltas=[p['rougeL']-m['rougeL'] for p,m in zip(record['predictions'],MATCHED['predictions'])]
    record['delta_vs_matched_generator']=float(e.np.mean(matched_deltas))
    record['quoted_transcript_cases']=sum(bool(re.search(r'\b(?:said|asked),?\s*["“]',t)) for t in texts)
    GENERATED[result_label]=record
    guarded=[t if not e.format_reasons(d['dialogue'],t) else p['prediction'] for d,t,p in zip(e.DATA,texts,PREVIOUS['predictions'])]
    e.measure(result_label+'_guarded',guarded,elapsed,dict(method,gate='original source format check; previous fixed method fallback'))
    e.flush()
    return e.table()


def run_initial():
    for h in CONFIG['hypotheses']:run(h['label'])
    return e.table()


def save():
    import shutil
    e.flush()
    summary=dict(previous_best=PREVIOUS['rougeL'],matched_generator=MATCHED['rougeL'],
                 best=max(({k:v for k,v in r.items() if k not in ['predictions','method']} for r in e.RUNS),key=lambda r:r['rougeL']),
                 generation_methods=list(GENERATED),data_examples=len(e.DATA),warning='Repeated validation only. Source spelling checks do not prove semantic factuality.')
    (e.OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    (e.OUT/'research_config.json').write_text(json.dumps(CONFIG,ensure_ascii=False,indent=2))
    shutil.make_archive(str(ROOT/'colab_results'),'zip',e.OUT)
    return e.table()
