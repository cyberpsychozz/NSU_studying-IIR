"""Save a source-based manual audit and notebook conclusions; no model computation."""
import json
from pathlib import Path

ROOT=Path(__file__).parent
RUNS=json.loads((ROOT/'results/runs.json').read_text())
BEST=next(r for r in RUNS if r['label']=='hard_gate_old3')
UNC=next(r for r in json.loads((ROOT/'results/uncertainty.json').read_text()) if r['label']=='hard_gate_old3')
INPUTS=json.loads((ROOT/'inputs.json').read_text())

# These annotations are made by reading source dialogues, never fed to the model.
notes=[
 (False,'Сохранены вечеринка-сюрприз и помощь Sharan. Пропущены отправка карточки и подтверждение числа гостей.'),
 (False,'Не передана угроза Stacy оставить George без мороженого; акцент только на обсуждении вкусов.'),
 (True,'Выдуман music festival: источник не называет мероприятие фестивалем. Высокий ROUGE 0,55 не делает эту деталь верной.'),
 (False,'Сохранены ремонт, зелёный цвет и выбор последнего варианта. Пропущена суббота; намерение заказать передано без явного будущего времени.'),
 (True,"Выдумано, что Hayes находится у Smith дома. В источнике Hayes присутствует в школе, Smith заболел; PE состоится."),
 (True,'Перепутаны участники: Serena собирается купить себе джинсы, а не увидеть новые джинсы Jackie. Потеряны усталость Serena и просмотр Apprentice.'),
 (True,'Предположение Martha о батарее или процессоре превращено в установленный факт; добавлена проверка процессора Ken.'),
 (True,'George wrote означает, что эссе уже написано. В источнике George и Jenny только выясняют срок и требуемый объём.'),
 (True,'Отклонённое приглашение на brunch превращено в принятый план; 8:30 ошибочно привязано к выпивке на день рождения вместо ужина Cecilia.'),
 (True,'Перепутано направление непринятия: Peter не принимал Richard, а в ответе говорится о непринятии Peter партнёром. Последнее предложение оборвано.'),
 (False,'Верно переданы пропущенный автобус, начало встречи без Mike и отправка заявок в HR; пропущена главная проблема нехватки сотрудников.'),
 (True,'Идиома pick her ideas up понята буквально и приписана Sue. Источник: Sue заменяет заболевшую Jane, а Jane рискует потерять работу.'),
]
audit=[]
for p,(critical,note),d in zip(BEST['predictions'],notes,INPUTS['validation']):
    audit.append(dict(id=p['id'],prediction=p['prediction'],rougeL=p['rougeL'],
                      significant_factual_error=critical,review=note,source_dialogue=d['dialogue']))
audit_doc=dict(method=BEST['label'],reviewer='assistant manual source-based review',
               caveat='Qualitative audit, not an independent blinded factuality metric. Omissions are distinguished from unsupported claims.',
               significant_factual_error_cases=sum(x['significant_factual_error'] for x in audit),rows=audit)
(ROOT/'results/manual_audit.json').write_text(json.dumps(audit_doc,ensure_ascii=False,indent=2)+'\n')

frozen=dict(label=BEST['label'],rougeL=BEST['rougeL'],validation_ids=[p['id'] for p in BEST['predictions']],
            model_id=INPUTS['prior_config']['model_id'] if 'model_id' in INPUTS['prior_config'] else 'HuggingFaceTB/SmolLM2-360M-Instruct',
            revision='a10cc1512eabd3dde888204e902eca88bddb4951',
            seed=2026,candidate_generators=[{k:r[k] for k in ['label','system','instruction','config']} for r in INPUTS['candidates']],
            gate=['empty answer','source speaker name followed by colon','at least two complete unchanged source turns'],
            selection=BEST['method'],fallback=dict(generator=INPUTS['candidates'][0]['label'],
              modifications=['mask completion of speaker-colon token sequences','mask completion of any exact 12-token source span']),
            source_weights=json.loads((ROOT/'config.json').read_text())['selection']['source_weights'],
            runtime=dict(selection_seconds=BEST['elapsed_seconds'],cached_old3_generation_seconds=sum(r['seconds'] for r in INPUTS['candidates']),
                         precomputed_fallback_generation_all12_seconds=next(r['elapsed_seconds'] for r in RUNS if r['label']=='constrained_beam6'),
                         note='Selection timing excludes model generation. Actual fallback is needed only for two validation examples; all12 were precomputed for the matched experiment.'),
            status='validation research only; does not replace the completed submission',
            factuality_warning='8 of12 answers contain significant unsupported claims or role/modality errors in a qualitative source-based audit.')
(ROOT/'results/best_validation_config.json').write_text(json.dumps(frozen,ensure_ascii=False,indent=2)+'\n')

text='''## 10. Итоги и ограничения

Проверено **17 вариантов** на тех же 12 открытых примерах; все операции модели выполнены в Google Colab на Tesla T4. Два старых ответа воспроизвелись точно. Модель и её версия сохранены, веса не обучались, дополнительные данные и модели не использовались.

| Метод | ROUGE-L | Сбоев формата из 12 |
|---|---:|---:|
| Исходный baseline | 0,228001 | — |
| Прежний выбранный метод | 0,274841 | 4 |
| Предыдущее исследование, максимум | 0,290933 | 2 |
| Ограничения на копирование, beam6 | 0,306633 | 0 |
| **Жёсткий отсев старых 3 + фиксированный запасной вариант** | **0,320715** | **0** |
| Обратная вероятность, старые 3 | 0,313508 | 0 |
| Нормированная вероятность, старые 3 | 0,293863 | 0 |
| PMI, старые 3 | 0,282462 | 0 |
| Context-aware, остановка на границах | 0,277086 | 1 |
| Выбор той же моделью, баланс позиций | 0,273099 | 0 |

Полная таблица — в результатах разделов выше и `results/comparison.csv`. Максимум вырос на **0,045874** относительно прежнего выбранного метода: 3 примера улучшились, 8 не изменились, 1 ухудшился. Сбой формата означает реплики вида «имя: текст» или копирование нескольких полных реплик; отсутствие такого сбоя не означает достоверность пересказа.

Лучший вариант отбрасывает пустые ответы, ответы с именем участника перед двоеточием и дословные копии нескольких реплик. Среди остальных используется прежнее согласие кандидатов с фиксированными проверками по источнику. Если не подходит ни один — используется один запасной вариант с ограничениями на копирование. На validation он понадобился для эссе George/Jenny и расставания Richard/Peter. Других запасных попыток или выбора по эталону нет.

**Время отбора около 0,10 с — это только отбор готовых кандидатов, не генерация всех ответов.** Старые три набора переиспользованы; их историческое суммарное время 76,21 с. Полный эксперимент запасной генерации на 12 примерах занял 17,29 с. При применении метода заново три кандидата нужно сгенерировать, а запасной — только при отсутствии допустимых.

### Проверка содержания

Ручной разбор исходных диалогов выявил значимые фактические ошибки в **8 из 12** ответов лучшего по ROUGE варианта. Это качественная проверка ассистентом, не независимая слепая оценка. Полный разбор — `results/manual_audit.json`.

| Пример | Что произошло |
|---|---|
| Emma, ROUGE 0,55 | Выдуман музыкальный фестиваль. |
| Hayes/Smith | Hayes ошибочно оказался у Smith дома; потерян смысл замены заболевшего учителя. |
| George/Jenny | «Нужно написать эссе» превращено в «George написал эссе». Это самый большой прирост ROUGE, но ошибка модальности осталась. |
| Tania/Galia | Отказ от brunch превратился в согласие; время ужина привязано к другому событию. |
| Richard/Peter | Перепутано, кто кого не принимал; ответ оборван. |
| Sue/Jane | Неверно понята идиома и перепутана ответственность участников. |

Следовательно, подтверждено исправление формата и рост метрики на используемой выборке; **улучшение фактической точности не доказано**. Обычная вероятность текста, обратная вероятность, PMI и выбор ответов самой маленькой моделью не стали надёжным средством проверки фактов.

### Стабильность и техническая находка

Описательный парный bootstrap для прироста лучшего метода дал диапазон примерно **от −0,0038 до +0,1153**. Выборка мала и многократно использована для настройки; этот диапазон не учитывает выбор лучшего метода и не подтверждает обобщение на закрытом тесте.

В ручном декодировании обнаружено продолжение после `<|endoftext|>`: оно порождало посторонний вопрос о собеседовании. Остановка на `<|endoftext|>`, `<|im_start|>` и `<|im_end|>` убрала это продолжение. Токены сохранены в `*_token_trace.json`; остановка на endoftext подтверждена в 2 примерах обычного greedy и 1 примере context-aware. Копирование реплик в этих вариантах полностью не исчезло.

**Готовый конкурсный блокнот и submission CSV сохранены без изменений.** Новый скрытый тест не запускался. Здесь зафиксированы отдельные validation-эксперименты, их удачные и неудачные результаты.
'''
(ROOT/'conclusions.json').write_text(json.dumps({'markdown':text},ensure_ascii=False,indent=2)+'\n')
print('Saved full source-based audit, selected method config and notebook conclusions')
