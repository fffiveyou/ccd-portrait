"""Experimental Gemini REST adapter. Offline-tested; real image quality is unverified."""
import argparse
import base64
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import sys
import time
import urllib.request
from PIL import Image
import ccd
import openai_edit as shared

PROVIDER = 'gemini'
MODELS = ('gemini-3.1-flash-image', 'gemini-nano-banana-2.1')
# Deliberately narrow documented 1K subset. Never silently resize a protected face.
SIZES = {'1024x1024': '1:1', '848x1264': '2:3', '1264x848': '3:2'}
ENDPOINT = 'https://generativelanguage.googleapis.com/v1/models/'


def make_plan(operation, model, size=None, scene=None, original=None,
              job_path=None, reference=None, config_path=None):
    if model not in MODELS:
        raise ValueError('Model not covered by this experimental adapter')
    images, hashes, job_hash = [], [], None
    if operation == 'edit':
        job, images, hashes = shared.edit_inputs(original, job_path, reference, config_path)
        native = f'{images[0].shape[1]}x{images[0].shape[0]}'
        size = size or native
        if size != native:
            raise ValueError('Output must match the frozen original; no implicit resizing')
        prompt, job_hash = ccd.prompt(job), shared.fingerprint(job)
    elif operation == 'generate' and scene in ('indoor', 'daylight', 'night'):
        if any(x is not None for x in (original, job_path, reference)):
            raise ValueError('Synthetic generation cannot upload images')
        size = size or '848x1264'
        prompt = shared.synthetic_prompt(scene)
    else:
        raise ValueError('Unsupported operation or scene')
    if size not in SIZES:
        raise ValueError('Unsupported Gemini working size; choose an explicitly approved working copy first')
    return {'schema': 1, 'provider': PROVIDER, 'operation': operation, 'scene': scene,
            'settings': {'model': model, 'size': size, 'image_size': '1K',
                         'aspect_ratio': SIZES[size], 'n': 1, 'output_format': 'png'},
            'prompt': prompt, 'job_sha256': job_hash, 'input_sha256': hashes,
            'rgb_sha256': [ccd.digest(a.tobytes()) for a in images]}


def rebuild(plan, args):
    return make_plan(plan['operation'], plan['settings']['model'], plan['settings']['size'],
                     plan['scene'], args.original, args.job, args.reference, getattr(args, 'config', None))


def request_image(key, plan, images):
    if plan.get('provider') != PROVIDER or plan['settings']['model'] not in MODELS:
        raise ValueError('Invalid Gemini plan')
    if [ccd.digest(a.tobytes()) for a in images] != plan['rgb_sha256']:
        raise ValueError('Upload pixels do not match the approved plan')
    if (plan['operation'] == 'edit' and not images) or (plan['operation'] == 'generate' and images):
        raise ValueError('Operation/input mismatch')
    parts = [{'text': plan['prompt']}]
    for data in images:
        stream = io.BytesIO()
        Image.fromarray(data).save(stream, format='PNG', icc_profile=ccd.SRGB)
        parts.append({'inlineData': {'mimeType': 'image/png',
                                    'data': base64.b64encode(stream.getvalue()).decode('ascii')}})
    body = {'contents': [{'role': 'user', 'parts': parts}],
            'generationConfig': {'candidateCount': 1, 'responseModalities': ['TEXT', 'IMAGE'],
                                 'imageConfig': {'aspectRatio': plan['settings']['aspect_ratio'],
                                                 'imageSize': plan['settings']['image_size']}}}
    request = urllib.request.Request(ENDPOINT + plan['settings']['model'] + ':generateContent',
        data=json.dumps(body).encode(), headers={'x-goog-api-key': key, 'Content-Type': 'application/json'})
    started = time.perf_counter()
    started_at = datetime.now(timezone.utc).isoformat()
    with urllib.request.build_opener(shared.NoRedirect).open(request, timeout=180) as response:
        payload = json.load(response)
        request_id = response.headers.get('x-request-id')
    elapsed = time.perf_counter() - started
    received_at = datetime.now(timezone.utc).isoformat()
    if payload.get('promptFeedback', {}).get('blockReason'):
        raise ValueError('Provider blocked this request; no candidate accepted')
    candidates = payload.get('candidates', [])
    if len(candidates) != 1 or candidates[0].get('finishReason') != 'STOP':
        raise ValueError('Expected one completed candidate')
    output = [p['inlineData'] for p in candidates[0].get('content', {}).get('parts', [])
              if 'inlineData' in p and not p.get('thought', False)]
    if len(output) != 1 or output[0].get('mimeType') != 'image/png':
        raise ValueError('Expected exactly one final PNG; text-only or other formats are not accepted')
    data = base64.b64decode(output[0]['data'], validate=True)
    with Image.open(io.BytesIO(data)) as probe:
        if probe.format != 'PNG':
            raise ValueError('Image bytes do not match PNG MIME type')
        actual_size = list(probe.size)
        probe.verify()
    return data, {'provider': PROVIDER, 'request_id': request_id,
                  'usage': payload.get('usageMetadata'), 'actual_size': actual_size,
                  'billing': 'UNRECONCILED', 'request_started_at': started_at,
                  'response_received_at': received_at, 'network_seconds': round(elapsed, 6)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    generate = commands.add_parser('plan-generate')
    generate.add_argument('scene', choices=('indoor','daylight','night'))
    edit = commands.add_parser('plan-edit')
    for name in ('original', 'job'):
        edit.add_argument(name, type=Path)
    for name in ('reference', 'config'):
        edit.add_argument('--'+name, type=Path)
    for command in (generate, edit):
        command.add_argument('plan', type=Path)
        command.add_argument('--model', required=True, choices=MODELS)
        command.add_argument('--size', choices=tuple(SIZES))
    run = commands.add_parser('run')
    for name in ('plan','authorization','ledger','output'):
        run.add_argument(name,type=Path)
    for name in ('original','job','reference','config'):
        run.add_argument('--'+name,type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'run':
            key = os.environ.get('GEMINI_API_KEY')
            if not key:
                parser.error('Set GEMINI_API_KEY privately in the executing environment')
            return shared.run(args, key, adapter=sys.modules[__name__])
        if args.command == 'plan-generate':
            plan=make_plan('generate',args.model,args.size,args.scene)
        else:
            plan=make_plan('edit',args.model,args.size,original=args.original,job_path=args.job,
                           reference=args.reference,config_path=args.config)
        ccd.write_json(args.plan,plan)
        print(json.dumps({'plan_sha256':shared.fingerprint(plan), 'input_sha256':plan['input_sha256'],
                          'provider':PROVIDER,'network_calls':0,'live_validation':'NOT_RUN'}))
        return 0
    except (ValueError,KeyError,OSError) as error:
        print('Stopped before acceptance: '+type(error).__name__)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
