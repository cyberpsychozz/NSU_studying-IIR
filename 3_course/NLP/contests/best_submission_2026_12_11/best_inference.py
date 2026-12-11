"""Frozen best method. Inference and validation execute only in Google Colab."""
import json,re,time,random,platform,hashlib,difflib
from pathlib import Path
import numpy as np
import pandas as pd
import torch
import transformers
from transformers import AutoTokenizer,AutoModelForCausalLM,LogitsProcessor,LogitsProcessorList
from rouge_score import rouge_scorer

ROOT=Path('/content/best_submission_2026_12_11')
FROZEN=json.loads((ROOT/'best_config.json').read_text())
CONFIG={'generation':FROZEN['candidate_generators'][0]['config'],
        'selection':{'source_weights':FROZEN['source_weights']}}
SCORER=rouge_scorer.RougeScorer(['rougeL'],use_stemmer=True)
MODEL=TOKENIZER=None
TORCH=torch
exec(compile((ROOT/'core_functions.py').read_text(),str(ROOT/'core_functions.py'),'exec'),globals())


def load_model():
    global MODEL,TOKENIZER
    assert torch.cuda.is_available(),'Google Colab GPU is required'
    assert Path('/content').is_dir(),'Run in Google Colab'
    random.seed(FROZEN['seed']);np.random.seed(FROZEN['seed'])
    torch.manual_seed(FROZEN['seed']);torch.cuda.manual_seed_all(FROZEN['seed'])
    TOKENIZER=AutoTokenizer.from_pretrained(FROZEN['model_id'],revision=FROZEN['revision'])
    MODEL=AutoModelForCausalLM.from_pretrained(FROZEN['model_id'],revision=FROZEN['revision'],torch_dtype=torch.float16).to('cuda').eval()
    if TOKENIZER.pad_token_id is None:TOKENIZER.pad_token=TOKENIZER.eos_token
    assert MODEL.config._commit_hash==FROZEN['revision']
    env=dict(model=FROZEN['model_id'],revision=MODEL.config._commit_hash,gpu=torch.cuda.get_device_name(0),
             torch=torch.__version__,transformers=transformers.__version__,python=platform.python_version(),seed=FROZEN['seed'])
    (ROOT/'environment.json').write_text(json.dumps(env,indent=2));print(env,flush=True)


class SourceConstraint(LogitsProcessor):
    def __init__(self,dialogue,prompt_len):
        self.prompt_len=prompt_len;self.patterns=[]
        for name in speakers(dialogue):
            for prefix in ['', ' ', '\n']:
                seq=TOKENIZER.encode(prefix+name+':',add_special_tokens=False)
                if len(seq)>1:self.patterns.append(seq)
        tokens=TOKENIZER.encode(dialogue,add_special_tokens=False)
        self.continuations={}
        for i in range(len(tokens)-11):
            self.continuations.setdefault(tuple(tokens[i:i+11]),set()).add(tokens[i+11])
    def __call__(self,input_ids,scores):
        for row,ids in enumerate(input_ids[:,self.prompt_len:].tolist()):
            banned=set()
            for seq in self.patterns:
                if len(ids)>=len(seq)-1 and ids[-(len(seq)-1):]==seq[:-1]:banned.add(seq[-1])
            if len(ids)>=11:banned.update(self.continuations.get(tuple(ids[-11:]),set()))
            if banned:scores[row,list(banned)]=-float('inf')
        return scores


def predict(dialogue):
    """No reference summary or example ID is accepted here."""
    members=FROZEN['candidate_generators']
    texts=[generate(m['instruction'].format(dialogue=dialogue),m['system'],m['config']) for m in members]
    scores=consensus_and_source(dialogue,texts)
    index=select(dialogue,texts,scores)
    if index is None:
        m=members[0];prompt=m['instruction'].format(dialogue=dialogue)
        n=encode_prompt(prompt,m['system']).shape[1]
        prediction=generate(prompt,m['system'],m['config'],LogitsProcessorList([SourceConstraint(dialogue,n)]))
        selected='constrained_beam6'
    else:
        prediction=texts[index];selected=members[index]['label']
    return prediction,dict(candidates=texts,scores=scores,selected=selected,
                           rejected=[format_reasons(dialogue,t) for t in texts])


def check_validation():
    check=json.loads((ROOT/'validation_check.json').read_text());rows=[];start=time.perf_counter()
    for i,(d,expected) in enumerate(zip(check['validation'],check['expected'])):
        prediction,details=predict(d['dialogue'])
        rows.append(dict(id=d['id'],prediction=prediction,reference=d['summary'],rougeL=rouge(prediction,d['summary']),
                         exact_match=prediction==expected['prediction'],**details))
        print('Validation',i+1,'/12',flush=True)
    result=dict(rougeL=float(np.mean([r['rougeL'] for r in rows])),all_exact=all(r['exact_match'] for r in rows),
                seconds=time.perf_counter()-start,rows=rows)
    (ROOT/'validation_replay.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    assert result['all_exact'],'Stop: the frozen method did not reproduce its validation predictions'
    assert abs(result['rougeL']-0.3207152554959685)<1e-12
    print('VALIDATION_CONFIRMED',result['rougeL'],'all12 predictions match',flush=True)
    return result


def create_submission():
    validation=json.loads((ROOT/'validation_replay.json').read_text())
    assert validation['all_exact'] and abs(validation['rougeL']-FROZEN['rougeL'])<1e-12
    rows=json.loads((ROOT/'heldout_dialogues.json').read_text())
    expected=[f'H{i:03}' for i in range(1,21)]
    assert [r['id'] for r in rows]==expected
    output=ROOT/'submission_Cyberpsychoz_best.csv'
    config_hash=hashlib.sha256((ROOT/'best_config.json').read_bytes()).hexdigest()
    source_hash=hashlib.sha256((ROOT/'heldout_dialogues.json').read_bytes()).hexdigest()
    marker=ROOT/'generation_started.json';progress=ROOT/'progress.json'
    if output.exists():
        frame=pd.read_csv(output);assert frame['id'].tolist()==expected
        return output
    if marker.exists():
        state=json.loads(marker.read_text());assert state['config_hash']==config_hash and state['source_hash']==source_hash
    else:
        marker.write_text(json.dumps(dict(config_hash=config_hash,source_hash=source_hash,authorized_replacement=True),indent=2))
    done=json.loads(progress.read_text()) if progress.exists() else []
    assert [r['id'] for r in done]==expected[:len(done)]
    start=time.perf_counter()
    for i in range(len(done),len(rows)):
        prediction,details=predict(rows[i]['dialogue'])
        done.append(dict(id=rows[i]['id'],summary=prediction,**details))
        progress.write_text(json.dumps(done,ensure_ascii=False,indent=2))
        print('Submission',i+1,'/20',flush=True)
    frame=pd.DataFrame([{'id':r['id'],'summary':r['summary']} for r in done])
    assert frame.columns.tolist()==['id','summary'] and frame['id'].tolist()==expected
    assert frame['summary'].fillna('').str.strip().ne('').all()
    frame.to_csv(output,index=False,encoding='utf-8')
    manifest=dict(method=FROZEN['label'],validation_rougeL=validation['rougeL'],rows=len(frame),
                  config_sha256=config_hash,input_sha256=source_hash,csv_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                  generation_seconds=time.perf_counter()-start,authorized_replacement=True,manual_test_edits=False)
    (ROOT/'submission_manifest.json').write_text(json.dumps(manifest,indent=2));print('SUBMISSION_COMPLETE',manifest,flush=True)
    return output
