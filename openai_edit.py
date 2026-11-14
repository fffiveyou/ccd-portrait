"""Plan and run one explicitly authorized OpenAI image request; explicit consent and local budget checks required."""
import argparse
import base64
from datetime import datetime, timezone
from decimal import Decimal
import io
import json
import os
from pathlib import Path
import re
import time
import urllib.request
import uuid

from PIL import Image
import ccd


def fingerprint(value):
    return ccd.digest(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                 ensure_ascii=False).encode('utf-8'))


def synthetic_prompt(scene):
    settings = {
        'indoor': 'A small birthday gathering in a cafe, cream fabric backdrop, balloons, a red knit sweater, a small cake on a table and a metallic gift box. Soft warm room lighting, no flash.',
        'daylight': 'A garden cafe in daylight, green foliage and a recognizable terrace behind the person. Soft natural daylight, no flash.',
        'night': 'A city cafe terrace at night, warm window lights and recognizable street details behind the person. Dim available light, no flash.'}
    return ('Create a photorealistic camera snapshot of a fictional adult woman about 28 years old, '
            'not based on any real person or supplied photograph. Waist-up composition, camera about '
            'one meter away, natural face proportions, visible natural skin texture and small freckles, '
            'relaxed lively expression, dark hair with loose bangs, one hand raised beside her cheek '
            'without hiding her eyes. Both eyes, facial edges and fingers should be readable. '
            + settings[scene] + ' This is a clean modern-camera BEFORE photograph for a public '
            'retouching demonstration: no added grain, no retro filter, no bloom, no beauty smoothing, '
            'no logos, no writing, no split panels, no watermarks.')


def parameters(model, size, quality):
    if not isinstance(model, str) or not re.fullmatch(r'[a-zA-Z0-9_.-]+', model):
        raise ValueError('An explicit model identifier is required')
    if quality not in ('low', 'medium', 'high'):
        raise ValueError('Use an explicit low, medium or high quality')
    if not re.fullmatch(r'[1-9][0-9]*x[1-9][0-9]*', size):
        raise ValueError('Explicit WIDTHxHEIGHT is required; auto is not budgetable here')
    width, height = map(int, size.split('x'))
    if min(width, height) < 16 or max(width, height) > 3840 or max(width, height)/min(width, height) > 3:
        raise ValueError('Unsupported output bounds')
    if width % 16 or height % 16 or not 655360 <= width*height <= 8294400:
        raise ValueError('Dimensions must be multiples of 16 within the supported pixel limits')
    return {'model': model, 'size': size, 'quality': quality, 'n': 1, 'output_format': 'png'}


def edit_inputs(original, job_path, reference=None, config_path=None):
    job = ccd.read_json(job_path)
    ccd.validate_job_parameters(job)
    reference = ccd.reference_for_job(job, reference, config_path)
    image, info = ccd.canonical(original)
    if info != job['source']:
        raise ValueError('Job source mismatch')
    images, hashes = [image], [info['source_sha256']]
    if reference:
        image, info = ccd.canonical(reference)
        if info != job['reference']:
            raise ValueError('Reference mismatch')
        images.append(image)
        hashes.append(info['source_sha256'])
    elif job['reference']:
        raise ValueError('Job requires the inherited reference')
    return job, images, hashes


def make_plan(operation, model, size, quality='medium', scene=None,
              original=None, job_path=None, reference=None, config_path=None, input_fidelity=None):
    settings = parameters(model, size, quality)
    if input_fidelity is not None:
        if operation != "edit" or model not in ("gpt-image-1.5", "gpt-image-1.5-2025-12-16") or input_fidelity not in ("low", "high"):
            raise ValueError("Explicit input fidelity is supported only for gpt-image-1.5 edits")
        settings["input_fidelity"] = input_fidelity
    images, hashes = [], []
    job_hash = None
    if operation == 'generate':
        prompt = synthetic_prompt(scene)
    elif operation == 'edit':
        job, images, hashes = edit_inputs(original, job_path, reference, config_path)
        prompt = ccd.prompt(job)
        job_hash = fingerprint(job)
        native_size = f'{images[0].shape[1]}x{images[0].shape[0]}'
        if size != native_size:
            raise ValueError('Edit output must match canonical original size; do not rescale the face')
    else:
        raise ValueError('Unsupported operation')
    return {'schema': 2, 'operation': operation, 'scene': scene,
            'settings': settings, 'prompt': prompt,
            'job_sha256': job_hash, 'input_sha256': hashes,
            'rgb_sha256': [ccd.digest(a.tobytes()) for a in images]}


def budget_ceiling(auth, entries, ledger, provider="openai"):
    """Validate an optional remaining-credit grant against a frozen ledger prefix."""
    policy_path = auth.get('budget_policy')
    bound = {e['budget_policy_sha256'] for e in entries if e.get('budget_policy_sha256')}
    if not policy_path:
        if provider != 'openai':
            raise ValueError('A separate explicit provider budget policy is required')
        if bound or auth.get('budget_policy_sha256'):
            raise ValueError('Pinned budget policy required; legacy authorization cannot bypass it')
        return Decimal('15'), None
    path = Path(policy_path).resolve()
    if path.is_relative_to(Path(__file__).resolve().parent):
        raise ValueError('Keep budget policy outside the public skill directory')
    raw = path.read_bytes()
    policy_hash = ccd.digest(raw)
    if auth.get('budget_policy_sha256') != policy_hash or (bound and bound != {policy_hash}):
        raise ValueError('Budget policy changed or conflicts with pinned ledger policy')
    policy = json.loads(raw)
    if policy.get('schema') != 1 or policy.get('approved') is not True or policy.get('provider') != provider:
        raise ValueError('Explicit approved budget policy required')
    expires = datetime.fromisoformat(policy['expires_at'])
    if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
        raise ValueError('Budget policy expired or lacks timezone')
    if Path(policy['ledger']).resolve() != Path(ledger).resolve():
        raise ValueError('Policy belongs to another ledger')
    count = policy['baseline_entry_count']
    if type(count) is not int or count < 0 or count > len(entries):
        raise ValueError('Invalid budget baseline length')
    if fingerprint(entries[:count]) != policy['baseline_sha256']:
        raise ValueError('Budget baseline changed; do not reset or rewrite the ledger')
    baseline = sum((Decimal(e['reserve_usd']) for e in entries[:count]), Decimal(0))
    declared = Decimal(str(policy['baseline_reserved_usd']))
    remaining = Decimal(str(policy['remaining_spend_cap_usd']))
    if not declared.is_finite() or declared != baseline or not remaining.is_finite() or remaining <= 0:
        raise ValueError('Invalid remaining-credit grant')
    return baseline + remaining, policy_hash


def reserve(authorization, ledger, plan, provider="openai"):
    """Reserve across the project, round and task. Unknown billing stays charged."""
    auth = ccd.read_json(authorization)
    if provider not in ('openai', 'gemini') or plan.get('provider', 'openai') != provider:
        raise ValueError('Plan/provider mismatch')
    if auth.get('provider') != provider or auth.get('approved') is not True:
        raise ValueError('Explicit matching-provider authorization required')
    if auth.get('plan_sha256') != fingerprint(plan) or auth.get('input_sha256') != plan['input_sha256']:
        raise ValueError('Authorization does not cover this request and its exact inputs')
    expires = datetime.fromisoformat(auth['expires_at'])
    if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
        raise ValueError('Authorization expired or lacks timezone')
    for field in ('round_id', 'task_id', 'cost_basis'):
        if not isinstance(auth.get(field), str) or not auth[field].strip():
            raise ValueError('Missing authorization field: ' + field)
    amount, task_limit, round_limit, limit = (Decimal(str(auth[k])) for k in
        ('reserve_usd', 'task_limit_usd', 'round_limit_usd', 'total_limit_usd'))
    if not all(v.is_finite() for v in (amount, task_limit, round_limit, limit)):
        raise ValueError('Invalid cost values')
    if not 0 < amount <= task_limit <= round_limit <= limit:
        raise ValueError('Require per-call <= task <= approved round <= project')
    if Path(auth['ledger']).resolve() != Path(ledger).resolve():
        raise ValueError('Use the authorized shared ledger')
    lock = Path(str(ledger) + '.lock')
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.close(fd)
        entries = [json.loads(line) for line in Path(ledger).read_text(encoding='utf-8').splitlines()] if Path(ledger).exists() else []
        seen = set()
        for e in entries:
            if e.get('provider', 'openai') != provider:
                raise ValueError('Do not mix provider ledgers or reuse another provider grant')
            held = Decimal(e['reserve_usd'])
            if e.get('schema') != 2 or not held.is_finite() or held <= 0 or e['reservation_id'] in seen:
                raise ValueError('Invalid ledger; audit manually, never reset to evade caps')
            seen.add(e['reservation_id'])
        ceiling, policy_hash = budget_ceiling(auth, entries, ledger, provider)
        if limit > ceiling:
            raise ValueError('Project limit exceeds approved budget policy')
        task_entries = [e for e in entries if e['task_id'] == auth['task_id']]
        round_entries = [e for e in entries if e['round_id'] == auth['round_id']]
        if any(Decimal(e['round_limit_usd']) != round_limit for e in round_entries):
            raise ValueError('Approved round ceiling changed')
        subject = fingerprint({'operation': plan['operation'], 'inputs': plan['input_sha256'], 'scene': plan['scene']})
        if any(e['subject_sha256'] != subject for e in task_entries):
            raise ValueError('Task ID already belongs to another input/operation')
        def total(rows):
            return sum((Decimal(e['reserve_usd']) for e in rows), Decimal(0))
        if (total(entries) + amount > limit or total(round_entries) + amount > round_limit
                or total(task_entries) + amount > task_limit or len(task_entries) >= 3):
            raise ValueError('Project, round, task budget or three-attempt ceiling reached')
        entry = {'schema': 2, 'reservation_id': str(uuid.uuid4()), 'task_id': auth['task_id'],
                 'round_id': auth['round_id'], 'round_limit_usd': str(round_limit),
                 'reserve_usd': str(amount), 'time': datetime.now(timezone.utc).isoformat(),
                 'auth_sha256': ccd.digest(Path(authorization).read_bytes()),
                 'plan_sha256': fingerprint(plan), 'subject_sha256': subject,
                 'operation': plan['operation'], 'model': plan['settings']['model'],
                 'status': 'RESERVED_BILLING_UNKNOWN'}
        if provider != 'openai':
            entry['provider'] = provider
        if policy_hash:
            entry['budget_policy_sha256'] = policy_hash
        with Path(ledger).open('a', encoding='utf-8') as file:
            file.write(json.dumps(entry) + '\n')
            file.flush()
            os.fsync(file.fileno())
    finally:
        lock.unlink()
    return auth, entry


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_image(key, plan, images):
    if [ccd.digest(a.tobytes()) for a in images] != plan['rgb_sha256']:
        raise ValueError('Upload pixels do not match the approved plan')
    if plan['operation'] == 'generate' and images:
        raise ValueError('Synthetic generation cannot upload images')
    if plan['operation'] == 'edit' and not images:
        raise ValueError('Editing requires an original')
    fields = dict(plan['settings'], prompt=plan['prompt'])
    if plan['operation'] == 'generate':
        body = json.dumps(fields).encode('utf-8')
        content_type, endpoint = 'application/json', 'generations'
    else:
        boundary = uuid.uuid4().hex
        chunks = []
        for name, value in fields.items():
            chunks.append(('--' + boundary + '\r\nContent-Disposition: form-data; name="' + name + '"\r\n\r\n' + str(value) + '\r\n').encode())
        for index, data in enumerate(images):
            stream = io.BytesIO()
            Image.fromarray(data).save(stream, format='PNG', icc_profile=ccd.SRGB)
            chunks.append(('--' + boundary + '\r\nContent-Disposition: form-data; name="image[]"; filename="input' + str(index) + '.png"\r\nContent-Type: image/png\r\n\r\n').encode() + stream.getvalue() + b'\r\n')
        chunks.append(('--' + boundary + '--\r\n').encode())
        body = b''.join(chunks)
        content_type, endpoint = 'multipart/form-data; boundary=' + boundary, 'edits'
    request = urllib.request.Request('https://api.openai.com/v1/images/' + endpoint, data=body,
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': content_type})
    network_started = time.perf_counter()
    request_started_at = datetime.now(timezone.utc).isoformat()
    with urllib.request.build_opener(NoRedirect).open(request, timeout=180) as response:
        payload = json.load(response)
        request_id = response.headers.get('x-request-id')
    network_seconds = time.perf_counter() - network_started
    response_received_at = datetime.now(timezone.utc).isoformat()
    if len(payload['data']) != 1:
        raise ValueError('Provider returned an unexpected candidate count')
    data = base64.b64decode(payload['data'][0]['b64_json'], validate=True)
    with Image.open(io.BytesIO(data)) as probe:
        if probe.format != 'PNG':
            raise ValueError('Provider returned a non-PNG image')
        actual_size = list(probe.size)
        probe.verify()
    return data, {'request_id': request_id, 'usage': payload.get('usage'),
                  'actual_size': actual_size, 'billing': 'UNRECONCILED',
                  'request_started_at': request_started_at, 'response_received_at': response_received_at,
                  'network_seconds': round(network_seconds, 6)}


def run(args, key, adapter=None):
    plan = ccd.read_json(args.plan)
    settings = plan['settings']
    if plan['operation'] == 'edit' and (not args.original or not args.job):
        raise ValueError('Edit execution requires --original and --job')
    if plan['operation'] == 'generate' and any((args.original, args.job, args.reference)):
        raise ValueError('Synthetic generation does not accept photos or edit jobs')
    config_path = getattr(args, 'config', None)
    provider = 'openai' if adapter is None else adapter.PROVIDER
    expected = (make_plan(plan['operation'], settings['model'], settings['size'], settings['quality'],
                         plan['scene'], args.original, args.job, args.reference, config_path, settings.get('input_fidelity'))
                if adapter is None else adapter.rebuild(plan, args))
    if plan != expected:
        raise ValueError('Request plan or input changed; prepare and authorize the exact new plan')
    images = [] if plan['operation'] == 'generate' else edit_inputs(args.original, args.job, args.reference, config_path)[1]
    args.output.mkdir(parents=True, exist_ok=False)
    record = {'status': 'FAILED', 'visual_status': 'HUMAN_REVIEW_PENDING',
              'operation': plan['operation'], 'plan_sha256': fingerprint(plan),
              'job_sha256': plan['job_sha256']}
    if adapter is not None:
        record['provider'] = provider
    run_started = time.perf_counter()
    record['run_started_at'] = datetime.now(timezone.utc).isoformat()
    try:
        _, entry = (reserve(args.authorization, args.ledger, plan) if adapter is None
                    else reserve(args.authorization, args.ledger, plan, provider))
        record['reservation'] = entry
        provider_started = time.perf_counter()
        try:
            data, receipt = (request_image(key, plan, images) if adapter is None
                             else adapter.request_image(key, plan, images))
        finally:
            record['provider_seconds'] = round(time.perf_counter() - provider_started, 6)
        record.update(receipt)
        name = 'synthetic.png' if plan['operation'] == 'generate' else 'candidate.png'
        with (args.output / name).open('xb') as file:
            file.write(data)
        record['candidate_sha256'] = ccd.digest(data)
        record['synthetic_origin'] = plan['operation'] == 'generate'
        if receipt['actual_size'] != list(map(int, settings['size'].split('x'))):
            raise ValueError('Provider dimensions differ; candidate retained but not accepted')
        record['status'] = 'CANDIDATE_REQUIRES_GEOMETRY_AND_VISUAL_REVIEW'
    except Exception as error:
        record['error_type'] = type(error).__name__
        if hasattr(error, 'code'):
            record['http_status'] = error.code
        print('Request failed; inspect local receipt. Any reservation stays held. No automatic retry.')
        return 1
    finally:
        record['run_finished_at'] = datetime.now(timezone.utc).isoformat()
        record['run_seconds'] = round(time.perf_counter() - run_started, 6)
        ccd.write_json(args.output / 'receipt.json', record)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    generation = sub.add_parser('plan-generate', help='Prepare a fictional public portrait, without network access')
    generation.add_argument('scene', choices=('indoor', 'daylight', 'night'))
    edit = sub.add_parser('plan-edit', help='Freeze one exact edit request without network access')
    for name in ('original', 'job'):
        edit.add_argument(name, type=Path)
    edit.add_argument('--reference', type=Path)
    edit.add_argument('--config', type=Path)
    edit.add_argument('--input-fidelity', choices=('low','high'))
    for command in (generation, edit):
        command.add_argument('plan', type=Path)
        command.add_argument('--model', required=True)
        command.add_argument('--quality', choices=('low', 'medium', 'high'), default='medium')
        command.add_argument('--size', default=None)
    execute = sub.add_parser('run', help='Execute an approved plan exactly once')
    for name in ('plan', 'authorization', 'ledger', 'output'):
        execute.add_argument(name, type=Path)
    for name in ('original', 'job', 'reference', 'config'):
        execute.add_argument('--' + name, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'run':
            key = os.environ.get('OPENAI_API_KEY')
            if not key:
                parser.error('Set OPENAI_API_KEY privately in the environment; never paste it in chat')
            return run(args, key)
        if args.command == 'plan-generate':
            plan = make_plan('generate', args.model, args.size or '1024x1536', args.quality, args.scene)
        else:
            info = ccd.canonical(args.original)[1]
            size = args.size or 'x'.join(map(str, info['size']))
            plan = make_plan('edit', args.model, size, args.quality,
                             original=args.original, job_path=args.job, reference=args.reference, config_path=args.config, input_fidelity=args.input_fidelity)
        ccd.write_json(args.plan, plan)
        print(json.dumps({'plan_sha256': fingerprint(plan), 'input_sha256': plan['input_sha256'],
                          'network_calls': 0}))
        return 0
    except (ValueError, KeyError, OSError) as error:
        print('Stopped before acceptance: ' + type(error).__name__)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
