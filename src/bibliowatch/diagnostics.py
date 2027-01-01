"""Diagnostic local d'une tentative HTTP, sans en-têtes ni URL."""
import json
import logging
import os
from pathlib import Path
import re
import time
from uuid import uuid4

log = logging.getLogger(__name__)


def classify(content, task, data):
    if not content.strip():
        return 'empty'
    try:
        if task == 'score':
            obj = json.loads(content.strip().removeprefix('```json').removesuffix('```').strip())
            if (not isinstance(obj, dict) or type(obj.get('score')) is not int or
                    not 0 <= obj['score'] <= 100 or not isinstance(obj.get('reason'), str)
                    or not obj['reason'].strip() or set(obj) != {'score', 'reason'}):
                return 'schema'
        elif isinstance(data, list):
            from .scientific import parse_digest
            parse_digest(content, data)
        elif isinstance(data, dict) and 'passages' in data:
            from .scientific import verified_analysis
            source = ''.join(p['texte'] for p in data['passages'])
            passages = [dict(p, page=p.get('page')) for p in data['passages']]
            verified_analysis(content, source, passages)
        else:
            json.loads(content)
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        if isinstance(exc, json.JSONDecodeError) or isinstance(exc.__cause__, json.JSONDecodeError):
            return 'json'
        return 'evidence' if 'aucune affirmation' in str(exc) else 'schema'
    return 'ok'


def redact(text):
    for name, value in os.environ.items():
        if value and name.upper().endswith(('_KEY', '_TOKEN', '_SECRET', '_PASSWORD')):
            text = text.replace(value, '[masqué]')
    text = re.sub(r'(?i)bearer\s+[^\s",]+', 'Bearer [masqué]', text)
    return re.sub(r'(?i)((?:api[_-]?key|password|token|secret)["\s]*[:=]["\s]*)[^"\s&,]+',
                  r'\1[masqué]', text)


def save(folder, record, messages, content):
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for path in folder.glob('bw-*.json'):
        if re.fullmatch(r'bw-[0-9a-f]{32}(-raw)?\.json', path.name):
            days = 7 if path.name.endswith('-raw.json') else 30
            if time.time() - path.stat().st_mtime > days * 86400:
                path.unlink()
    name = 'bw-' + record['call_id']
    files = {name: record}
    if os.getenv('BIBLIOWATCH_CAPTURE_LLM') == '1':
        files[name + '-raw'] = dict(messages=[dict(role=m['role'], content=redact(m['content']))
                                              for m in messages], response=redact(content))
    for stem, obj in files.items():
        with os.fdopen(os.open(folder / (stem + '.json'), os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                               0o600), 'w', encoding='utf-8') as stream:
            json.dump(obj, stream, ensure_ascii=False)


def request(llm, messages, options, task, data, attempt):
    before = llm.usage.copy()
    start = time.monotonic()
    record = dict(call_id=uuid4().hex, model=redact(llm.model), options=options,
                  task='digest' if isinstance(data, list) else task, attempt=attempt + 1,
                  logical_call=llm.calls, finish_reason=None, category='provider',
                  tokens_per_minute=llm.tokens_per_minute, min_interval=llm.min_interval_seconds)
    content = ''
    budget = getattr(llm, 'budget', None)
    if budget:
        estimate = budget.reserve(record['call_id'], record['model'], options['max_completion_tokens'])
    try:
        response = llm.client.chat.completions.create(model=llm.model, messages=messages, **options)
        llm._record_usage(response)
        if budget:
            budget.settle(record['call_id'], estimate, getattr(response, 'usage', None))
        choice = response.choices[0]
        reason = getattr(choice, 'finish_reason', None)
        if isinstance(reason, str):
            record['finish_reason'] = reason if reason in ('stop', 'length', 'content_filter', 'tool_calls') else 'other'
        content = choice.message.content or ''
        if not isinstance(content, str):
            content = ''
            record['category'] = 'schema'
            raise ValueError('Contenu LLM non textuel')
        if reason == 'length':
            record['category'] = 'truncated'
            raise ValueError('Réponse LLM tronquée')
        record['category'] = classify(content, task, data)
        return content
    except Exception as exc:
        status = getattr(exc, 'status_code', None)
        if isinstance(status, int):
            record['http_status'] = status
        if budget and status in (400, 429):
            budget.cancel(record['call_id'])
        if status == 429:
            record['category'] = 'rate_limit'
        raise
    finally:
        record['usage'] = {key: value - before[key] for key, value in llm.usage.items()}
        record['seconds'] = round(time.monotonic() - start, 3)
        llm.last_diagnostic = record
        try:
            save(getattr(llm, 'diagnostics_dir', 'data/llm'), record, messages, content)
        except OSError:
            log.warning('Diagnostic LLM non enregistré (%s)', record['call_id'])
