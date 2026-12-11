import shutil
for r in RESULTS:
    fs=[source_features(validation.iloc[i]['dialogue'],p['prediction']) for i,p in enumerate(r['predictions'])]
    r['format_failure_rate']=float(np.mean([f['dialogue_format'] for f in fs]))
    r['unsupported_number_rate']=float(np.mean([f['unsupported_number'] for f in fs]))
    r['unsupported_calendar_rate']=float(np.mean([f['unsupported_calendar'] for f in fs]))
flush()
comparison=pd.DataFrame([{k:v for k,v in r.items() if k not in ['predictions','method_config','plans']} for r in RESULTS])
display(comparison[['label','rougeL','delta','wins','ties','losses','generation_seconds','selection_seconds']])
BEST_RESEARCH=max(RESULTS,key=lambda r:r['rougeL'])
(OUT/'best_validation_config.json').write_text(json.dumps({'label':BEST_RESEARCH['label'],'config':BEST_RESEARCH['method_config'],'metric':BEST_RESEARCH['rougeL'],'delta_to_archived_best':BEST_RESEARCH['rougeL']-BASE,'scope':'research on the same 12 validation examples only; not a new submission','model_id':CONFIG['model_id'],'revision':CONFIG['model_revision']},indent=2))
errors=[]
for record in RESULTS:
    worst=sorted(record['predictions'],key=lambda x:x['rougeL'])[:2]
    regressions=sorted(record['predictions'],key=lambda x:x['delta_vs_prior'])[:2]
    for kind,rows in [('lowest_rouge',worst),('largest_regression',regressions)]:
        for p in rows:
            source=validation[validation['id'].astype(str)==p['id']].iloc[0]['dialogue']
            errors.append(dict(method=record['label'],kind=kind,dialogue=source,**p))
(OUT/'errors.json').write_text(json.dumps(errors,ensure_ascii=False,indent=2))
plan_diagnostics={}
for label,record in PLANNED.items():
    if label.startswith('plan_'):
        plan_diagnostics[label]={'invalid_plan_count':sum(p['plan']['fallback_no_valid_ids'] for p in record['plans']),'selected_ids':[p['plan']['turn_ids'] for p in record['plans']]}
    elif label=='who_action_outcome':
        plan_diagnostics[label]={'all_three_field_labels_count':sum(all(name in p['plan'].lower() for name in ['who:', 'action:', 'outcome:']) for p in record['plans'])}
(OUT/'plan_diagnostics.json').write_text(json.dumps(plan_diagnostics,indent=2))
print('PLAN_DIAGNOSTICS',json.dumps(plan_diagnostics),flush=True)
summary={'archived_baseline':BASE,'comparison':comparison.to_dict(orient='records'),'best_research':{'label':BEST_RESEARCH['label'],'rougeL':BEST_RESEARCH['rougeL'],'delta':BEST_RESEARCH['rougeL']-BASE},'caveat':'Repeated selection on the same 12 validation dialogues does not demonstrate improvement on a hidden test. No hidden-test inputs were loaded and no test generation was performed.'}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False))
print('COMPARISON_JSON',json.dumps(summary,allow_nan=False),flush=True)
print('BEST_RESEARCH_PREDICTIONS',json.dumps(BEST_RESEARCH['predictions'],ensure_ascii=False),flush=True)
print('BEST_RESEARCH_PLANS',json.dumps(BEST_RESEARCH.get('plans',[]),ensure_ascii=False),flush=True)
archive=shutil.make_archive('/content/validation_research_2026_12_09','zip',OUT)
print('RESEARCH_ARCHIVE',archive,flush=True)
print('VALIDATION_RESEARCH_COMPLETE',flush=True)
