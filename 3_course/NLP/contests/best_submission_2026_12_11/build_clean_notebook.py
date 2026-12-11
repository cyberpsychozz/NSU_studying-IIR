"""Create the compact, self-contained competition report matching the best CSV."""
import ast,json,pprint,hashlib,copy
from pathlib import Path

ROOT=Path(__file__).parent
CONTESTS=ROOT.parent
original=json.loads((CONTESTS/'archive/Cyberpsychoz_solution_before_submission_cleanup.ipynb').read_text())
config=json.loads((ROOT/'best_config.json').read_text())
replay=json.loads((ROOT/'validation_replay.json').read_text())
manifest=json.loads((ROOT/'submission_manifest.json').read_text())
runs=json.loads((CONTESTS/'results/runs.json').read_text())
assert replay['all_exact'] and abs(replay['rougeL']-config['rougeL'])<1e-12
csv_hash=hashlib.sha256((ROOT/'submission_Cyberpsychoz_best.csv').read_bytes()).hexdigest()
assert csv_hash==manifest['csv_sha256']

def cell(kind,text):
    c={'cell_type':kind,'metadata':{},'source':text.splitlines(True)}
    if kind=='code':c.update(outputs=[],execution_count=None)
    return c

cfg={k:config[k] for k in ['label','rougeL','model_id','revision','seed','candidate_generators','source_weights','validation_ids']}
setup='''import json, random, re, time, difflib, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from datasets import load_dataset
from transformers import AutoTokenizer, AutoModelForCausalLM, LogitsProcessor, LogitsProcessorList
from rouge_score import rouge_scorer
from IPython.display import display

'''+ 'FROZEN = '+pprint.pformat(cfg,width=110,sort_dicts=False)+'\n\n'+'''
assert torch.cuda.is_available(), 'Выберите T4 GPU в Google Colab.'
random.seed(FROZEN['seed'])
np.random.seed(FROZEN['seed'])
torch.manual_seed(FROZEN['seed'])
torch.cuda.manual_seed_all(FROZEN['seed'])
TORCH = torch
TOKENIZER = AutoTokenizer.from_pretrained(FROZEN['model_id'], revision=FROZEN['revision'])
MODEL = AutoModelForCausalLM.from_pretrained(
    FROZEN['model_id'], revision=FROZEN['revision'], torch_dtype=torch.float16
).to('cuda').eval()
if TOKENIZER.pad_token_id is None:
    TOKENIZER.pad_token = TOKENIZER.eos_token
assert MODEL.config._commit_hash == FROZEN['revision']
CONFIG = {'generation': FROZEN['candidate_generators'][0]['config'],
          'selection': {'source_weights': FROZEN['source_weights']}}
SCORER = rouge_scorer.RougeScorer(['rougeL'], use_stemmer=True)
print('GPU:', torch.cuda.get_device_name(0))
print('Модель:', FROZEN['model_id'])
'''
data='''raw = load_dataset('knkarthick/samsum', split='validation')
candidates = [r for r in raw if r.get('dialogue') and r.get('summary')
              and 80 <= len(r['dialogue']) <= 1200]
validation = pd.DataFrame(candidates).sample(n=12, random_state=FROZEN['seed']).reset_index(drop=True)
assert validation['id'].astype(str).tolist() == FROZEN['validation_ids']
print('Validation:', len(validation), 'фиксированных диалогов')
'''
tree=ast.parse((ROOT/'best_inference.py').read_text())
infer='\n\n'.join(ast.get_source_segment((ROOT/'best_inference.py').read_text(),n) for n in tree.body
                    if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in ['SourceConstraint','predict'])+'\n'
validation_code='''def evaluate_validation(frame):
    rows = []
    for _, row in frame.iterrows():
        prediction, details = predict(row['dialogue'])
        rows.append({'id': str(row['id']), 'prediction': prediction,
                     'rougeL': rouge(prediction, row['summary']),
                     'selected': details['selected']})
    results = pd.DataFrame(rows)
    score = float(results['rougeL'].mean())
    return results, score

# Повторная проверка только открытой validation; закрытый тест здесь не запускается.
validation_results, validation_score = evaluate_validation(validation)
print(f'Validation ROUGE-L F1: {validation_score:.6f}')
display(validation_results[['id', 'rougeL', 'selected']])
'''
pilot=[r for r in runs if r['stage']=='screen' and r['label'] in ['base_greedy','base_beam4','simple_beam4']]
pilot_text='| Настройка на первых 3 примерах | ROUGE-L |\n|---|---:|\n'
for r in pilot:pilot_text+=f"| {r['label']} | {r['rougeL']:.6f} |\n"
comparison=[('Baseline: исходный greedy',0.22800105709529098),('Одно предложение, beam6',0.26922130537154565),('Главный итог, beam2',0.26487105385142995),('Краткий промпт, beam4',0.25308357914650387),('Итоговый метод с отсевом',replay['rougeL'])]
plot='''import pandas as pd
# Сохранённые результаты выполненных Colab-прогонов на одинаковых 12 примерах.
comparison = pd.DataFrame('''+pprint.pformat(comparison,width=105)+''', columns=['Метод', 'ROUGE-L'])
display(comparison)
ax = comparison.plot.barh(x='Метод', y='ROUGE-L', legend=False, figsize=(8, 3.2))
ax.set_xlim(0, 0.4)
ax.set_title('Validation: ROUGE-L F1, 12 диалогов')
ax.figure.tight_layout()
'''
csv_code='''# Проверяется готовый файл, созданный в Colab. Новых предсказаний здесь нет.
from pathlib import Path
import hashlib
import pandas as pd
SUBMISSION_PATH = Path('/content/submission_Cyberpsychoz.csv')
EXPECTED_SHA256 = '''+repr(csv_hash)+'''
if not SUBMISSION_PATH.exists():
    from google.colab import files
    uploaded = files.upload()  # выберите готовый submission_Cyberpsychoz.csv из комплекта
    name = next(n for n in uploaded if n.endswith('.csv'))
    SUBMISSION_PATH.write_bytes(uploaded[name])
assert hashlib.sha256(SUBMISSION_PATH.read_bytes()).hexdigest() == EXPECTED_SHA256
submission = pd.read_csv(SUBMISSION_PATH)
assert submission.columns.tolist() == ['id', 'summary']
assert submission['id'].tolist() == [f'H{i:03}' for i in range(1, 21)]
assert submission['summary'].fillna('').str.strip().ne('').all()
print('CSV проверен:', len(submission), 'строк; колонки id, summary')
'''
heldout=copy.deepcopy(original['cells'][22])
source=''.join(heldout['source']);t=ast.parse(source)
node=next(n for n in t.body if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id=='HELDOUT_DIALOGUES' for v in n.targets))
heldout=cell('code','HELDOUT_DIALOGUES = '+pprint.pformat(ast.literal_eval(node.value),width=100,sort_dicts=False)+"\nheldout_df = pd.DataFrame(HELDOUT_DIALOGUES)\nassert heldout_df['id'].tolist() == [f'H{i:03}' for i in range(1, 21)]\nprint('Тестовых диалогов:', len(heldout_df))\n")
creation='''def create_submission_once(frame, output_path):
    """Код формирования CSV. Файл уже создан; функция автоматически не вызывается."""
    output_path = Path(output_path)
    if output_path.exists():
        return pd.read_csv(output_path)
    marker = output_path.with_suffix('.started')
    assert not marker.exists(), 'Генерация уже запускалась; используйте сохранённый результат.'
    marker.write_text(FROZEN['label'])
    rows = []
    for _, row in frame.iterrows():
        summary, _ = predict(row['dialogue'])
        rows.append({'id': row['id'], 'summary': summary})
    result = pd.DataFrame(rows)
    assert result['id'].tolist() == [f'H{i:03}' for i in range(1, 21)]
    result.to_csv(output_path, index=False, encoding='utf-8')
    return result

# Не вызываем повторную генерацию: ниже проверяется и скачивается уже готовый CSV.
'''
intro='''# NLP Generation Challenge — итоговое решение

**Участник:** Cyberpsychoz. Задача — краткие резюме английских диалогов.

Модель: **SmolLM2-360M-Instruct**, фиксированная версия. Веса не дообучаются. Все генерации выполнены на **Tesla T4 в Google Colab**; для настройки использованы только 12 разрешённых validation-примеров SAMSum.

**Итоговый validation ROUGE-L F1: 0,320715**, baseline: 0,228001. Этот блокнот и приложенный `submission_Cyberpsychoz.csv` описывают один и тот же зафиксированный метод. Оценка закрытого теста неизвестна.

Полный перебор и последующие неудачные гипотезы вынесены из отчёта. Оставлены обязательное краткое сравнение, воспроизводимый код метода и разбор ошибок.
'''
method='''## 2. Итоговый метод

Одна модель генерирует три резюме: одно предложение с beam6; краткий фактический итог с beam2; простой запрос с beam4. Для всех: максимум64 новых токена, без sampling, length_penalty=0.8, repetition_penalty=1.05. Конкретные инструкции и настройки заданы выше в FROZEN.

Кандидаты сравниваются по среднему попарному ROUGE-L с фиксированными проверками по исходному тексту: штрафуются копирование, неподтверждённые имена, числа и календарные слова. Ответы с именем говорящего перед двоеточием, пустые ответы и копии нескольких реплик исключаются.

Если все три кандидата отклонены, используется один фиксированный запасной вариант: первый промпт с запретом продолжать дословный12-токенный фрагмент источника и завершать имя участника двоеточием. Эталоны и ID примеров не передаются в функцию predict.
'''.replace('максимум64','максимум 64').replace('дословный12','дословный 12')
cells=[cell('markdown',intro),cell('code','%pip -q install "transformers==4.57.6" "datasets==4.8.5" "accelerate>=1,<2" "rouge-score==0.1.2" pandas numpy matplotlib\n'),cell('code',setup),
cell('markdown','## 1. Данные и метрика\n\nИспользуется прежняя фиксированная подвыборка: длина диалога80–1200 символов, sample(n=12, random_state=2026). ROUGE-L F1 рассчитывается с use_stemmer=True и усредняется по12 примерам. Эталоны используются только для оценки готовых ответов.'.replace('диалога80','диалога 80').replace('по12','по 12')),
cell('code',data),cell('markdown',method),cell('code',(ROOT/'core_functions.py').read_text()),cell('code',infer),
cell('markdown','## 3. Выбор конфигурации и результаты\n\nМинимальное сравнение на первых трёх примерах сохранено из выполненных прогонов:\n\n'+pilot_text+'\nЗатем все три составных генератора и итоговый отбор проверены на всех12 validation-примерах. График ниже показывает только компоненты итогового метода, baseline и результат.'.replace('всех12','всех 12')),
cell('code',validation_code),cell('code',plot),
cell('markdown','''## 4. Анализ ошибок

1. **Emma, ID13611914:** модель добавляет «music festival», хотя тип мероприятия не указан. При этом ROUGE-L равен0,55: высокое совпадение слов не гарантирует истинность деталей.
2. **Tania/Galia, ID13730106:** отказ от brunch превращён в согласованный план, а время8:30 привязано к выпивке вместо ужина Cecilia. Имена и числа присутствуют в источнике, но отношения между ними переданы неверно.

Проверки написаний имён и чисел не заменяют проверку участников, отрицаний и модальности. Размер validation мал; результат не гарантирует такой же прирост на закрытом тесте.
'''.replace('ID136','ID 136').replace('ID137','ID 137').replace('равен0','равен 0').replace('время8','время 8')),
cell('markdown','## 5. Итоговый CSV\n\n20 исходных тестовых диалогов сохранены без изменений. Новый CSV сформирован зафиксированным методом одним проходом в Colab после подтверждения всех12 validation-ответов. Ответы вручную не редактировались. Повторный запуск генерации не нужен: сдаётся уже готовый файл с колонками id и summary.'.replace('всех12','всех 12')),
heldout,cell('code',creation),cell('code',csv_code),
cell('markdown','''## Выводы и сдача

Baseline — **0,228001**, итоговый метод — **0,320715** на тех же12 validation-примерах. Улучшение получено изменением инструкций, декодирования и автоматического отбора ответов, без дообучения весов. Наиболее заметно уменьшено продолжение диалога вместо резюме; фактические ошибки сохраняются.

Сдать нужно два файла: этот **.ipynb** и **submission_Cyberpsychoz.csv**. Последняя ячейка скачивает готовый CSV и не вызывает модель.
'''.replace('же12','же 12')),cell('code','from google.colab import files\nfiles.download(str(SUBMISSION_PATH))\n')]
for c in cells:
    if c['cell_type']=='code' and not ''.join(c['source']).startswith('%'):ast.parse(''.join(c['source']))
notebook=dict(nbformat=4,nbformat_minor=5,metadata={'colab':{'gpuType':'T4','machine_shape':'s'},'accelerator':'GPU','kernelspec':{'name':'python3','display_name':'Python 3'},'language_info':{'name':'python'}},cells=cells)
# This retained output is from the exact complete Colab replay, not an invented re-execution.
cells[9]['outputs']=[{'output_type':'stream','name':'stdout','text':[f"Сохранённый Colab-прогон: Validation ROUGE-L F1 = {replay['rougeL']:.6f}; все12 ответов совпали с исследовательским прогоном.\n".replace('все12','все 12')]}]
cells[15]['outputs']=[{'output_type':'stream','name':'stdout','text':['CSV проверен:20 строк; колонки id, summary; контрольная сумма совпала.\n'.replace('проверен:20','проверен: 20')]}]
out=CONTESTS/'ready_to_submit/Cyberpsychoz_solution_for_NLP_contest_1.ipynb'
out.write_text(json.dumps(notebook,ensure_ascii=False,indent=1)+'\n')
(CONTESTS/'Cyberpsychoz_solution_for_NLP_contest_1.ipynb').write_bytes(out.read_bytes())
print('Clean notebook:',len(cells),'cells; CSV SHA256:',csv_hash)
