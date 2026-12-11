"""Stricter output-format checks, not a factuality model."""
import re
import json
import time
from collections import Counter


def reasons(engine,dialogue,text):
    result=engine.format_reasons(dialogue,text)
    value=text.strip()
    if value.startswith(('[{','{','<dialogue>','<turn ')) or re.search(r'"(?:speaker|utterance|message)"\s*:',value):
        result.append('serialized_data')
    if re.fullmatch(r"[A-Z][A-Za-z'.-]*(?:\s+[A-Z][A-Za-z'.-]*)*(?:,\s*[A-Z][A-Za-z'.-]*(?:\s+[A-Z][A-Za-z'.-]*)*)+\.?",value):
        result.append('bare_capitalized_list')
    if re.search(r'\b(?:I|we|you|your|my|our|me|us)\b',value,re.I):
        result.append('first_or_second_person')
    if re.search(r'helpful assistant|summari[sz]es? the dialogue as follows|output only the summary|write a summary',value,re.I):
        result.append('instruction_or_assistant_meta')
    tokens=re.findall(r'\w+',value.lower())
    counts=Counter(tuple(tokens[i:i+6]) for i in range(len(tokens)-5))
    if counts and max(counts.values())>=3:
        result.append('repeated6word_loop')
    if len(re.findall(r'\b(?:said|asked),?\s*["“]',value))>=2:
        result.append('multiple_quoted_turns')
    return list(dict.fromkeys(result))


def run(p):
    p.CONFIG.update(json.loads((p.ROOT/'config.json').read_text()))
    start=time.perf_counter();records=[]
    for label,record in list(p.GENERATED.items()):
        texts=[];rows=[]
        for i,(d,pred) in enumerate(zip(p.e.DATA,record['predictions'])):
            rejected=reasons(p.e,d['dialogue'],pred['prediction'])
            text=pred['prediction'] if not rejected else p.PREVIOUS['predictions'][i]['prediction']
            texts.append(text)
            rows.append(dict(id=d['id'],reasons=rejected,fallback=bool(rejected)))
        p.e.measure(label+'_strict_prose',texts,time.perf_counter()-start,
                    dict(preprocessing=record['method']['preprocessing'],format_gate='prose_checks.reasons',fallback='previous fixed best',generation_reused=True))
        records.append(dict(label=label,rows=rows))
    for record in p.e.RUNS:
        record['strict_format_failures']=sum(bool(reasons(p.e,d['dialogue'],row['prediction'])) for d,row in zip(p.e.DATA,record['predictions']))
    (p.e.OUT/'strict_prose_checks.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
    return p.save()
