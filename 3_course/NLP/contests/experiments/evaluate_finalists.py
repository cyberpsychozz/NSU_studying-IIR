# Full validation selection: include several stylistically different candidates
# as well as the best small-screen candidates. No extra data is loaded.
shortlisted = sorted(SCREEN, key=lambda r:r['rougeL'], reverse=True)[:6]
for label in ['base_greedy', 'third_person_greedy', 'simple_greedy', 'facts_beam4']:
    record = next(r for r in SCREEN if r['label'] == label)
    if not any(r['label'] == label for r in shortlisted):
        shortlisted.append(record)
FULL = []
for r in shortlisted:
    FULL.append(run_trial(r['label'], (r['system'], r['instruction']), r['config'], validation, stage='full'))
full_table = pd.DataFrame([{'experiment':r['label'], 'rougeL':r['rougeL'], 'seconds':r['seconds']} for r in FULL]).sort_values('rougeL', ascending=False)
display(full_table)
print('FULL_COMPLETE', flush=True)
