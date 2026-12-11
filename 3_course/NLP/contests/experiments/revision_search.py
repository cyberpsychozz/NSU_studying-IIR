# Second-pass self-revision by the SAME allowed model, on the same 12 examples.
# No outside summaries or data are added.
REVISION_PROMPTS = {
    'rewrite': ('You are a helpful assistant.', 'Rewrite the following text as a brief third-person summary in one or two sentences. Use names instead of I, you or we. Return only the rewritten summary.\n\n{draft}'),
    'verify': ('You write concise, factual summaries of conversations.', 'Dialogue:\n{dialogue}\n\nDraft summary:\n{draft}\n\nCorrect the draft using only facts in the dialogue. Write a brief third-person summary with the main people and outcome. Return only the final summary.'),
}
REVISION_BASES=[]
for r in sorted(CANDIDATES,key=lambda r:r['rougeL'],reverse=True):
    if not any((x['system'],x['instruction'])==(r['system'],r['instruction']) for x in REVISION_BASES):
        REVISION_BASES.append(r)
    if len(REVISION_BASES)==2:
        break
REVISED=[]
for base in REVISION_BASES:
    for suffix,(revision_system,revision_instruction) in REVISION_PROMPTS.items():
        start=time.perf_counter()
        rows=[]
        for i,(_,example) in enumerate(validation.iterrows()):
            draft=base['predictions'][i]['prediction']
            user_text=revision_instruction.format(dialogue=example['dialogue'],draft=draft)
            pred=_generate_single_summary(user_text,system=revision_system,instruction='{dialogue}',config=DECODERS['greedy'])
            rows.append(dict(id=str(example['id']),prediction=pred,reference=example['summary'],rougeL=rouge_l_f1(pred,example['summary'])))
        cfg={'method':'revise','draft':{'system':base['system'],'instruction':base['instruction'],'config':base['config']},'revision_system':revision_system,'revision_instruction':revision_instruction,'revision_config':DECODERS['greedy']}
        record=dict(label=base['label']+'_'+suffix,stage='revision',seed=SEED,n=12,system='',instruction='{dialogue}',config=cfg,rougeL=float(np.mean([r['rougeL'] for r in rows])),seconds=base['seconds']+time.perf_counter()-start,predictions=rows)
        REVISED.append(record)
        RUNS[f"revision/{record['label']}/{SEED}"]=record
        print(record['label'],'ROUGE-L',round(record['rougeL'],6),flush=True)

# One inference function used for every validation/test row.
def generate_summary(dialogue: str, *, system=BASE_SYSTEM, instruction=BASE_INSTRUCTION, config=None) -> str:
    if config is not None and config.get('method')=='revise':
        spec=config['draft']
        draft=_generate_single_summary(dialogue,system=spec['system'],instruction=spec['instruction'],config=spec['config'])
        user_text=config['revision_instruction'].format(dialogue=dialogue,draft=draft)
        return _generate_single_summary(user_text,system=config['revision_system'],instruction='{dialogue}',config=config['revision_config'])
    if config is not None and config.get('method')=='consensus':
        texts=[_generate_single_summary(dialogue,system=m['system'],instruction=m['instruction'],config=m['config']) for m in config['members']]
        return texts[consensus_index(texts,config['word_penalty'])]
    return _generate_single_summary(dialogue,system=system,instruction=instruction,config=config)

ALL_CANDIDATES = CANDIDATES+CONSENSUS+REVISED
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
print('VALIDATION_DIALOGUES',validation[['id','dialogue','summary']].to_json(orient='records'),flush=True)
ax=experiments_table.sort_values('rougeL').plot.barh(x='experiment',y='rougeL',figsize=(11,13),legend=False,title='Validation ROUGE-L F1 (12 fixed dialogues)')
ax.set_xlabel('ROUGE-L F1')
ax.figure.tight_layout()
ax.figure.savefig(ARTIFACTS/'validation_scores.png',dpi=150)
print('REVISION_SEARCH_COMPLETE',flush=True)
