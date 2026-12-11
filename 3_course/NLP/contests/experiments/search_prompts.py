# Executed only in the Google Colab runtime, after the unchanged baseline.
import json, hashlib, platform
from pathlib import Path
import transformers, datasets

assert DEVICE == 'cuda', 'Select a Google Colab GPU runtime before the search.'
assert len(validation) == 12
assert MODEL_ID == 'HuggingFaceTB/SmolLM2-360M-Instruct'
ARTIFACTS = Path('/content/nlp_contest_experiments')
ARTIFACTS.mkdir(exist_ok=True)
validation.to_json(ARTIFACTS / 'validation.json', orient='records', indent=2)
ENVIRONMENT = {
    'model_id': MODEL_ID, 'revision': model.config._commit_hash,
    'gpu': torch.cuda.get_device_name(0), 'seed': SEED,
    'torch': torch.__version__, 'transformers': transformers.__version__,
    'datasets': datasets.__version__, 'python': platform.python_version(),
    'validation_ids': validation['id'].astype(str).tolist(),
    'validation_sha256': hashlib.sha256(validation.to_json(orient='records').encode()).hexdigest(),
}
(ARTIFACTS / 'environment.json').write_text(json.dumps(ENVIRONMENT, indent=2))
print(json.dumps(ENVIRONMENT, indent=2), flush=True)

# Hypotheses declared before measurement: shorter output may reduce irrelevant
# details; third-person prose may match SAMSum's style; beam search may improve
# coherence but can introduce generic wording. No examples/references in prompts.
PROMPTS = {
    'base': (BASE_SYSTEM, BASE_INSTRUCTION),
    'short': (BASE_SYSTEM, 'Summarize this conversation in one short sentence. Use the speakers\' names and state the main outcome. Output only the summary.\n\n{dialogue}'),
    'third_person': ('You summarize conversations accurately and concisely.', 'Write a short third-person summary of this dialogue. Use names instead of I, you, or we. State what happened and what was agreed. Output only the summary, without an introduction.\n\nDialogue:\n{dialogue}'),
    'news': ('You write brief, factual conversation summaries.', 'Summarize the following dialogue in 1-2 concise sentences, in the third person. Include the main topic and the final decision or plan. Preserve names and important details. Do not describe the conversation itself.\n\n{dialogue}\n\nSummary:'),
    'simple': ('You are a helpful assistant.', 'Summarize the following conversation.\n\n{dialogue}'),
    'plain': ('You are a helpful assistant.', 'Give a brief summary of the dialogue in plain English.\n\n{dialogue}\n\nSummary:'),
    'facts': (BASE_SYSTEM, 'Write a concise and accurate summary of the following conversation in one or two sentences. Keep commitments, dates and times. Use only facts explicitly stated in the dialogue.\n\nDialogue:\n{dialogue}'),
    'compact': ('You write concise summaries in English.', 'Summarize this dialogue in about 20 words, using names and third-person narration. Include the main event or agreement. Return only the summary.\n\n{dialogue}'),
    'outcome': ('You are an assistant who summarizes English dialogues.', 'Write a short factual summary. Focus on the main information and the final outcome, not the order of the messages. Mention who will do what. Do not add information.\n\nDialogue:\n{dialogue}\n\nSummary:'),
    'direct': ('You are a helpful assistant.', 'What is the summary of the following dialogue? Answer in one or two short sentences.\n\n{dialogue}'),
}
PROMPTS['postfix'] = ('You are a helpful assistant.', '{dialogue}\n\nSummarize the conversation above in one short paragraph. Use third person and include the speakers names. Give only the summary.')
PROMPTS['one_sentence'] = ('You are a helpful assistant.', 'Read the dialogue and summarize it in one sentence.\n\n{dialogue}\n\nWrite the summary in the third person, starting with the name of the main person. Do not write dialogue or an introduction.')
DECODERS = {
    'greedy': dict(max_new_tokens=64, do_sample=False, num_beams=1, repetition_penalty=1.05),
    'beam4': dict(max_new_tokens=64, do_sample=False, num_beams=4, early_stopping=True, length_penalty=0.8, repetition_penalty=1.05),
    'top_p': dict(max_new_tokens=64, do_sample=True, num_beams=1, temperature=0.7, top_p=0.9, top_k=0, repetition_penalty=1.05),
}
RUNS = {}

def run_trial(label, prompt, cfg, frame, seed=SEED, stage='screen'):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    result, score, elapsed = evaluate_config(frame, system=prompt[0], instruction=prompt[1], config=cfg)
    record = dict(label=label, stage=stage, seed=seed, n=len(frame), system=prompt[0], instruction=prompt[1], config=dict(cfg), rougeL=score, seconds=elapsed, predictions=result.to_dict(orient='records'))
    RUNS[f'{stage}/{label}/{seed}'] = record
    (ARTIFACTS / 'runs.json').write_text(json.dumps(list(RUNS.values()), indent=2))
    print(f'{stage:8s} {label:28s} seed={seed} n={len(frame):2d} ROUGE-L={score:.6f} seconds={elapsed:.1f}', flush=True)
    return record

# Preserve the exact supplied baseline, including repetition_penalty=1.05.
RUNS['baseline/base/2026'] = dict(label='baseline', stage='baseline', seed=SEED, n=12, system=BASE_SYSTEM, instruction=BASE_INSTRUCTION, config=dict(BASE_CONFIG), rougeL=baseline_score, seconds=baseline_seconds, predictions=baseline_results.to_dict(orient='records'))
SCREEN = []
for prompt_name, prompt in PROMPTS.items():
    for decoder_name in ['greedy', 'beam4']:
        SCREEN.append(run_trial(prompt_name + '_' + decoder_name, prompt, DECODERS[decoder_name], validation.iloc[:3]))
# A sampling configuration is exploratory only; the final selection is deterministic.
for seed in [SEED, SEED+1, SEED+2]:
    run_trial('base_top_p', PROMPTS['base'], DECODERS['top_p'], validation.iloc[:3], seed=seed)
screen_table = pd.DataFrame([{k:v for k,v in r.items() if k not in ['predictions', 'system', 'instruction', 'config']} for r in SCREEN]).sort_values('rougeL', ascending=False)
display(screen_table)
print('SCREEN_COMPLETE', flush=True)
