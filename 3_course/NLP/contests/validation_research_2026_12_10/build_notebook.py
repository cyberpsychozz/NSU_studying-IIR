"""Build a readable Colab notebook. Data and experiment code live in companion files."""
import json
import zipfile
import ast
from pathlib import Path

ROOT=Path(__file__).parent

def cell(kind,text):
    result=dict(cell_type=kind,metadata={},source=text.splitlines(True))
    if kind=='code':result.update(outputs=[],execution_count=None)
    return result

cells=[
cell('markdown','''# Резюме диалогов: проверка качества и новые способы отбора

**Только 12 открытых validation-примеров.** Модель — SmolLM2-360M-Instruct, прежняя зафиксированная версия. Все вычисления модели — на GPU Google Colab. Веса не обучаются. Скрытого теста и создания submission здесь нет.

Данные находятся в `inputs.json`, параметры — в `config.json`, реализации — в `study.py`, результаты — в папке `results`. В ячейках нет встроенных длинных JSON-строк. Комплект `research_files.zip` содержит всё необходимое для повторного запуска.

Сначала проверяем среду и воспроизводимость. Затем сравниваем: жёсткий отсев реплик, запрет копирования при генерации, вероятностное ранжирование той же моделью и декодирование с усилением влияния исходного диалога. Эталоны используются только при подсчёте ROUGE после выбора ответов.

**Ограничение:** многократная настройка на 12 примерах ведёт к переобучению метода под validation. Нужен также разбор фактических ошибок; ROUGE и вероятности модели их не гарантируют.
'''),
cell('markdown','## 1. Подготовка и загрузка файлов\n\nПри новом запуске загрузите `research_files.zip` из комплекта. В текущей сессии файлы уже размещены рядом с результатами.'),
cell('code','%pip -q install "transformers==4.57.6" "accelerate>=1,<2" "rouge-score==0.1.2" pandas numpy\n'),
cell('code','''from pathlib import Path
import zipfile, sys

ROOT = Path('/content/validation_research_2026_12_10')
if not (ROOT / 'study.py').exists():
    archive = Path('/content/research_files_1210.zip')
    if not archive.exists():
        from google.colab import files
        uploaded = files.upload()
        archive = next(name for name in uploaded if name.endswith('.zip'))
    with zipfile.ZipFile(archive) as z:
        assert all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in z.namelist())
        z.extractall(ROOT)
sys.path.insert(0, str(ROOT))
import study as s
print('Загружено открытых диалогов:', len(s.DATA))
print('Модель:', s.CONFIG['model_id'])
'''),
cell('markdown','## 2. Где старые методы копируют переписку\n\nНиже — ROUGE и число ответов, похожих на реплики участников. Это автоматическая проверка формата, а не проверка достоверности всех фактов.'),
cell('code','display(s.format_diagnostics())\n'),
cell('markdown','## 3. Модель и проверка воспроизводимости\n\nНужна T4. Два старых ответа должны воспроизвестись точно. Если проверка не проходит, эксперимент останавливается.'),
cell('code','s.load_model()\n'),
cell('markdown','## 4. Жёсткие ограничения и фиксированный запасной вариант\n\nПри генерации запрещаем завершать имя участника двоеточием и дословно продолжать 12-токенный фрагмент исходной переписки. Промпт и настройки beam search совпадают с прежним вариантом. Затем проверяем отсев плохих кандидатов из прежнего набора. Если не подходит ни один — используем этот один фиксированный запасной способ.'),
cell('code','s.constrained_generation()\ns.hard_gate_experiments()\ndisplay(s.table())\n'),
cell('markdown','## 5. Вероятности той же модели вместо сходства ответов\n\nСравниваем нормированную вероятность резюме, её разницу с вероятностью без диалога и обратную вероятность диалога по резюме. Никаких дополнительных моделей. Все три способа используют одинаковый набор кандидатов и одинаковый отсев формата. Вероятности не считаем доказательством истинности.'),
cell('code',"s.likelihood_experiments('old3', s.POOL[:3])\ndisplay(s.table())\n"),
cell('markdown','''## 6. Усиление влияния исходного диалога

При каждом выборе слова сравниваем предсказания одной и той же модели с диалогом и без него. Подавляем слова, вероятные главным образом без исходного текста. Для честного сравнения есть вариант с тем же промптом, но без усиления.

Адаптация идеи [Context-aware Decoding](https://aclanthology.org/2024.naacl-short.69/), без обучения и без воспроизведения всех условий статьи. Фиксированы alpha=0.25, порог правдоподобия=0.1, длина=64 токена. Используется стандартный интерфейс [LogitsProcessor](https://huggingface.co/docs/transformers/v4.57.1/en/internal/generation_utils) для ограничений предыдущего раздела.
'''),
cell('code',"s.contrastive_generation(alpha=0.0, label='matched_greedy')\ns.contrastive_generation()\ndisplay(s.table())\n"),
cell('markdown','## 7. Отбор из фиксированного расширенного набора\n\nТе же три вероятностных критерия; новых настроек по оценкам не подбираем.'),
cell('code',"s.likelihood_experiments('expanded6', s.POOL)\ndisplay(s.export_results())\n"),
cell('markdown','## 8. Дополнительные проверки после первых результатов\n\nПосле улучшения формата проверяем ограничения на двух остальных исходных вариантах. Затем сравниваем отбор с удалением одинаковых кандидатов и выбор той же моделью из нескольких ответов. Чтобы уменьшить предпочтение первой позиции, каждый ответ побывает на каждой позиции. Эти проверки добавлены после первых результатов и являются адаптивным продолжением исследования.'),
cell('code',"import followups as f\nf.resume_active_session(s)\ns.constrained_generation(spec_index=1, label='constrained_news')\ns.constrained_generation(spec_index=2, label='constrained_simple')\nf.deduplicated_source_consensus(s)\nf.choice_judge(s)\nf.uncertainty(s)\ndisplay(s.export_results())\n"),
cell('markdown','## 9. Проверка остановки генерации\n\nПроверяем остановку на специальных маркерах конца текста или начала следующей реплики. Тот же алгоритм сохраняет номера сгенерированных токенов для установления причины посторонних продолжений.'),
cell('code',"import importlib\nimportlib.reload(f)\nf.resume_active_session(s)\ns.contrastive_generation(alpha=0.0, label='boundary_stop_greedy', stop_at_chat_boundaries=True)\ns.contrastive_generation(alpha=0.25, label='boundary_stop_context_aware', stop_at_chat_boundaries=True)\nf.uncertainty(s)\ndisplay(s.export_results())\n"),
cell('markdown',json.loads((ROOT/'conclusions.json').read_text())['markdown']),
cell('code',"audit = s.json.loads((s.OUT / 'manual_audit.json').read_text())\ndisplay(s.pd.DataFrame([{k:r[k] for k in ['id', 'rougeL', 'significant_factual_error', 'review']} for r in audit['rows']]))\n"),
]
notebook=dict(nbformat=4,nbformat_minor=5,metadata={'colab':{'gpuType':'T4','machine_shape':'s'},'accelerator':'GPU','kernelspec':{'name':'python3','display_name':'Python 3'},'language_info':{'name':'python'}},cells=cells)
ast.parse((ROOT/'study.py').read_text())
for c in cells:
    if c['cell_type']=='code' and not ''.join(c['source']).startswith('%'):
        ast.parse(''.join(c['source']))
(ROOT/'Cyberpsychoz_validation_improvements_unexecuted.ipynb').write_text(json.dumps(notebook,ensure_ascii=False,indent=1)+'\n')
with zipfile.ZipFile(ROOT/'research_files.zip','w',zipfile.ZIP_DEFLATED) as z:
    for name in ['inputs.json','config.json','prior_research_runs.json','study.py','followups.py','conclusions.json','results/manual_audit.json','results/best_validation_config.json']:
        z.write(ROOT/name,name)
print('Readable notebook:',len(cells),'cells; companion archive ready')
