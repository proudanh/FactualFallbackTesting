import json
from pathlib import Path

root = Path('runs/task_c_alphaedit_full_001')
subject_aliases = {'unkebench:805:0':'George Michael Chambers', 'unkebench:413:0':'Afonso II'}
for model in ('llama', 'qwen'):
    baseline = Path(f'runs/task_c_full_001/{model}')
    rows = json.loads((baseline / 'prompts.json').read_text())
    facts = {f['fact_id']:f for line in Path(f'artifacts/task_a/facts_locked_{model}.jsonl').read_text().splitlines()
             if (f := json.loads(line))}
    records, long, other = [], {}, {}
    for key, row in rows.items():
        fact = facts[row['fact_id']]
        prompt = fact['edit_prompt']
        subject = subject_aliases.get(fact['fact_id'], fact['subject'])
        left, right = prompt.split(subject, 1)
        template = left.replace('{','{{').replace('}','}}') + '{}' + right.replace('{','{{').replace('}','}}')
        assert template.format(subject) == prompt == row['edit_prompt']
        records.append({'case_id':int(key), 'requested_rewrite': {
            'prompt':template, 'subject':subject, 'target_new':{'str':fact['edit_target']},
            'target_true':{'str':fact['o_old']}, 'relation_id':fact['relation_id'],
        }})
        long[key] = row['prompts']['long_form']
        other[key] = {k:v for k,v in row['prompts'].items() if k != 'long_form'}
    assert len(records) == 160
    for name, obj in [('records', records), ('long', long), ('other', other)]:
        path = root / f'{model}_{name}.json'
        text = json.dumps(obj, ensure_ascii=False, indent=2) + '\n'
        if path.exists() and path.read_text() != text:
            raise RuntimeError(f'Input changed: {path}')
        path.write_text(text)
cfg = json.loads(Path('configs/p1/alphaedit_llama_1k.json').read_text())
(root / 'qwen_alphaedit_1k.json').write_text(json.dumps(cfg | {'model_name':'Qwen2.5-7B', 'v_loss_layer':27}, indent=2) + '\n')
