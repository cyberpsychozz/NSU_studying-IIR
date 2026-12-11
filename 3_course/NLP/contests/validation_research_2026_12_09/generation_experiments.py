import torch, transformers
from transformers import AutoTokenizer,AutoModelForCausalLM
assert torch.cuda.is_available(),'Google Colab GPU is required for model computation'
DEVICE='cuda'
MODEL_ID=CONFIG['model_id'];REVISION=CONFIG['model_revision']
torch.manual_seed(SEED);torch.cuda.manual_seed_all(SEED)
tokenizer=AutoTokenizer.from_pretrained(MODEL_ID,revision=REVISION)
model=AutoModelForCausalLM.from_pretrained(MODEL_ID,revision=REVISION,torch_dtype=torch.float16).to(DEVICE).eval()
if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
assert model.config._commit_hash==REVISION
ENV={'model_id':MODEL_ID,'revision':model.config._commit_hash,'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__,'transformers':transformers.__version__,'python':platform.python_version(),'seed':SEED,'validation_ids':validation['id'].astype(str).tolist()}
(OUT/'environment.json').write_text(json.dumps(ENV,indent=2))
print('ENVIRONMENT',json.dumps(ENV),flush=True)

def generate(user_text,*,system='You are a helpful assistant.',config=None):
    messages=[{'role':'system','content':system},{'role':'user','content':user_text}]
    encoded=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors='pt').to(DEVICE)
    with torch.inference_mode():
        output=model.generate(input_ids=encoded,attention_mask=torch.ones_like(encoded),pad_token_id=tokenizer.eos_token_id,**dict(config))
    return tokenizer.decode(output[0,encoded.shape[1]:],skip_special_tokens=True).strip()

# Small exact-match replay to detect an unexpected implementation/environment drift.
spec=INPUTS['prior_config']['config']['members'][0]
checks=[]
for i in [0,7]:
    pred=generate(spec['instruction'].format(dialogue=validation.iloc[i]['dialogue']),system=spec['system'],config=spec['config'])
    expected=OLD_POOL[0]['predictions'][i]['prediction']
    checks.append(dict(id=str(validation.iloc[i]['id']),exact_match=pred==expected,prediction=pred,prior_prediction=expected))
(OUT/'replay_checks.json').write_text(json.dumps(checks,indent=2))
print('REPLAY_CHECKS',json.dumps(checks),flush=True)
assert all(c['exact_match'] for c in checks),'Environment drift: stop before generating new methods.'

PLAN_CONFIG=CONFIG['hypotheses'][1]['planner_config']
SUMMARY_CONFIG=CONFIG['hypotheses'][1]['summary_config']

def tagged(dialogue):
    lines=dialogue.split('\n')
    annotated=[f'[T{i+1:02d}] '+line for i,line in enumerate(lines)]
    assert '\n'.join(re.sub(r'^\[T\d+\] ','',x) for x in annotated)==dialogue
    return '\n'.join(annotated),lines

PLANNED={}

def run_planned(label,focus=None,who_action=False,direct=False):
    random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED);torch.cuda.manual_seed_all(SEED)
    preds=[];plans=[];start=time.perf_counter()
    for i,(_,row) in enumerate(validation.iterrows()):
        source,lines=tagged(row['dialogue'])
        if direct:
            plan=''
            prompt='Each numbered line below is an unchanged dialogue turn. Write a concise third-person summary in one or two sentences. State the main information and final outcome. Use the original names. Do not output dialogue, turn IDs or an introduction.\n\n'+source
        elif who_action:
            planning_prompt='Read these dialogue turns. Make a short factual content plan with three fields:\nWho: the main people\nAction: what they do or need\nOutcome: the final decision, agreement or result\nUse only explicitly stated facts. Keep the plan brief.\n\n'+source+'\n\nContent plan:'
            plan=generate(planning_prompt,config=PLAN_CONFIG)
            prompt='Write a concise third-person summary of this dialogue in one or two sentences. Preserve the people, actions and final outcome. The content plan is only a fallible aid: use the dialogue to verify every detail. Output only the summary, without turn IDs.\n\nDialogue:\n'+source+'\n\nContent plan:\n'+plan
        else:
            focus_text={'main_event':'the main event, its reason and result','next_action':'the final agreement or next action, who is responsible, and any stated time'}[focus]
            planning_prompt='Select at most four turn IDs that provide evidence for '+focus_text+'. Copy only IDs such as T01, separated by commas. Do not write a summary.\n\n'+source+'\n\nEvidence turn IDs:'
            raw_plan=generate(planning_prompt,config=PLAN_CONFIG)
            valid=list(dict.fromkeys(int(n) for n in re.findall(r'\bT(\d+)\b',raw_plan) if 1<=int(n)<=len(lines)))[:4]
            valid.sort()
            evidence='\n'.join(f'[T{j:02d}] '+lines[j-1] for j in valid)
            plan=dict(raw=raw_plan,turn_ids=valid,evidence=evidence,fallback_no_valid_ids=not bool(valid))
            prompt='Write a concise factual third-person summary in one or two sentences, focusing on '+focus_text+'. The evidence plan highlights unchanged source turns. Use the full dialogue to resolve people and context. Do not invent missing information. Output only the summary.\n\nFull dialogue:\n'+source+'\n\nEvidence plan:\n'+(evidence or '(No valid turn IDs selected; use the full dialogue.)')
        pred=generate(prompt,config=SUMMARY_CONFIG)
        preds.append(pred);plans.append(dict(id=str(row['id']),plan=plan))
        print(label,f'{i+1}/12',flush=True)
        (OUT/(label+'_progress.json')).write_text(json.dumps({'predictions':preds,'plans':plans},ensure_ascii=False,indent=2))
    elapsed=time.perf_counter()-start
    record=measure(label,preds,elapsed,0.0,{'focus':focus,'who_action_outcome':who_action,'tagging':'lossless turn IDs only','planner_config':PLAN_CONFIG,'summary_config':SUMMARY_CONFIG},plans)
    PLANNED[label]=record

run_planned('tagged_direct',direct=True)
run_planned('who_action_outcome',who_action=True)
run_planned('plan_main_event',focus='main_event')
run_planned('plan_next_action',focus='next_action')

# H3: expand the old pool with the two semantically focused plans. No weight search.
expanded=OLD_POOL+[PLANNED['plan_main_event'],PLANNED['plan_next_action']]
for policy in ['consensus_only','format_and_source']:
    start=time.perf_counter();preds=[]
    for i,(_,row) in enumerate(validation.iterrows()):
        texts=[r['predictions'][i]['prediction'] for r in expanded]
        idx,features=select_candidate(row['dialogue'],texts,policy)
        preds.append(texts[idx]);FEATURE_LOG.append(dict(method='expanded_'+policy,id=str(row['id']),selected=expanded[idx]['label'],**features))
    elapsed=time.perf_counter()-start
    measure('expanded_'+policy,preds,old_generation_seconds+sum(PLANNED[k]['generation_seconds'] for k in ['plan_main_event','plan_next_action']),elapsed,{'policy':policy,'weights':WEIGHTS,'pool':[r['label'] for r in expanded],'generation_reused':True})
flush()
print('GENERATION_EXPERIMENTS_COMPLETE',flush=True)
