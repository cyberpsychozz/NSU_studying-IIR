"""Adaptive, lossless structural tests and a fixed full-pipeline comparison."""
import json
import time
import hashlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape,quoteattr


def install(p):
    base=p.transform
    def transform(dialogue,label):
        if label=='json_turns':
            return json.dumps([dict(speaker=name,utterance=text) for name,text in p.turns(dialogue)],ensure_ascii=False,indent=2)
        if label=='xml_turns':
            return '<dialogue>\n'+'\n'.join('<turn speaker='+quoteattr(name or '')+'>'+escape(text)+'</turn>' for name,text in p.turns(dialogue))+'\n</dialogue>'
        return base(dialogue,label)
    p.transform=transform
    p.CONFIG.update(json.loads((p.ROOT/'config.json').read_text()))
    records=[]
    for d in p.e.DATA:
        for label in ['json_turns','xml_turns']:
            text=transform(d['dialogue'],label)
            if label=='json_turns':
                recovered=[(r['speaker'],r['utterance']) for r in json.loads(text)]
            else:
                recovered=[(r.attrib['speaker'] or None,r.text or '') for r in ET.fromstring(text)]
            assert recovered==p.turns(d['dialogue'])
            records.append(dict(id=d['id'],label=label,transformed_input=text,
                                exact_utterance_roundtrip=True,source_sha256=hashlib.sha256(d['dialogue'].encode()).hexdigest()))
    (p.e.OUT/'structural_transformations.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))


def rerank(p,label,pool):
    texts=[];log=[];start=time.perf_counter()
    for i,d in enumerate(p.e.DATA):
        candidates=[r['predictions'][i]['prediction'] for r in pool]
        scores=p.e.consensus_and_source(d['dialogue'],candidates)
        idx=p.e.select(d['dialogue'],candidates,scores)
        texts.append(candidates[idx] if idx is not None else p.PREVIOUS['predictions'][i]['prediction'])
        log.append(dict(id=d['id'],selected=pool[idx]['label'] if idx is not None else 'previous_fixed_method',scores=scores))
    p.e.FEATURES.append(dict(method=label,rows=log))
    p.e.measure(label,texts,time.perf_counter()-start,
                dict(pool=[r['label'] for r in pool],policy='unchanged hard gate and source consensus',fallback='previous fixed method',generation_reused=True))


def run(p):
    install(p)
    p.run('json_turns')
    p.run('xml_turns')
    winner=max(p.GENERATED.values(),key=lambda r:r['rougeL'])
    selected_transform=winner['method']['preprocessing']
    selection=dict(selected_transform=selected_transform,selection_score=winner['rougeL'],
                   candidates_considered=list(p.GENERATED),criterion='single global highest standalone validation ROUGE',
                   caveat='Adaptive selection on the reused public validation, not an independent holdout.')
    (p.e.OUT/'adaptive_selection.json').write_text(json.dumps(selection,indent=2))
    p.run(selected_transform,spec_index=1,result_label='selected_transform_news')
    p.run(selected_transform,spec_index=2,result_label='selected_transform_simple')
    transformed=[winner,p.GENERATED['selected_transform_news'],p.GENERATED['selected_transform_simple']]
    original=[dict(label=r['label'],predictions=r['predictions']) for r in p.e.INPUTS['candidates']]
    rerank(p,'selected_transform_consensus3',transformed)
    rerank(p,'original_plus_transform_consensus6',original+transformed)
    for r in p.e.RUNS:
        r['serialization_format_cases']=sum(x['prediction'].lstrip().startswith(('[{','{','<dialogue>')) for x in r['predictions'])
    return p.save()
