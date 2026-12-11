# The final configuration is frozen using validation before this cell runs.
# Idempotent: if a valid submission exists, reuse it without running test again.
STUDENT_ID = 'Cyberpsychoz'
file_name = f'submission_{STUDENT_ID}.csv'
output_path = ARTIFACTS / file_name
EXPECTED_IDS = [f'H{i:03d}' for i in range(1,21)]
assert heldout_df['id'].tolist() == EXPECTED_IDS
assert FROZEN['system'] == FINAL_SYSTEM
assert FROZEN['instruction'] == FINAL_INSTRUCTION
assert FROZEN['config'] == FINAL_CONFIG
assert not FINAL_CONFIG.get('do_sample', False)
if output_path.exists():
    submission = pd.read_csv(output_path)
    print('Reusing the existing final submission; no repeated test generation.')
else:
    # A marker prevents a failed/interrupted run from silently restarting the test.
    marker = ARTIFACTS / 'test_generation_started.json'
    assert not marker.exists(), 'Test generation was already started; inspect saved state.'
    marker.write_text(json.dumps(FROZEN, indent=2))
    torch.manual_seed(SEED)
    outputs = []
    for _, row in heldout_df.iterrows():
        summary = generate_summary(row['dialogue'], system=FINAL_SYSTEM,
                                   instruction=FINAL_INSTRUCTION, config=FINAL_CONFIG)
        outputs.append({'id':row['id'], 'summary':summary})
        (ARTIFACTS/'test_progress.json').write_text(json.dumps(outputs, indent=2))
    submission = pd.DataFrame(outputs)
    submission.to_csv(output_path, index=False, encoding='utf-8')
assert submission.columns.tolist() == ['id','summary']
assert submission['id'].tolist() == EXPECTED_IDS
assert submission['summary'].fillna('').str.strip().ne('').all()
assert len(submission) == 20
print('Saved:', str(output_path), 'Rows:', len(submission))
display(submission)
import shutil
archive = shutil.make_archive('/content/nlp_contest_Cyberpsychoz', 'zip', ARTIFACTS)
from google.colab import files
files.download(archive)
print('FINAL_SUBMISSION_COMPLETE')
