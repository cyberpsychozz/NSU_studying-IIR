STOP = set('a an the i you he she it we they his her their my your our its this that these those of to in on at for from with and or but is are was were be been being have has had do does did will would can could should shall may might not no yes so as by about than then there here very just'.split())

COMMON_CAPITALS = set('A An The I He She They It His Her Their Its We You This That These Those In On At By For From To After Before When While However Unfortunately Yes No Okay Please Summary Maybe And But Also As Both All'.lower().split())

CALENDAR = set('monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december am pm today tomorrow yesterday tonight noon midnight'.split())

def rouge(pred, ref):
    return SCORER.score(str(ref), str(pred))['rougeL'].fmeasure

def speakers(dialogue):
    return list(dict.fromkeys(re.findall(r'^([^:\n]{1,40}):', dialogue, re.M)))

def format_reasons(dialogue, text):
    """Only source and candidate are accepted; never a reference."""
    names = speakers(dialogue)
    pattern = r'(?<!\w)(?:' + '|'.join(re.escape(s) for s in names) + r')\s*:'
    reasons = []
    if not text.strip():
        reasons.append('empty')
    if names and re.search(pattern, text):
        reasons.append('speaker_colon')
    lines = [s.strip() for s in dialogue.splitlines() if s.strip()]
    if sum(line in text for line in lines) >= 2:
        reasons.append('copied_multiple_turns')
    return reasons

def source_features(dialogue, text):
    src = SCORER._tokenizer.tokenize(dialogue)
    pred = SCORER._tokenizer.tokenize(text)
    longest = difflib.SequenceMatcher(None, src, pred, autojunk=False).find_longest_match().size
    src_words = set(re.findall(r'[a-z]+', dialogue.lower()))
    caps = {s.lower() for s in re.findall(r'\b[A-Z][a-z]+\b', text)} - COMMON_CAPITALS - CALENDAR
    nums = lambda s: set(x.replace(',', '') for x in re.findall(r'\b\d[\d,]*(?::\d+)?\b', s))
    pn, sn = nums(text), nums(dialogue)
    pc = set(re.findall(r'[a-z]+', text.lower())) & CALENDAR
    sc = src_words & CALENDAR
    content = [t for t in pred if t not in STOP]
    return dict(dialogue_format=float(bool(format_reasons(dialogue, text))),
                long_copy=longest/max(1,len(pred)) if longest >= 12 else 0.,
                unsupported_number=len(pn-sn)/max(1,len(pn)),
                unsupported_capitalized_token=len(caps-src_words)/max(1,len(caps)),
                unsupported_calendar=len(pc-sc)/max(1,len(pc)),
                source_content_precision_reward=sum(t in set(src) for t in content)/max(1,len(content)),
                unsupported_names=sorted(caps-src_words), unsupported_numbers=sorted(pn-sn),
                unsupported_dates=sorted(pc-sc), longest_copied_tokens=longest,
                rejection_reasons=format_reasons(dialogue,text))

def encode_prompt(user,system='You are a helpful assistant.'):
    return TOKENIZER.apply_chat_template([{'role':'system','content':system},{'role':'user','content':user}],
        tokenize=True,add_generation_prompt=True,return_tensors='pt').to('cuda')

def generate(user,system='You are a helpful assistant.',config=None,processors=None):
    ids=encode_prompt(user,system)
    kwargs=dict(config or CONFIG['generation'])
    if processors is not None:
        kwargs['logits_processor']=processors
    with TORCH.inference_mode():
        out=MODEL.generate(input_ids=ids,attention_mask=TORCH.ones_like(ids),pad_token_id=TOKENIZER.eos_token_id,**kwargs)
    return TOKENIZER.decode(out[0,ids.shape[1]:],skip_special_tokens=True).strip()

def consensus_and_source(dialogue,texts):
    cons=[float(np.mean([rouge(t,o) for j,o in enumerate(texts) if i!=j])) for i,t in enumerate(texts)]
    result=[]
    for score,text in zip(cons,texts):
        f=source_features(dialogue,text)
        for key,w in CONFIG['selection']['source_weights'].items():
            score+=(1 if key=='source_content_precision_reward' else -1)*w*f[key]
        result.append(float(score))
    return result

def select(dialogue,texts,scores,hard_gate=True):
    eligible=[i for i,t in enumerate(texts) if not hard_gate or not format_reasons(dialogue,t)]
    if not eligible:
        return None
    return max(eligible,key=lambda i:scores[i])
