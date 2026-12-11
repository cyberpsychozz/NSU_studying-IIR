import json
from pathlib import Path
root=Path(__file__).parent
runs=json.loads((root/'prior_runs.json').read_text())
cfg=json.loads((root/'prior_final_config.json').read_text())
labels=[x['label'] for x in cfg['config']['members']]
inputs={'validation':json.loads((root/'prior_validation.json').read_text()),'environment':cfg['environment'],'prior_config':cfg,'candidates':[],'prior_result':next(r for r in runs if r['label']==cfg['label'])}
for label in labels:
 matches=[r for r in runs if r['label']==label and r['n']==12]
 assert len(matches)==1,(label,len(matches))
 inputs['candidates'].append(matches[0])
(root/'inputs.json').write_text(json.dumps(inputs,ensure_ascii=False,indent=2))
config={
 'seed':2026,'model_id':cfg['environment']['model_id'],'model_revision':cfg['environment']['revision'],
 'validation_ids':cfg['environment']['validation_ids'],'baseline':cfg['validation_rougeL'],
 'hypotheses':[
  {'id':'H1','name':'source_aware_reranking','pool':'unchanged prior 3 candidates','ablations':['consensus_only','format_only','format_and_source'],'weights':{'dialogue_format':0.25,'long_copy':0.15,'unsupported_number':0.20,'unsupported_capitalized_token':0.10,'unsupported_calendar':0.10,'source_content_precision_reward':0.05}},
  {'id':'H2','name':'lossless_turn_tags_and_who_action_outcome_plan','methods':['tagged_direct','who_action_outcome'],'planner_config':{'max_new_tokens':96,'do_sample':False,'num_beams':1},'summary_config':{'max_new_tokens':64,'do_sample':False,'num_beams':6,'early_stopping':True,'length_penalty':0.8,'repetition_penalty':1.05}},
  {'id':'H3','name':'content_plan_diversity','focus':['main_event','next_action'],'evidence_selection':'same frozen model selects at most 4 source turn IDs','reranker':'same fixed H1 format_and_source policy','pool':'prior 3 plus two content-planned summaries'}
 ],
 'forbidden':['hidden test reads','test generation','training','other models','external data or examples','changing original deliverables']}
(root/'config.json').write_text(json.dumps(config,ensure_ascii=False,indent=2))
sources=[
 {'url':'https://aclanthology.org/2022.inlg-genchal.14/','title':'DialogSum Challenge: Results of the Dialogue Summarization Shared Task','takeaway':'Speaker intents, cross-turn relations and observer perspective require explicit evaluation. ROUGE alone is insufficient.','adaptation':'Keep source turns intact; inspect role attribution, missing outcomes and invented details. No task models or data are imported.'},
 {'url':'https://aclanthology.org/2023.acl-long.151/','title':'Generating EDU Extracts for Plan-Guided Summary Re-Ranking','takeaway':'Diverse content plans can provide more complementary summaries than token-level decoding variation.','adaptation':'Use one frozen SmolLM2 to select source turn IDs for two fixed semantic focuses. This is not a reproduction of their trained EDU planner or BRIO reranker.'},
 {'url':'https://aclanthology.org/2026.findings-acl.2071/','title':'Enhancing Factuality through Consensus and Consistency in Summarization Using Minimum Bayes Risk Decoding','takeaway':'Combine agreement among candidate summaries with consistency to the source.','adaptation':'Retain ROUGE-L consensus, add fixed rule-based source/format features. Do not load FENICE, FIZZ, MENLI or any other learned factuality model.'},
 {'url':'https://aclanthology.org/2022.naacl-main.283/','title':'From spoken dialogue to formal summary: An utterance rewriting for dialogue summarization','takeaway':'Ellipsis and coreference complicate the conversion from speech turns to formal summaries.','adaptation':'Add lossless turn IDs and an actor/action/outcome plan before summarization. Do not replace names or pronouns and do not load a coreference system.'}
]
(root/'sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2))
print('Prepared validation-only inputs and preregistered 3 hypotheses')
