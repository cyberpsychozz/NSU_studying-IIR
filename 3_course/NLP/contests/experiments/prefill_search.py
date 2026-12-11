# Assistant prefix changes only the inference prompt, never model weights.
# Names, when used, are extracted uniformly from the input dialogue.
def generate_prefilled(dialogue, *, system, instruction, generation, prefix_mode):
    messages=[{'role':'system','content':system},{'role':'user','content':instruction.format(dialogue=dialogue)}]
    names=list(dict.fromkeys(re.findall(r'^([^:\n]{1,40}):',dialogue,re.M)))
    if prefix_mode=='label':
        prefix,keep='Summary: ',False
    elif prefix_mode=='name':
        prefix,keep=(names[0]+' ' if names else ''),True
    elif prefix_mode=='names':
        prefix,keep=(' and '.join(names[:2])+' ' if names else ''),True
    elif prefix_mode=='in_summary':
        prefix,keep='In summary, ',False
    else:
        raise ValueError(prefix_mode)
    text=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)+prefix
    encoded=tokenizer(text,return_tensors='pt',add_special_tokens=False).to(DEVICE)
    with torch.inference_mode():
        generated=model.generate(**encoded,pad_token_id=tokenizer.eos_token_id,**generation)
    answer=tokenizer.decode(generated[0,encoded['input_ids'].shape[1]:],skip_special_tokens=True).strip()
    return ((prefix if keep else '')+answer).strip()

PREFILLED=[]
PREFIX_TRIALS=[
    ('one_sentence','label','greedy'),
    ('one_sentence','label','beam4'),
    ('news','label','greedy'),
    ('simple','label','beam4'),
    ('one_sentence','name','greedy'),
    ('one_sentence','names','greedy'),
    ('one_sentence','names','beam4'),
    ('news','in_summary','greedy'),
]
for prompt_name,prefix_mode,decoder_name in PREFIX_TRIALS:
    system,instruction=PROMPTS[prompt_name]
    generation=DECODERS[decoder_name]
    start=time.perf_counter()
    rows=[]
    for _,row in validation.iterrows():
        pred=generate_prefilled(row['dialogue'],system=system,instruction=instruction,generation=generation,prefix_mode=prefix_mode)
        rows.append(dict(id=str(row['id']),prediction=pred,reference=row['summary'],rougeL=rouge_l_f1(pred,row['summary'])))
    cfg={'method':'prefill','system':system,'instruction':instruction,'generation':generation,'prefix_mode':prefix_mode}
    record=dict(label=f'{prompt_name}_prefix_{prefix_mode}_{decoder_name}',stage='prefill',seed=SEED,n=12,system=system,instruction=instruction,config=cfg,rougeL=float(np.mean([r['rougeL'] for r in rows])),seconds=time.perf_counter()-start,predictions=rows)
    PREFILLED.append(record)
    RUNS[f"prefill/{record['label']}/{SEED}"]=record
    print(record['label'],'ROUGE-L',round(record['rougeL'],6),'seconds',round(record['seconds'],1),flush=True)

# Preserve the previously defined single-pass / consensus / revision methods.
if '_generate_previous_methods' not in globals():
    _generate_previous_methods=generate_summary

def generate_summary(dialogue: str, *, system=BASE_SYSTEM, instruction=BASE_INSTRUCTION, config=None) -> str:
    if config is not None and config.get('method')=='prefill':
        return generate_prefilled(dialogue,system=config['system'],instruction=config['instruction'],generation=config['generation'],prefix_mode=config['prefix_mode'])
    return _generate_previous_methods(dialogue,system=system,instruction=instruction,config=config)

ALL_CANDIDATES = CANDIDATES+CONSENSUS+REVISED+PREFILLED
BEST=max(ALL_CANDIDATES,key=lambda r:r['rougeL'])
FINAL_SYSTEM,FINAL_INSTRUCTION,FINAL_CONFIG=BEST['system'],BEST['instruction'],dict(BEST['config'])
MY_INSTRUCTION,MY_CONFIG=FINAL_INSTRUCTION,dict(FINAL_CONFIG)
FROZEN={'label':BEST['label'],'system':FINAL_SYSTEM,'instruction':FINAL_INSTRUCTION,'config':FINAL_CONFIG,'validation_rougeL':BEST['rougeL'],'environment':ENVIRONMENT}
(ARTIFACTS/'final_config.json').write_text(json.dumps(FROZEN,indent=2))
(ARTIFACTS/'runs.json').write_text(json.dumps(list(RUNS.values()),indent=2))
experiments_table=pd.DataFrame([{'experiment':r['label'],'stage':r['stage'],'rougeL':r['rougeL'],'seconds':r['seconds'],'config':json.dumps(r['config'])} for r in ALL_CANDIDATES]).sort_values('rougeL',ascending=False)
experiments_table.to_csv(ARTIFACTS/'experiments.csv',index=False)
display(experiments_table[['experiment','stage','rougeL','seconds']])
print('FINAL_CONFIG',json.dumps(FROZEN,indent=2),flush=True)
print('BEST_VALIDATION_PREDICTIONS',json.dumps(BEST['predictions'],indent=2),flush=True)
ax=experiments_table.sort_values('rougeL').plot.barh(x='experiment',y='rougeL',figsize=(11,15),legend=False,title='Validation ROUGE-L F1 (12 fixed dialogues)')
ax.set_xlabel('ROUGE-L F1')
ax.figure.tight_layout()
ax.figure.savefig(ARTIFACTS/'validation_scores.png',dpi=150)
print('PREFILL_SEARCH_COMPLETE',flush=True)
