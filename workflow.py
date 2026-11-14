"""Shared Agent/CLI attempt state; provider execution stays explicitly authorized."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from types import SimpleNamespace
import uuid

import ccd
import openai_edit
import review


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def locked(path):
    path = Path(path)
    lock = Path(str(path) + '.lock')
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.close(fd)
        yield
    finally:
        lock.unlink()


def save(path, state):
    path = Path(path)
    temp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temp.open('x', encoding='utf-8') as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def read(path):
    state = ccd.read_json(path)
    if state.get('schema') != 1 or len(state['attempts']) > 3:
        raise ValueError('Invalid workflow')
    _, source = ccd.canonical(state['original'])
    if source != state['source']:
        raise ValueError('Original changed after workflow creation')
    return state


def start(path, original, job, task_id, ledger=None):
    path = Path(path)
    if not task_id.strip():
        raise ValueError('A stable task ID is required')
    with locked(path):
        if path.exists():
            raise FileExistsError('Never overwrite or reset a workflow')
        data = ccd.read_json(job)
        ccd.validate_job_parameters(data)
        _, source = ccd.canonical(original)
        if data['source'] != source:
            raise ValueError('Job source mismatch')
        previous = []
        if ledger and Path(ledger).exists():
            previous = [json.loads(x) for x in Path(ledger).read_text(encoding='utf-8').splitlines()
                        if json.loads(x)['task_id'] == task_id]
        if previous:
            raise ValueError('Task already has provider attempts; do not reset it in a new workflow')
        state = dict(schema=1, task_id=task_id, original=str(Path(original).resolve()),
                     source=source, seed=data['seed'], created_at=now(), status='READY',
                     ledger=str(Path(ledger).resolve()) if ledger else None, attempts=[])
        ccd.write_json(path, state)
    return state


def begin(path, job, provider):
    if provider not in ('openai', 'gemini', 'agent-image-tool'):
        raise ValueError('Unsupported provider')
    with locked(path):
        state = read(path)
        if state['status'] not in ('READY', 'REWORK_ALLOWED') or len(state['attempts']) >= 3:
            raise ValueError('Pending, accepted or exhausted workflow cannot start another attempt')
        data = ccd.read_json(job)
        ccd.validate_job_parameters(data)
        if data['source'] != state['source'] or data['seed'] != state['seed']:
            raise ValueError('Rework must preserve original and deterministic seed')
        if provider in ('openai', 'gemini') and not state['ledger']:
            raise ValueError('API workflows require the existing shared budget ledger')
        attempt = dict(number=len(state['attempts'])+1, provider=provider,
                       job=str(Path(job).resolve()), job_sha256=ccd.digest(Path(job).read_bytes()),
                       started_at=now(), status='GENERATING')
        state['attempts'].append(attempt)
        state['status'] = 'GENERATING'
        save(path, state)
    return state


def close_failure(state, attempt, reason):
    attempt.update(status='FAILED', reason=reason, finished_at=now())
    state['status'] = 'EXHAUSTED' if len(state['attempts']) >= 3 else 'REWORK_ALLOWED'


def fail(path, reason):
    if not reason.strip():
        raise ValueError('Record why the attempt failed or was cancelled')
    with locked(path):
        state = read(path)
        if state['status'] != 'GENERATING':
            raise ValueError('Only a pending provider attempt can be marked failed')
        close_failure(state, state['attempts'][-1], reason)
        save(path, state)
    return state


def check_attempt(attempt):
    if ccd.digest(Path(attempt['job']).read_bytes()) != attempt['job_sha256']:
        raise ValueError('Attempt job changed; prepare a revision for a later attempt')


def attach(path, candidate, output, mask=None, reviewed=False, jpeg=False, receipt=None, keep_capture_time=False):
    with locked(path):
        state = read(path)
        if state['status'] != 'GENERATING':
            raise ValueError('Begin an attempt before attaching a candidate')
        attempt = state['attempts'][-1]
        check_attempt(attempt)
        # Validate before writing outputs. A failed preflight keeps the attempt pending.
        if Path(output).exists():
            raise FileExistsError('Use a new output directory')
        job, _, _, _ = ccd.inputs(state['original'], candidate, attempt['job'], mask)
        if job['parameters']['face_mode'] != 'normal' and not reviewed:
            raise ValueError('Strict core and alignment must actually be reviewed')
        if attempt['provider'] in ('openai', 'gemini'):
            if not receipt:
                raise ValueError('API receipt required')
            record = ccd.read_json(receipt)
            if record.get('status') != 'CANDIDATE_REQUIRES_GEOMETRY_AND_VISUAL_REVIEW':
                raise ValueError('Failed or incomplete provider receipt cannot be attached')
            reservation = record.get('reservation', {})
            if (record.get('provider', 'openai') != attempt['provider']
                    or reservation.get('provider', 'openai') != attempt['provider']):
                raise ValueError('Receipt provider mismatch')
            if record.get('job_sha256') != openai_edit.fingerprint(job):
                raise ValueError('Provider receipt is not bound to this exact job')
            if record.get('plan_sha256') != reservation.get('plan_sha256'):
                raise ValueError('Receipt plan differs from budget reservation')
            if datetime.fromisoformat(reservation['time']) < datetime.fromisoformat(attempt['started_at']):
                raise ValueError('Cannot attach an old provider call as a new attempt')
            if reservation.get('task_id') != state['task_id'] or record.get('candidate_sha256') != ccd.digest(Path(candidate).read_bytes()):
                raise ValueError('Provider receipt belongs to another task or candidate')
            entries = [json.loads(x) for x in Path(state['ledger']).read_text(encoding='utf-8').splitlines()]
            if reservation not in entries:
                raise ValueError('Receipt reservation absent from authorized shared ledger')
            attempt['receipt_sha256'] = ccd.digest(Path(receipt).read_bytes())
        try:
            ccd.finish(SimpleNamespace(original=Path(state['original']), styled=Path(candidate),
                                      job=Path(attempt['job']), mask=Path(mask) if mask else None,
                                      reviewed=reviewed, jpeg=jpeg, output=Path(output),
                                      keep_capture_time=keep_capture_time))
        except Exception as error:
            close_failure(state, attempt, 'Local processing failed: ' + type(error).__name__)
            save(path, state)
            raise
        out = Path(output).resolve()
        attempt.update(status='REVIEW_PENDING', output=str(out),
                       candidate_sha256=ccd.digest((out/'intermediate.png').read_bytes()),
                       master_sha256=ccd.digest((out/'master.png').read_bytes()),
                       mask_sha256=ccd.digest((out/'core.png').read_bytes()) if mask else None)
        state['status'] = 'REVIEW_PENDING'
        save(path, state)
    return state


def assess(path, visual):
    with locked(path):
        state = read(path)
        if state['status'] != 'REVIEW_PENDING':
            raise ValueError('No completed candidate awaiting review')
        attempt = state['attempts'][-1]
        check_attempt(attempt)
        out = Path(attempt['output'])
        for name, key in [('intermediate.png', 'candidate_sha256'), ('master.png', 'master_sha256')]:
            if ccd.digest((out/name).read_bytes()) != attempt[key]:
                raise ValueError('Candidate artifacts changed after attachment')
        mask = out/'core.png' if attempt['mask_sha256'] else None
        if mask and ccd.digest(mask.read_bytes()) != attempt['mask_sha256']:
            raise ValueError('Reviewed protection mask changed')
        result = review.assess(state['original'], out/'intermediate.png', attempt['job'],
                               out/'master.png', visual, out/'delivery.json', mask)
        attempt.update(status=result['status'], finished_at=now(),
                       delivery_sha256=ccd.digest((out/'delivery.json').read_bytes()))
        state['status'] = ('ACCEPTED' if result['status'] == 'DELIVERY_PASS' else
                           'EXHAUSTED' if len(state['attempts']) >= 3 else 'REWORK_ALLOWED')
        save(path, state)
    return state


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    s = sub.add_parser('start')
    for name in ('state', 'original', 'job'): s.add_argument(name, type=Path)
    s.add_argument('--task-id', required=True); s.add_argument('--ledger', type=Path)
    b = sub.add_parser('begin'); b.add_argument('state', type=Path); b.add_argument('job', type=Path)
    b.add_argument('--provider', required=True, choices=('openai', 'gemini', 'agent-image-tool'))
    f = sub.add_parser('fail'); f.add_argument('state', type=Path); f.add_argument('--reason', required=True)
    a = sub.add_parser('attach')
    for name in ('state', 'candidate', 'output'): a.add_argument(name, type=Path)
    a.add_argument('--mask', type=Path); a.add_argument('--reviewed', action='store_true')
    a.add_argument('--jpeg', action='store_true'); a.add_argument('--receipt', type=Path)
    a.add_argument('--keep-capture-time', action='store_true')
    v = sub.add_parser('review'); v.add_argument('state', type=Path); v.add_argument('visual', type=Path)
    args = vars(p.parse_args()); command = args.pop('command'); path = args.pop('state')
    try:
        state = {'start': start, 'begin': begin, 'fail': fail, 'attach': attach, 'review': assess}[command](path, **args)
        print(json.dumps({'status':state['status'], 'attempts':len(state['attempts'])}))
        return 2 if state['status'] in ('REWORK_ALLOWED', 'EXHAUSTED') else 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        p.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
