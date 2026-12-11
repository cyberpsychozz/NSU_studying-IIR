"""Build a standalone executed notebook and a reproducible Colab companion package."""
import ast
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT=Path(__file__).parent
source=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'colab_full_executed.ipynb'
notebook=json.loads(source.read_text())
header=dict(cell_type='markdown',metadata={},source=['# Предобработка диалогов: проверенные гипотезы и результаты\n','\n','Исследование использует только12 открытых validation-примеров, фиксированную SmolLM2-360M-Instruct и GPU Google Colab. Веса не дообучаются. Скрытого теста и создания submission нет.\n','\n','Данные, настройки и код находятся в комплекте `preprocessing_files.zip`. При новом запуске загрузите его в ячейке подготовки. Все преобразования и результаты сохраняются в отдельные файлы; эталоны используются только при оценке уже выбранных ответов.\n'])
header['source']=[s.replace('только12','только 12') for s in header['source']]
subset=json.loads(json.dumps([header,notebook['cells'][2]]+notebook['cells'][22:]))
for c in subset:
    if c['cell_type']=='markdown':
        text=''.join(c['source'])
        text=re.sub(r'^## (1[1-6])\.',lambda m:'## '+str(int(m.group(1))-10)+'.',text,flags=re.M)
        c['source']=text.splitlines(True)
notebook['cells']=subset
notebook.get('metadata',{}).get('colab',{}).pop('name',None)
path=ROOT/'Cyberpsychoz_preprocessing_research.ipynb'
path.write_text(json.dumps(notebook,ensure_ascii=False,indent=1)+'\n')
unexecuted=json.loads(json.dumps(notebook))
for c in unexecuted['cells']:
    if c['cell_type']=='code':c.update(outputs=[],execution_count=None)
(ROOT/'Cyberpsychoz_preprocessing_research_unexecuted.ipynb').write_text(json.dumps(unexecuted,ensure_ascii=False,indent=1)+'\n')
files=['inputs.json','prior_runs.json','engine.py','engine_config.json','prior_research_runs.json','config.json','config_initial.json','sources.json','literature_review.json','preprocess.py','structural_followups.py','prose_checks.py','source_coverage.py','conclusions.json','results/manual_comparison.json','results/decision.json']
with zipfile.ZipFile(ROOT/'preprocessing_files.zip','w',zipfile.ZIP_DEFLATED) as z:
    for name in files:z.write(ROOT/name,name)
for p in ROOT.glob('*.py'):ast.parse(p.read_text())
errors=[(i,o.get('ename'),o.get('evalue')) for i,c in enumerate(notebook['cells']) for o in c.get('outputs',[]) if o.get('output_type')=='error']
assert not errors,errors
assert max(len(line) for c in notebook['cells'] for line in c['source'])<1000
protected=json.loads((ROOT/'protected_hashes.json').read_text())
assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==v for p,v in protected.items())
inputs=json.loads((ROOT/'inputs.json').read_text())
assert len(inputs['validation'])==12
hashes={str(row['id']):hashlib.sha256(row['dialogue'].encode()).hexdigest() for row in inputs['validation']}
transforms=json.loads((ROOT/'results/transformations.json').read_text())
assert len(transforms)==84
assert all(t['source_sha256']==hashes[str(t['id'])] for t in transforms)
structural=json.loads((ROOT/'results/structural_transformations.json').read_text())
assert len(structural)==24 and all(t['exact_utterance_roundtrip'] and t['source_sha256']==hashes[str(t['id'])] for t in structural)
assert all(r['exact_match'] for r in json.loads((ROOT/'results/replay_checks.json').read_text()))
summary=json.loads((ROOT/'results/summary.json').read_text())
verification=dict(data_examples=12,preprocessing_types=9,generation_configurations=len(summary['generation_methods']),
                  comparisons=len(json.loads((ROOT/'results/runs.json').read_text())),original_dialogue_hashes_match=True,
                  structural_roundtrip_examples=24,notebook_cells=len(subset),notebook_errors=errors,
                  protected_files_unchanged=True,model_compute='Google Colab T4 only',test_generation=False,submission_changed=False)
(ROOT/'verification.json').write_text(json.dumps(verification,indent=2)+'\n')
bundle_files=[ROOT/name for name in files]+[ROOT/name for name in ['Cyberpsychoz_preprocessing_research.ipynb','Cyberpsychoz_preprocessing_research_unexecuted.ipynb','preprocessing_files.zip','colab_results.zip','write_report.py','build_artifacts.py','protected_hashes.json','verification.json']]+sorted((ROOT/'results').glob('*'))
bundle_files=sorted(set(p for p in bundle_files if p.is_file()))
(ROOT/'artifact_hashes.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in bundle_files},indent=2)+'\n')
bundle=ROOT.parent/'preprocessing_research_2026_12_10_bundle.zip'
with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
    for p in bundle_files+[ROOT/'artifact_hashes.json']:z.write(p,Path('preprocessing_research')/p.relative_to(ROOT))
with zipfile.ZipFile(bundle) as z:assert z.testzip() is None
print(json.dumps(verification,indent=2))
print('Bundle:',bundle.resolve(),'bytes:',bundle.stat().st_size)
