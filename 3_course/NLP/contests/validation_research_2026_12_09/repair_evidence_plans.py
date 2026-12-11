# Repair of H3 only: the free-form planner enumerated/copy-pasted turn IDs.
# Replace that broken selection step with two fixed source-only extractors.
# No new decoder search, no references in selection and no external lexicon/model.
import math
(OUT/'config_initial.json').write_text(json.dumps(CONFIG,indent=2))
REPAIR_CONFIG={'reason':'Free-form planner copied all IDs/turns; truncating parsed IDs always selected the first four turns.',
 'main_event':'source-only TF-IDF salience per turn, divided by sqrt(content length); 4 turns',
 'next_action':'fixed future/agreement/request cues plus slight recency preference; 4 turns',
 'summary_config':SUMMARY_CONFIG,'reranker':'same fixed source/format policy; no weight tuning',
 'extra_stopwords':'hi hey hello thanks thank okay ok bye good fine yes sure well oh really guys love babes right'}
CONFIG['H3_repair']=REPAIR_CONFIG
EXTRA_STOP=set(REPAIR_CONFIG['extra_stopwords'].split())

def rule_evidence(dialogue,focus):
    source,lines=tagged(dialogue)
    texts=[re.sub(r'^[^:\n]{1,40}:\s*','',line) for line in lines]
    words=[[w for w in scorer._tokenizer.tokenize(t) if w not in STOP|EXTRA_STOP] for t in texts]
    df={w:sum(w in ws for ws in words) for w in set(w for ws in words for w in ws)}
    ranked=[]
    for i,(text,ws) in enumerate(zip(texts,words)):
        if focus=='main_event':
            value=sum(math.log((len(lines)+1)/(df[w]+1))+1 for w in set(ws))/math.sqrt(max(1,len(ws)))
        elif focus=='next_action':
            lower=text.lower()
            future=bool(re.search(r"\b(will|shall)\b|\bgoing to\b|\b(?:i|we|you|he|she|they)'ll\b",lower))
            agreement=bool(re.search(r'\b(agree|agreed|confirm|confirmed|promise|promised|booked|reserved|decided)\b',lower))
            request=bool(re.search(r"\b(need|please|must)\b|\bhave to\b|\blet.s\b",lower))
            value=2.0*future+2.0*agreement+float(request)+0.25*i/max(1,len(lines)-1)
        else:raise ValueError(focus)
        ranked.append((float(value),i+1))
    chosen=sorted(j for _,j in sorted(ranked,key=lambda p:(-p[0],p[1]))[:4])
    evidence='\n'.join(f'[T{j:02d}] '+lines[j-1] for j in chosen)
    return source,dict(turn_ids=chosen,evidence=evidence,scores=ranked)

REPAIRED={}
for focus in ['main_event','next_action']:
    label='rule_'+focus
    start=time.perf_counter();preds=[];plans=[]
    random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED);torch.cuda.manual_seed_all(SEED)
    for i,(_,row) in enumerate(validation.iterrows()):
        source,plan=rule_evidence(row['dialogue'],focus)
        focus_text={'main_event':'the main event, its reason and result','next_action':'the final agreement or next action, who is responsible, and any stated time'}[focus]
        # Same summary instruction as the failed generated-evidence planner.
        prompt='Write a concise factual third-person summary in one or two sentences, focusing on '+focus_text+'. The evidence plan highlights unchanged source turns. Use the full dialogue to resolve people and context. Do not invent missing information. Output only the summary.\n\nFull dialogue:\n'+source+'\n\nEvidence plan:\n'+plan['evidence']
        pred=generate(prompt,config=SUMMARY_CONFIG)
        preds.append(pred);plans.append(dict(id=str(row['id']),plan=plan))
        print(label,f'{i+1}/12',flush=True)
    record=measure(label,preds,time.perf_counter()-start,0.0,{'focus':focus,'extractor':REPAIR_CONFIG[focus],'summary_config':SUMMARY_CONFIG},plans)
    REPAIRED[label]=record
    PLANNED[label]=record

repaired_pool=OLD_POOL+[REPAIRED['rule_main_event'],REPAIRED['rule_next_action']]
for policy in ['consensus_only','format_and_source']:
    start=time.perf_counter();preds=[]
    for i,(_,row) in enumerate(validation.iterrows()):
        texts=[r['predictions'][i]['prediction'] for r in repaired_pool]
        idx,features=select_candidate(row['dialogue'],texts,policy)
        preds.append(texts[idx]);FEATURE_LOG.append(dict(method='repaired_pool_'+policy,id=str(row['id']),selected=repaired_pool[idx]['label'],**features))
    measure('repaired_pool_'+policy,preds,old_generation_seconds+sum(r['generation_seconds'] for r in REPAIRED.values()),time.perf_counter()-start,{'policy':policy,'weights':WEIGHTS,'pool':[r['label'] for r in repaired_pool],'generation_reused':True})
(OUT/'repair_diagnostics.json').write_text(json.dumps({label:[{'id':p['id'],'turn_ids':p['plan']['turn_ids']} for p in r['plans']] for label,r in REPAIRED.items()},indent=2))
print('H3_REPAIR_COMPLETE',flush=True)
