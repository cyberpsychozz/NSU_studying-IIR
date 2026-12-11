"""Package observed Colab results and a source-based qualitative comparison."""
import json
from pathlib import Path

ROOT=Path(__file__).parent
RUNS=json.loads((ROOT/'results/runs.json').read_text())
BY_LABEL={r['label']:r for r in RUNS}
previous=BY_LABEL['previous_best_cached']
alternative=BY_LABEL['selected_transform_consensus3']
notes=[
 (False,'Сохранены вечеринка, приглашения, карточка и число гостей. Формулировка совместного планирования несколько обобщает распределение обязанностей.'),
 (True,'Угроза вообще не покупать мороженое превращена в решение не покупать vanilla. Реплика про Rocky Road не доказывает такую формулировку решения Stacy.'),
 (True,'Музыкальный фестиваль по-прежнему выдуман: источник не называет тип мероприятия.'),
 (False,'Сохранены ремонт, зелёный цвет и выбор. Пропущена суббота; намерение заказать передано как заказ без явного будущего времени.'),
 (True,'Hayes по-прежнему ошибочно помещён в дом Smith. Одного списка правильных имён недостаточно, чтобы проверить отношение между ними.'),
 (True,'Роли перепутаны: работа с клиентами принадлежит Jackie, а приглашает в магазин Jackie Serena. Ответ меняет эти связи.'),
 (True,'Предположение Martha о батарее или процессоре превращено в факт, и добавлена проверка процессора Ken.'),
 (False,'Ошибка «George уже написал эссе» исчезла. Обсуждение срока и объёма передано верно, но сами 10000 слов пропущены.'),
 (True,'Отказы от brunch и ужина игнорируются; время8:30 вновь привязано к выпивке, а не к ужину Cecilia.'),
 (False,'Расставание Richard и Peter передано без прежней инверсии того, кто кого не принимал. Причина и длительность отношений пропущены.'),
 (False,'Пропущенный автобус и начало встречи John без Mike переданы правильно. Проблема нехватки сотрудников опущена.'),
 (False,'Прежней явной замены Sue и Jane в обязанности нет. Но идиома остаётся неясной, настроение Sue интерпретировано свободно, а согласие Sue заменить Jane не передано.'),
]
rows=[]
for before,after,(significant,note) in zip(previous['predictions'],alternative['predictions'],notes):
    rows.append(dict(id=after['id'],before=before['prediction'],after=after['prediction'],
                     rougeL_before=before['rougeL'],rougeL_after=after['rougeL'],
                     significant_factual_error=significant,review=note))
audit=dict(method='selected_transform_consensus3',score=alternative['rougeL'],
           review_type='assistant qualitative source-based audit; not blinded and not independent',
           significant_error_cases=sum(x['significant_factual_error'] for x in rows),rows=rows,
           warning='A lower subjective error count does not establish a general improvement; errors remain and information is omitted.')
(ROOT/'results/manual_comparison.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n')
selection=dict(selected='previous_best_cached',reason='No tested preprocessing or reranking exceeded the existing validation maximum.',
               unchanged_validation_rougeL=previous['rougeL'],new_best=BY_LABEL['source_consensus_pool']['rougeL'],
               quality_alternative=dict(label=alternative['label'],rougeL=alternative['rougeL'],status='research alternative, not a replacement of the metric leader'),
               hidden_test_run=False,submission_changed=False)
(ROOT/'results/decision.json').write_text(json.dumps(selection,ensure_ascii=False,indent=2)+'\n')
literature=json.loads((ROOT/'literature_review.json').read_text())
if not any('SUPERT' in r['title'] for r in literature):
    literature.append(dict(title='SUPERT: Towards New Frontiers in Unsupervised Evaluation Metrics for Multi-Document Summarization',url='https://aclanthology.org/2020.acl-main.124/',
                           takeaway='Reference-free source-based evaluation uses contextual embeddings and selected source sentences.',
                           adaptation='Not reproduced: additional embedding models are excluded. Our lexical TF-IDF and IDF-set coverage tests are separate elementary controls.'))
(ROOT/'literature_review.json').write_text(json.dumps(literature,ensure_ascii=False,indent=2)+'\n')

names={'chat_normalized':'Раскрытие сокращений','narrative_quotes':'Повествование с цитатами','first_person_anchored':'Привязка первого лица','entity_inventory':'Список имён, чисел и времени','negative_cue_inventory':'Дословные сигналы отрицания','normalized_quotes':'Сокращения + цитаты','anchored_entity_inventory':'Первое лицо + список сущностей','json_turns':'Обратимые JSON-реплики','xml_turns':'Обратимые XML-реплики'}
table='| Предобработка | ROUGE-L | Сбоев расширенного формата |\n|---|---:|---:|\n'
for label,title in names.items():
    r=BY_LABEL[label];table+=f"| {title} | {r['rougeL']:.6f} | {r['strict_format_failures']} |\n"
text='''## 16. Что дали поиск литературы и новые эксперименты

**Нового рекорда ROUGE нет: остаётся 0,320715.** Ни одна проверенная предобработка не превысила даже сопоставимый одиночный генератор без неё —0,306633. Прежний лучший метод сохраняется; новый скрытый тест не запускался и submission не менялся.

Изучены7 первичных работ. Проверены9 видов предобработки, всего11 конфигураций генерации на12 разрешённых примерах. В журнале40 сравнений, включая кешированные контрольные точки, одинаковые по ответам защитные варианты и повторное ранжирование; это не40 независимых экспериментов. Все134 модельных вызова, включая2 проверки воспроизводимости, выполнены на T4 в Colab. Веса не дообучались, дополнительные модели не подключались.

'''+table+'''
Дополнительные результаты:

| Составной вариант | ROUGE-L |
|---|---:|
| Список сущностей во всех3 генераторах + прежний отбор | 0,306999 |
| Старые3 + преобразованные3, прежний отбор | 0,290825 |
| Расширенный пул, строгий формат и согласие с проверками источника | 0,309352 |
| TF-IDF-косинус к исходному диалогу | 0,270660 |
| Взвешенный F1 по словам источника | 0,266726 |

Входная предобработка меняет распределение знакомых модели шаблонов. Наша маленькая замороженная модель часто начинает копировать повествование, JSON или XML вместо того, чтобы извлекать главное. Поэтому успешные идеи из работ с дообучением BART нельзя переносить сюда как гарантированное улучшение.

### Лемматизация и NER

Полная лемматизация не проверялась и не названа выполненной. Удалять грамматические формы из исходного диалога без основания рискованно: для резюме важно различать «нужно написать», «пишет» и «написал». Проверена более осторожная альтернатива — раскрытие сокращений с сохранением времён и отрицаний; она снизила балл до0,287077.

Предобученная NER-модель не загружалась: по условиям используется только SmolLM2. Проверен детерминированный список исходных написаний имён, чисел и времени. Это не полноценный NER и не извлечение отношений. Например, все имена Hayes и Smith присутствуют в источнике, но фраза «Hayes у Smith дома» всё равно неверна. Именно такую ошибку список имён не исправил.

Привязка первого лица также не стала полноценным coreference: правила связывают только автора с «я/мой/мне». Неоднозначные «ты/он/она/мы» не разрешаются. Автоматическая замена без надёжного понимания адресата могла бы добавить новые ошибки.

### Что всё-таки улучшено

Расширена проверка выходного формата. Теперь она выявляет перечни имён, сериализованные данные, обращения от первого и второго лица, повторяющиеся инструкции и цитирование нескольких реплик. Старый индикатор с двоеточием пропускал такие случаи. Эффект проверен отдельно, с фиксированным возвратом к прежнему методу; он не представлен как доказательство достоверности.

У варианта0,306999 есть отдельные качественные улучшения: George и Jenny теперь обсуждают эссе, вместо ложного утверждения о готовом тексте; расставание Richard и Peter передано без инверсии того, кто кого не принимал. Однако часть важных деталей пропала, а ошибки с brunch, Hayes и музыкальным фестивалем остались. В качественном разборе значимые ошибки отмечены в6 из12 ответов, против8 в прежнем разборе лидера. Это субъективная проверка ассистентом, не независимая оценка и не доказательство общего улучшения.

### Что следует из литературы

- [Narrate Dialogues](https://aclanthology.org/2022.findings-emnlp.261/) исследует повествовательное представление и разрешение местоимений. Здесь проверены только ограниченные варианты на правилах; InstructGPT и дообучение из статьи не используются.
- [Speaker Name Sensitivity](https://aclanthology.org/2023.findings-acl.129/) показывает чувствительность к именам и возможное ухудшение качества при замене на ID. Поэтому мы сохранили реальные имена, а не обезличивали их вслепую.
- [A Bag of Tricks](https://aclanthology.org/2021.emnlp-main.631/) не подтверждает, что выделение отрицаний всегда полезно: оно в основном ухудшило показатели в той постановке. Наш упрощённый вариант с дословными сигналами тоже не помог.
- [DIASUMFACT](https://aclanthology.org/2023.acl-long.377/) разделяет фактические ошибки на несколько типов и показывает трудность их автоматического обнаружения. Это обосновывает разбор сущностей, отношений, отрицаний и модальности по отдельности; сам датасет не загружался.

Следующий обоснованный объект исследования — отношения между людьми и статус договорённостей при сохранении исходного текста. Простое добавление лингвистической разметки не стало решением. Текущий результат остаётся только результатом на многократно используемых12 validation-примерах.
'''
for a,b in {'—0,':'— 0,','Изучены7':'Изучены 7','Проверены9':'Проверены 9','всего11':'всего 11','на12':'на 12','журнале40':'журнале 40','не40':'не 40','Все134':'Все 134','включая2':'включая 2','всех3':'всех 3','Старые3':'Старые 3','преобразованные3':'преобразованные 3','до0,':'до 0,','варианта0,':'варианта 0,','в6 из12':'в 6 из 12','против8':'против 8','используемых12':'используемых 12'}.items():text=text.replace(a,b)
(ROOT/'conclusions.json').write_text(json.dumps({'markdown':text},ensure_ascii=False,indent=2)+'\n')
print('Saved literature findings, decision to retain old maximum, and qualitative comparison')
