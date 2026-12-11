import json
from pathlib import Path
root=Path(__file__).parent
inputs=json.loads((root/'inputs.json').read_text());config=json.loads((root/'config.json').read_text());sources=json.loads((root/'sources.json').read_text())
def cell(kind,text):
 c={'cell_type':kind,'metadata':{},'source':text.splitlines(True)}
 if kind=='code':c.update(outputs=[],execution_count=None)
 return c
intro='''# Validation-only research: dialogue plans and source-aware consensus

Only the original 12 public validation examples are embedded. The completed competition notebook, submission CSV, hidden dialogues and any hidden references are excluded. This notebook creates no submission. All model calls run on a Google Colab GPU.

Three hypotheses are fixed in config.json before measurement:

1. Source-aware consensus: reuse exactly the old three candidates; compare pure consensus, format penalty, and format + source checks. No learned factuality model and no weight grid.
2. Lossless turn annotation and a who → action → outcome plan before summarization. Tagged direct summarization is the ablation. Original utterances are retained exactly.
3. Content diversity from main-event and next-action evidence plans; rerank the old three candidates plus these two with the same fixed policy.

References never enter candidate selection, planning or generation. They are used only by the unchanged ROUGE-L F1 scorer after predictions are fixed. Seed: 2026. Weights: HuggingFaceTB/SmolLM2-360M-Instruct, revision a10cc1512eabd3dde888204e902eca88bddb4951. No training or additional data.

The archived comparison point is 0.27484091685511364. This is repeated validation research, not confirmation of hidden-test generalization.

Sources and adaptation (not reproductions of the papers' model training):
'''
for s in sources:intro+=f"\n- [{s['title']}]({s['url']}) — {s['adaptation']}\n"
payload='import json\nINPUTS=json.loads('+repr(json.dumps(inputs,ensure_ascii=False))+')\nCONFIG=json.loads('+repr(json.dumps(config))+')\nSOURCES=json.loads('+repr(json.dumps(sources,ensure_ascii=False))+')\n'
n={'nbformat':4,'nbformat_minor':5,'metadata':{'colab':{'gpuType':'T4','machine_shape':'s'},'accelerator':'GPU','kernelspec':{'name':'python3','display_name':'Python 3'},'language_info':{'name':'python'}},'cells':[
 cell('markdown',intro),cell('code','%pip -q install "transformers==4.57.6" "accelerate>=1,<2" "rouge-score==0.1.2" pandas numpy\n'),
 cell('code',payload+(root/'cached_reranking.py').read_text()),cell('code',(root/'generation_experiments.py').read_text()),cell('code',(root/'report_results.py').read_text()),cell('code',(root/'repair_evidence_plans.py').read_text()),cell('code',(root/'report_results.py').read_text())]}
(root/'Cyberpsychoz_validation_research_2026_12_09.ipynb').write_text(json.dumps(n,ensure_ascii=False,indent=1)+'\n')
print('Created validation-only notebook with',len(n['cells']),'cells')
