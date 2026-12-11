# Local neighbourhood of the two strongest full-validation prompts.
# Limit the search because 12 examples do not give a precise generalization estimate.
# Additional full-validation tests of minimal and model-native instructions.
# Hypothesis: the small model may follow a simple summarization request better
# than a long list of constraints.
EXTRA_PROMPTS = {
    'native': ('You are a helpful AI assistant named SmolLM, trained by Hugging Face', 'Summarize the following conversation.\n\n{dialogue}'),
    'please': ('You are a helpful assistant.', 'Please write a short summary of the conversation below:\n\n{dialogue}'),
    'summarize': ('You are a helpful assistant.', 'Summarize:\n{dialogue}'),
    'tldr': ('You are a helpful assistant.', '{dialogue}\n\nTL;DR: Give a brief summary of the conversation in third person.'),
    'task_system': ('You summarize dialogues. Write a brief factual summary in the third person. Output only the summary.', '{dialogue}'),
    'natural': ('You are a helpful assistant.', 'Read this conversation and tell me briefly what it is about, using the speakers names.\n\n{dialogue}'),
}
for name in ['short', 'compact', 'plain', 'one_sentence', 'postfix']:
    EXTRA_PROMPTS[name] = PROMPTS[name]
for label, prompt in EXTRA_PROMPTS.items():
    if any(r['system']==prompt[0] and r['instruction']==prompt[1] and r['config']==DECODERS['greedy'] for r in FULL):
        continue
    FULL.append(run_trial(label+'_greedy', prompt, DECODERS['greedy'], validation, stage='full_extra'))

leaders = []
for record in sorted(FULL, key=lambda r:r['rougeL'], reverse=True):
    if not any((r['system'],r['instruction'])==(record['system'],record['instruction']) for r in leaders):
        leaders.append(record)
    if len(leaders)==2:
        break
REFINED = []
for r in leaders:
    for suffix, cfg in {
        'beam2_lp08': dict(max_new_tokens=64, do_sample=False, num_beams=2, length_penalty=0.8, early_stopping=True, repetition_penalty=1.05),
        'beam4_lp06': dict(max_new_tokens=64, do_sample=False, num_beams=4, length_penalty=0.6, early_stopping=True, repetition_penalty=1.05),
        'beam4_lp10': dict(max_new_tokens=64, do_sample=False, num_beams=4, length_penalty=1.0, early_stopping=True, repetition_penalty=1.05),
        'beam6_lp08': dict(max_new_tokens=64, do_sample=False, num_beams=6, length_penalty=0.8, early_stopping=True, repetition_penalty=1.05),
        'beam4_no_penalty': dict(max_new_tokens=64, do_sample=False, num_beams=4, length_penalty=0.8, early_stopping=True, repetition_penalty=1.0),
    }.items():
        if any(x['system']==r['system'] and x['instruction']==r['instruction'] and x['config']==cfg for x in FULL):
            continue
        REFINED.append(run_trial(r['label']+'_'+suffix, (r['system'],r['instruction']), cfg, validation, stage='refine'))
CANDIDATES = [RUNS['baseline/base/2026']] + FULL + REFINED
BEST = max(CANDIDATES, key=lambda r:r['rougeL'])
FINAL_SYSTEM, FINAL_INSTRUCTION, FINAL_CONFIG = BEST['system'], BEST['instruction'], dict(BEST['config'])
MY_INSTRUCTION, MY_CONFIG = FINAL_INSTRUCTION, dict(FINAL_CONFIG)
# Freeze the chosen method BEFORE generating any held-out predictions.
FROZEN = {'label':BEST['label'], 'system':FINAL_SYSTEM, 'instruction':FINAL_INSTRUCTION, 'config':FINAL_CONFIG, 'validation_rougeL':BEST['rougeL'], 'environment':ENVIRONMENT}
(ARTIFACTS/'final_config.json').write_text(json.dumps(FROZEN, indent=2))
experiments_table = pd.DataFrame([{'experiment':r['label'], 'stage':r['stage'], 'rougeL':r['rougeL'], 'seconds':r['seconds'], 'config':json.dumps(r['config'])} for r in CANDIDATES]).sort_values('rougeL', ascending=False)
experiments_table.to_csv(ARTIFACTS/'experiments.csv', index=False)
display(experiments_table)
ax = experiments_table.sort_values('rougeL').plot.barh(x='experiment', y='rougeL', figsize=(10,9), legend=False, title='Validation ROUGE-L F1 (12 fixed dialogues)')
ax.set_xlabel('ROUGE-L F1')
ax.figure.tight_layout()
ax.figure.savefig(ARTIFACTS/'validation_scores.png', dpi=150)
print('FROZEN_FINAL_CONFIG', json.dumps(FROZEN, indent=2), flush=True)
print('BASELINE', baseline_score, 'BEST', BEST['rougeL'], 'DELTA', BEST['rougeL']-baseline_score)
# Show the same two weakest final examples together with baseline and source.
for row in sorted(BEST['predictions'], key=lambda x:x['rougeL'])[:2]:
    source=validation[validation['id'].astype(str)==row['id']].iloc[0]
    base=next(x for x in RUNS['baseline/base/2026']['predictions'] if x['id']==row['id'])
    print(json.dumps({'id':row['id'],'dialogue':source['dialogue'],'reference':row['reference'],'baseline':base['prediction'],'prediction':row['prediction'],'rougeL':row['rougeL']}, indent=2))
print('REFINEMENT_COMPLETE', flush=True)
