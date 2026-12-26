"""Local CCD job preparation, composition and independently reproducible QA."""
import argparse
import hashlib
import io
import json
import os
import re
from datetime import datetime
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageFilter, ImageOps

CHOICES = {
    'face_mode': ('normal', 'face-grain', 'pixel-exact'),
    'skin_tone': ('natural', 'original', 'brighter'),
    'grain': ('light', 'off', 'medium', 'heavy'),
    'ccd_strength': ('medium', 'light', 'strong'),
    'flash_strength': ('medium', 'low', 'high'),
    'softness': ('light', 'medium', 'strong', 'dreamy'),
    'low_res_feel': ('off', 'light', 'medium', 'strong'),
    'scene_mode': ('auto', 'indoor', 'daylight', 'night'),
    'background_darkening': ('off', 'light', 'medium', 'strong'),
}
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


class SourceChanged(ValueError):
    """The selected file no longer matches the studio preview."""


def canonical(path, *, expected_sha256=None):
    """Decode and fingerprint the same snapshot, even if the file is replaced."""
    payload = Path(path).read_bytes()
    checksum = digest(payload)
    if expected_sha256 is not None and checksum != expected_sha256:
        raise SourceChanged('原图已更改，请重新选择并确认预览后再导出。')
    with Image.open(io.BytesIO(payload)) as source:
        if source.format == 'PNG' and payload[24:25] != b'\x08':
            raise ValueError('Prepare an 8-bit PNG working input')
        if source.mode not in ('RGB', 'RGBA'):
            raise ValueError('Prepare an 8-bit RGB or opaque RGBA input')
        image = ImageOps.exif_transpose(source)
        if image.mode == 'RGBA' and image.getchannel('A').getextrema() != (255, 255):
            raise ValueError('Transparent input requires an explicit flattening decision')
        profile = source.info.get('icc_profile')
        image = image.convert('RGB')
        if profile:
            image = ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                              ImageCms.createProfile('sRGB'), outputMode='RGB')
        data = np.array(image, dtype=np.uint8)
    return data, {'size': list(image.size), 'rgb_sha256': digest(data.tobytes()),
                  'source_sha256': checksum,
                  'color': 'converted embedded ICC to sRGB' if profile else 'untagged assumed sRGB',
                  'representation': 'EXIF-oriented RGB uint8 sRGB'}


def write_json(path, value):
    with Path(path).open('x', encoding='utf-8') as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def validate_parameters(values):
    if not isinstance(values, dict):
        raise ValueError('Parameters must be an object')
    for key, value in values.items():
        if key not in CHOICES or value not in CHOICES[key]:
            raise ValueError('Invalid parameter: ' + str(key))


def validate_job_parameters(job):
    params = job['parameters']
    validate_parameters(params)
    if set(params) not in (set(CHOICES), set(CHOICES) - {'background_darkening'}):
        raise ValueError('Job lacks required parameters')
    if params['face_mode'] != 'normal' and params['skin_tone'] != 'original':
        raise ValueError('Strict job must explicitly preserve original face color')


def validate_provider_entry(entry):
    if not isinstance(entry, dict):
        raise ValueError('Provider priority entries must be objects')
    if entry.get('provider') == 'agent-image-tool' and set(entry) == {'provider'}:
        return
    if (entry.get('provider') in ('openai', 'gemini') and set(entry) == {'provider', 'model'}
            and isinstance(entry['model'], str)
            and re.fullmatch(r'[a-zA-Z0-9_.-]+', entry['model'])):
        return
    raise ValueError('Unsupported provider entry; use agent-image-tool, openai or gemini with an explicit model')


def provider_token(entry):
    validate_provider_entry(entry)
    return entry['provider'] + (':' + entry['model'] if 'model' in entry else '')


def select_provider(config_path=None, provider=None, model=None, available=()):
    """Plan only: availability is a caller attestation, never payment permission."""
    config, _, checksum = private_config(config_path)
    verified = set()
    for token in available:
        if not isinstance(token, str):
            raise ValueError('Invalid available provider token')
        if token == 'agent-image-tool':
            entry = {'provider': token}
        elif token.startswith(('openai:', 'gemini:')):
            entry = dict(zip(('provider', 'model'), token.split(':', 1)))
        else:
            raise ValueError('Invalid available provider token')
        verified.add(provider_token(entry))
    if provider not in (None, 'openai', 'gemini', 'agent-image-tool'):
        raise ValueError('Unsupported explicit provider')
    if model is not None:
        if provider == 'agent-image-tool':
            raise ValueError('Native tool model is not configurable by this route')
        provider = provider or 'openai'
    priority = config.get('provider_priority', [{'provider':'agent-image-tool'}])
    if model is not None:
        candidates = [{'provider':provider, 'model':model}]
    elif provider is not None:
        candidates = ([{'provider':'agent-image-tool'}] if provider == 'agent-image-tool'
                      else [e for e in priority if e['provider'] == provider])
    else:
        candidates = priority
    for entry in candidates:
        if provider_token(entry) in verified:
            return {'schema':1, 'selected':dict(entry),
                    'selection_source':'explicit' if provider is not None else 'private-config' if 'provider_priority' in config else 'default',
                    'configuration_sha256':checksum, 'availability_basis':'caller-confirmed capability; not independently probed by this command',
                    'execution_authorized':False, 'network_calls':0}
    raise ValueError('No confirmed available editor matches selection; verify capabilities or explicitly choose a model. No fallback executed')


def private_config(path=None):
    """Read only an explicitly selected external config, never discover private files."""
    selected = path or os.environ.get('CCD_PORTRAIT_CONFIG')
    if not selected:
        return {}, None, None
    selected = Path(selected).expanduser().resolve()
    if selected.is_relative_to(Path(__file__).resolve().parent):
        raise ValueError('Keep private configuration outside the public skill directory')
    payload = selected.read_bytes()
    config = json.loads(payload.decode('utf-8-sig'))
    if (not isinstance(config, dict) or config.get('schema') != 1
            or set(config) - {'schema', 'parameters', 'reference', 'scenes', 'provider_priority'}):
        raise ValueError('Invalid private config schema or unsupported fields')

    if 'provider_priority' in config:
        priority = config['provider_priority']
        if not isinstance(priority, list) or not priority:
            raise ValueError('Provider priority must be a nonempty list')
        tokens = [provider_token(entry) for entry in priority]
        if len(tokens) != len(set(tokens)):
            raise ValueError('Duplicate provider priority entry')

    def validate_section(section):
        if not isinstance(section, dict) or set(section) - {'parameters', 'reference'}:
            raise ValueError('Invalid scene config')
        validate_parameters(section.get('parameters', {}))
        ref = section.get('reference')
        if ref is not None and (not isinstance(ref, str) or not ref.strip()):
            raise ValueError('Reference must be a local filename or null')
    validate_section({k: config[k] for k in ('parameters', 'reference') if k in config})
    scenes = config.get('scenes', {})
    if not isinstance(scenes, dict) or set(scenes) - {'indoor', 'daylight', 'night'}:
        raise ValueError('Invalid configured scene')
    for section in scenes.values():
        validate_section(section)
        if 'scene_mode' in section.get('parameters', {}):
            raise ValueError('Scene sections cannot change their own scene selection')
    return config, selected.parent, digest(payload)


def configured_reference(config, folder, scene):
    section = config.get('scenes', {}).get(scene, {})
    value = section['reference'] if 'reference' in section else config.get('reference')
    if value is None:
        return None
    path = Path(value).expanduser()
    return path if path.is_absolute() else folder / path


def reference_for_job(job, explicit=None, config_path=None):
    """Resolve private paths at use time; jobs retain only hashes and a scene selector."""
    if explicit is not None:
        return explicit
    if not job.get('reference'):
        return None
    binding = job.get('reference_binding')
    if not binding:
        raise ValueError('Supply --reference for this job')
    config, folder, checksum = private_config(config_path)
    if checksum != binding['config_sha256']:
        raise ValueError('Private config changed or is unavailable; supply the frozen --reference')
    path = configured_reference(config, folder, binding['scene'])
    if path is None:
        raise ValueError('The frozen private reference is unavailable')
    return path


def prepare(original, output, updates=None, parent=None, reference=None,
            config_path=None, no_reference=False, blend_profile=None, grain_strength=None, revision_note=None,
            *, expected_source_sha256=None):
    source = canonical(original, expected_sha256=expected_source_sha256)[1]
    updates = updates or {}
    validate_parameters(updates)
    if reference and no_reference:
        raise ValueError('Choose a reference or --no-reference, not both')
    if parent and config_path:
        raise ValueError('A revision inherits its frozen config; override individual parameters instead')
    previous = read_json(parent) if parent else None
    if previous:
        validate_job_parameters(previous)
    if previous and previous['source']['rgb_sha256'] != source['rgb_sha256']:
        raise ValueError('Parameter inheritance requires the same original')
    params = dict(previous['parameters']) if previous else {k: v[0] for k, v in CHOICES.items()}
    provenance = {k: 'inherited' if previous else 'default' for k in params}
    if 'background_darkening' not in params:
        params['background_darkening'] = 'off'
        provenance['background_darkening'] = 'default'
    ref = previous.get('reference') if previous else None
    binding = previous.get('reference_binding') if previous else None
    configuration = previous.get('configuration') if previous else None
    ref_source = 'inherited' if previous and ref else 'none'
    if not previous:
        config, folder, checksum = private_config(config_path)
        for key, value in config.get('parameters', {}).items():
            params[key], provenance[key] = value, 'private_default'
        scene = updates.get('scene_mode', params['scene_mode'])
        for key, value in config.get('scenes', {}).get(scene, {}).get('parameters', {}).items():
            params[key], provenance[key] = value, 'private_scene'
        configuration = {'sha256': checksum, 'scene': scene} if checksum else None
        if not reference and not no_reference:
            configured = configured_reference(config, folder, scene)
            if configured:
                _, ref = canonical(configured)
                binding = {'config_sha256': checksum, 'scene': scene}
                ref_source = 'private_scene' if 'reference' in config.get('scenes', {}).get(scene, {}) else 'private_default'
    for key, value in updates.items():
        params[key] = value
        provenance[key] = 'user'
    # Resolve requested face changes before generating any strict-mode intermediate.
    if params['face_mode'] != 'normal':
        if ('skin_tone' in updates and updates['skin_tone'] != 'original') or (
                previous and previous['parameters']['skin_tone'] != 'original'
                and updates.get('skin_tone') != 'original'):
            raise ValueError('Strict face and requested skin change conflict: choose normal, or explicitly --skin-tone original')
        if params['skin_tone'] != 'original':
            params['skin_tone'], provenance['skin_tone'] = 'original', 'strict_mode'
    if reference:
        _, ref = canonical(reference)
        binding, ref_source = None, 'user'
    if no_reference:
        ref, binding, ref_source = None, None, 'disabled_by_user'
    blend_profile = blend_profile or (previous or {}).get('blend_profile', 'legacy')
    if blend_profile not in ('legacy', 'wide'):
        raise ValueError('Unknown blend profile')
    if grain_strength is None and previous and 'grain' not in updates:
        grain_strength = previous.get('grain_strength')
    if grain_strength is not None:
        validate_grain_strength(grain_strength)
    job = {'grain_strength': grain_strength, 'blend_profile': blend_profile, 'schema': 1, 'source': source, 'reference': ref, 'parameters': params,
           'configuration': configuration, 'reference_binding': binding, 'reference_source': ref_source,
           'provenance': provenance, 'seed': int(source['rgb_sha256'][:16], 16),
           'parent_sha256': digest(Path(parent).read_bytes()) if parent else None,
           'status': 'PREPARED', 'visual_status': 'HUMAN_REVIEW_PENDING'}
    note = revision_note if revision_note is not None else (previous or {}).get('revision_note', '')
    validate_revision_note(note)
    if note:
        job['revision_note'] = note
    write_json(output, job)
    return job


def validate_revision_note(note):
    if not isinstance(note, str) or len(note) > 2000 or any(ord(c) < 32 and c not in '\n\t' for c in note):
        raise ValueError('Revision note must be text up to 2000 characters without control bytes')


def prompt(job):
    validate_job_parameters(job)
    p = job['parameters']
    note = job.get('revision_note', '')
    validate_revision_note(note)
    revision_rule = (' Targeted revision details (subordinate to face lock, content preservation and frozen parameters; do not change unrelated style): ' + json.dumps(note, ensure_ascii=False) + '. ') if note else ''
    softness_rule = (
        'Dreamy optical diffusion: visibly soften fine hair, knit and background microdetail, '
        'lower microcontrast and add a delicate luminous veil near bright skin highlights. '
        'Retain strong frontal flash, small natural eye catchlights and dimensional chin shadows. '
        'Keep facial features, freckles and expression recognizable with gently softened edges. '
        'No global white fog, motion blur, waxy skin or glowing gift-box edges. '
        'Keep the selected skin tone and grain settings; do not add grain in this intermediate. '
        if p['softness'] == 'dreamy' else '')
    flash_rule = ''
    if p['face_mode'] == 'normal' and p['flash_strength'] == 'high':
        flash_rule = ('Make direct on-camera flash unmistakable at phone viewing size: '
                      'frontal face and hands brighter than ambient surroundings, localized nose-bridge '
                      'and cheekbone specular highlights, a defined under-chin shadow, small eye catchlights. '
                      'Do not flatten facial shading, bleach the whole face, or create soft studio beauty lighting. '
                      'In daylight retain visible daylight and foliage; use conspicuous fill flash, not night conversion. '
                      'At night retain warm ambient light pools and readable surroundings. ')
    background_rule = ''
    darkness = p.get('background_darkening', 'off')
    if darkness != 'off':
        degree = {'light': 'slightly', 'medium': 'clearly', 'strong': 'substantially'}[darkness]
        background_rule = ('BACKGROUND DARKENING: make ambient background ' + degree +
            ' darker relative to the subject, as a daylight flash photograph with reduced ambient exposure. '
            'Preserve the actual place, daylight, sky and visible environmental detail; no night conversion, '
            'black backdrop, vignette or cutout halo. This is a qualitative lighting target, not a measured EV adjustment. ')
        if p['face_mode'] == 'normal':
            background_rule += ('Illuminate the whole subject coherently with near-axis fill flash, including face under a hat, '
                'hands and clothing. Lift deep subject shadows but keep gentle shape-defining shading and skin texture; '
                'do not bleach skin or pale clothing. Respect the separate skin tone, flash and softness settings. ')
        else:
            background_rule += ('Protected original facial pixels are immutable: background darkening applies only to '
                'editable surroundings, with no new facial fill, color shift, softness or eye highlights. ')
    texture_rule = ''
    if p['ccd_strength'] == 'strong':
        texture_rule = ('Target an informal early pocket digital-camera snapshot, not a polished modern DSLR portrait. '
                        'Reduce computational HDR microcontrast and clinical pore/hair sharpness; preserve freckles '
                        'and facial structure through soft optical detail. No film scratches, matte lifted blacks, '
                        'global milky fog, orange skin, or decorative glow around metal props. ')
    face_rule = ('Face and hands may use the selected skin tone and face flash. Keep small eye catchlights natural; '
                 'do not sharpen the eyes separately or change gaze.' if p['face_mode'] == 'normal' else
                 'HARD FACE LOCK: all original facial light, color, geometry and expression must stay unchanged. '
                 'Skin tone is original. Flash strength applies only to the environment. No added face or eye highlights.')
    return ('Edit the original portrait. Preserve identity, expression, gaze, pose, hands, '
            'clothing, background and lettering. Optional reference defines style only. '
            'Create early compact digital camera near-axis flash, subtle highlight bloom, '
            'natural skin texture and restrained optical softness. Parameters: ' + json.dumps(p) +
            '. Auto scene: inspect actual image; preserve daylight outdoors, warm indoor ambience, '
            'and readable ambient night lights. Never turn day into night. '
            'Produce a clean lighting intermediate WITHOUT grain or downsampling; local processing '
            'adds these once. Strict modes require identical framing and geometry, '
            'environment lighting only, no new face highlights or skin color changes. '
            + texture_rule + softness_rule + flash_rule + background_rule + revision_rule + face_rule + ' Return one image.')


def load_mask(path, shape):
    with Image.open(path) as image:
        if image.mode != 'L' or image.getexif().get(274, 1) != 1:
            raise ValueError('Mask must be oriented 8-bit grayscale PNG')
        values = np.array(image)
    if values.shape != shape or not np.isin(values, [0, 255]).all():
        raise ValueError('Core mask must match canonical canvas and contain only 0/255')
    core = values == 255
    if not core.any() or core.all():
        raise ValueError('Empty or full-canvas core mask')
    return core


DETECTOR_SCRIPT = r'''
import cv2, json, numpy as np, sys
image = cv2.imdecode(np.fromfile(sys.argv[1], dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
if image is None:
    raise ValueError('Cannot decode canonical input')
detector = cv2.CascadeClassifier(sys.argv[2])
if detector.empty():
    raise ValueError('Cannot load face detector')
minimum = max(24, int(min(image.shape) * 0.03))
boxes = detector.detectMultiScale(image, scaleFactor=1.1, minNeighbors=5,
                                  minSize=(minimum, minimum))
print(json.dumps({'boxes': [list(map(int, b)) for b in boxes], 'opencv': cv2.__version__}))
'''


def detect_faces(data, detector_python, model):
    """Bridge to an explicitly chosen local OpenCV environment; never download models."""
    with tempfile.TemporaryDirectory(prefix='ccd-detector-') as directory:
        canonical_path = Path(directory) / 'canonical.png'
        Image.fromarray(data).save(canonical_path)
        result = subprocess.run([str(detector_python), '-B', '-c', DETECTOR_SCRIPT,
                                 str(canonical_path), str(Path(model).resolve())],
                                capture_output=True, timeout=60)
        if result.returncode:
            raise ValueError('Local detector unavailable or failed; inspect selected environment/model')
        detection = json.loads(result.stdout)
    if not isinstance(detection.get('boxes'), list) or len(detection['boxes']) > 100:
        raise ValueError('Invalid detector result')
    return detection


def draft_core(shape, box):
    """A broad rectangular draft is conservative, but is not anatomical segmentation."""
    height, width = shape
    if len(box) != 4 or any(type(v) is not int for v in box):
        raise ValueError('Invalid face bounds')
    x, y, w, h = box
    if min(x, y) < 0 or min(w, h) <= 0 or x+w > width or y+h > height:
        raise ValueError('Detected face touches unsupported canvas bounds; draw manually')
    left, top = max(0, x-round(.35*w)), max(0, y-round(.65*h))
    right, bottom = min(width, x+w+round(.35*w)), min(height, y+h+round(.30*h))
    core = np.zeros(shape, dtype=bool)
    core[top:bottom, left:right] = True
    if core.mean() >= .9:
        raise ValueError('Draft covers nearly the full image; draw a reviewed region manually')
    return core


def propose_mask(original, output, detector_python, model):
    data, source = canonical(original)
    model_hash = digest(Path(model).read_bytes())
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=False)
    record = {'schema': 1, 'status': 'FAILED', 'source': source, 'model_sha256': model_hash,
              'method': 'OpenCV frontal-face cascade with expanded rectangle',
              'confidence': 'NOT_CALIBRATED', 'anatomical_coverage_verified': False,
              'visual_status': 'HUMAN_REVIEW_PENDING'}
    try:
        detection = detect_faces(data, detector_python, model)
        record.update(detection)
        if len(detection['boxes']) != 1:
            record['status'] = 'MANUAL_MASK_REQUIRED'
            record['reason'] = 'NO_FACE' if not detection['boxes'] else 'MULTIPLE_FACE_CANDIDATES'
            return 2
        core = draft_core(data.shape[:2], detection['boxes'][0])
        mask_path = directory / 'core-proposal.png'
        Image.fromarray(core.astype(np.uint8)*255).save(mask_path)
        overlay = data.copy()
        overlay[core] = np.rint(.65*data[core] + .35*np.array([255, 200, 0])).astype(np.uint8)
        Image.fromarray(overlay).save(directory/'coverage-preview.png', icc_profile=SRGB)
        record.update(status='DRAFT_REQUIRES_REVIEW', protected_pixels=int(core.sum()),
                      mask_sha256=digest(mask_path.read_bytes()))
        return 0
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        record['error_type'] = type(error).__name__
        return 2
    finally:
        write_json(directory/'mask-proposal.json', record)


def weights(core, profile="legacy"):
    if profile == "wide":
        image = Image.fromarray(core.astype(np.uint8) * 255)
        w, h = image.size
        scale = min(1, 256 / max(w, h))
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        small = np.array(image.resize(size, Image.Resampling.BOX)) > 0
        radius = max(2, round(min(w, h) * .08 * scale))
        expanded = Image.fromarray(small.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(radius * 4 + 1))
        blurred = expanded.filter(ImageFilter.GaussianBlur(radius)).resize((w, h), Image.Resampling.BILINEAR)
        return np.maximum(core, np.array(blurred) / 255.)[..., None]
    if profile != "legacy":
        raise ValueError("Unknown blend profile")

    image = Image.fromarray(core.astype(np.uint8) * 255)
    radius = max(1, round(min(core.shape) * 0.012))
    expanded = image.filter(ImageFilter.MaxFilter(radius * 2 + 1))
    blurred = np.array(expanded.filter(ImageFilter.GaussianBlur(radius))) / 255.0
    return np.maximum(core, blurred)[..., None]


def validate_grain_strength(value):
    if type(value) not in (int, float) or not np.isfinite(value) or not 0 <= value <= 1.4:
        raise ValueError('Grain strength must be finite and within 0..1.4')


def grain_delta(base, seed, level):
    strength = {'off': 0, 'light': 0.6, 'medium': 1.0, 'heavy': 1.4}[level] if isinstance(level, str) else level
    validate_grain_strength(strength)
    height, width = base.shape[:2]
    rng = np.random.default_rng(seed)

    def field(edge):
        ratio = min(1, edge / min(height, width))
        small = rng.standard_normal((max(1, round(height * ratio)), max(1, round(width * ratio))))
        layer = Image.fromarray(small.astype(np.float32)).resize((width, height), Image.Resampling.BILINEAR)
        values = np.asarray(layer)
        return (values - values.mean()) / max(float(values.std()), 1e-6)

    luma = field(440) + 0.26 * field(220)
    red, blue = field(150), field(150)
    noise = luma[..., None] + .2 * np.stack((red, -.3 * red - .1 * blue, blue), axis=-1)
    brightness = base @ np.array([.2126, .7152, .0722], dtype=np.float32)
    amplitude = np.interp(brightness, [0, 32, 76, 135, 185, 225, 255], [.5, 1.7, 6, 7, 5.8, 3.8, 1])
    return np.rint(np.clip(noise, -3, 3) * amplitude[..., None] * strength).astype(np.int16)


def compose(original, styled, job, core=None):
    if original.shape != styled.shape:
        raise ValueError('Geometry gate: candidate dimensions differ; redo environment')
    p = job['parameters']
    image = Image.fromarray(styled)
    ratio = {'off': 1, 'light': .8, 'medium': .6, 'strong': .4}[p['low_res_feel']]
    if ratio != 1:
        size = tuple(max(1, round(v * ratio)) for v in image.size)
        image = image.resize(size, Image.Resampling.LANCZOS).resize(image.size, Image.Resampling.BILINEAR)
    scene = np.array(image)
    if p['face_mode'] != 'normal':
        if core is None:
            raise ValueError('Strict mode requires a reviewed core mask')
        alpha = weights(core, job.get("blend_profile", "legacy"))
        base = np.rint(original * alpha + scene * (1 - alpha)).astype(np.uint8)
        assert np.array_equal(base[core], original[core])
    else:
        base = scene
    level = job.get('grain_strength')
    delta = grain_delta(base, job['seed'], p['grain'] if level is None else level)
    if p['face_mode'] == 'pixel-exact':
        delta = np.rint(delta * (1 - alpha)).astype(np.int16)
    return np.clip(base.astype(np.int16) + delta, 0, 255).astype(np.uint8)


def check_output(path, expected, original, core=None):
    with Image.open(path) as image:
        if image.format != 'PNG' or image.mode != 'RGB' or image.getexif().get(274, 1) != 1:
            raise ValueError('Master must be oriented RGB PNG')
        profile = image.info.get('icc_profile')
        if not profile:
            raise ValueError('Unexpected output color profile')
        parsed = ImageCms.ImageCmsProfile(io.BytesIO(profile))
        if ImageCms.getProfileDescription(parsed).strip() != 'sRGB built-in':
            raise ValueError('Output must use the working sRGB profile')
        actual = np.array(image)
        converted = np.array(ImageCms.profileToProfile(image, parsed, ImageCms.createProfile('sRGB'), outputMode='RGB'))
        if not np.array_equal(actual, converted):
            raise ValueError('Output ICC is not pixel-compatible with working sRGB')
    if actual.shape != expected.shape:
        raise ValueError('Wrong output dimensions')
    difference = np.abs(actual.astype(np.int16) - expected.astype(np.int16))
    selection = core if core is not None else np.ones(actual.shape[:2], dtype=bool)
    return {'whole_image_expected_diff_pixels': int(np.any(difference, axis=2).sum()),
            'protected_pixels': int(core.sum()) if core is not None else 0,
            'expected_diff_pixels': int(np.any(difference[selection], axis=1).sum()),
            'max_channel_diff': int(difference[selection].max()),
            'changed_from_original': int(np.any(actual[selection] != original[selection], axis=1).sum())}


def inputs(original, styled, job_path, mask_path):
    job = read_json(job_path)
    validate_job_parameters(job)
    o, metadata = canonical(original)
    if metadata != job['source']:
        raise ValueError('Original changed since prepare')
    g, _ = canonical(styled)
    core = load_mask(mask_path, o.shape[:2]) if mask_path else None
    return job, o, g, core


def capture_time_metadata(path, enabled=False):
    """Explicit opt-in: original capture time only, never GPS/device identity."""
    if not enabled:
        return {}
    with Image.open(path) as image:
        exif = image.getexif()
        nested = exif.get_ifd(34665) if 34665 in exif else {}
        fields = {tag: nested.get(tag, exif.get(tag)) for tag in (36867, 37521, 36881)}
    date = fields[36867]
    if date is None:
        return {}
    if not isinstance(date, str) or not re.fullmatch(r'[0-9]{4}:[0-9]{2}:[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}', date):
        raise ValueError('Invalid original capture time')
    datetime.strptime(date, '%Y:%m:%d %H:%M:%S')
    result = {36867: date}
    subseconds, offset = fields[37521], fields[36881]
    if subseconds is not None:
        if not isinstance(subseconds, str) or not re.fullmatch(r'[0-9]{1,9}', subseconds):
            raise ValueError('Invalid capture-time subseconds')
        result[37521] = subseconds
    if offset is not None:
        if not isinstance(offset, str) or not re.fullmatch(r'[+-](?:[01][0-9]|2[0-3]):[0-5][0-9]', offset):
            raise ValueError('Invalid capture-time offset')
        result[36881] = offset
    return result


def finish(args):
    job, original, styled, core = inputs(args.original, args.styled, args.job, args.mask)
    if job['parameters']['face_mode'] != 'normal' and not args.reviewed:
        raise ValueError('Review alignment and core coverage before --reviewed')
    retained_time = capture_time_metadata(args.original, getattr(args, 'keep_capture_time', False))
    export_exif = Image.Exif()
    if retained_time:
        export_exif[34665] = retained_time
    export_options = {'exif': export_exif.tobytes()} if retained_time else {}
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    record = {'status': 'PROCESSING', 'visual_status': 'HUMAN_REVIEW_PENDING',
              'metadata_policy': {'keep_capture_time': bool(getattr(args, 'keep_capture_time', False)),
                                  'retained_exif_tags': sorted(retained_time),
                                  'gps_and_device_identifiers_removed': True}}
    try:
        result = compose(original, styled, job, core)
        Image.fromarray(original).save(output / 'original.png', icc_profile=SRGB)
        Image.fromarray(styled).save(output / 'intermediate.png', icc_profile=SRGB)
        if core is not None:
            Image.fromarray(core.astype(np.uint8) * 255).save(output / 'core.png')
        master = output / 'master.png'
        Image.fromarray(result).save(master, icc_profile=SRGB, **export_options)
        qa = check_output(master, result, original, core)
        record.update(qa)
        record['status'] = 'TECHNICAL_PASS' if qa['whole_image_expected_diff_pixels'] == 0 else 'FAILED'
        if args.jpeg:
            Image.fromarray(result).save(output / 'share.jpg', quality=95, icc_profile=SRGB, **export_options)
        record.update({'job': job, 'intermediate_sha256': digest(Path(args.styled).read_bytes()),
                       'mask_sha256': digest(Path(args.mask).read_bytes()) if args.mask else None,
                       'png_sha256': digest(master.read_bytes()), 'alignment_reviewed': args.reviewed})
    except Exception as error:
        record['status'] = 'FAILED'
        record['error_type'] = type(error).__name__
        raise
    finally:
        write_json(output / 'qa.json', record)
    print(json.dumps(record, ensure_ascii=False))


class PortraitStudio:
    """Local job editor. Import Tk only when the desktop UI is requested."""

    def __init__(self, root):
        import tkinter as tk

        self.root = root
        self.original = self.preview = self.preview_sha256 = None
        self.options = {}
        self.values = {}
        self.skin = CHOICES['skin_tone'][0]
        bg, panel, ink, muted, gold = '#16181b', '#202327', '#f3f1eb', '#b7babc', '#ffbd6d'
        root.title('CCD Portrait   /   人像工作室')
        root.configure(bg=bg)
        root.geometry('944x646')
        root.minsize(804, 566)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        def label(parent, text, color=ink, size=13, bold=False):
            return tk.Label(parent, text=text, anchor='w', bg=parent['bg'], fg=color,
                            font=('Microsoft YaHei UI', -size, 'bold' if bold else 'normal'), bd=0)

        def button(parent, text, command, primary=False):
            return tk.Button(parent, text=text, command=command, relief='flat', bd=0,
                             highlightthickness=1, highlightbackground=parent['bg'],
                             highlightcolor=gold, cursor='hand2', padx=12, pady=7,
                             font=('Microsoft YaHei UI', -13, 'bold' if primary else 'normal'),
                             bg=gold if primary else '#32363b', fg=bg if primary else ink,
                             activebackground='#ffce91' if primary else '#45494f',
                             activeforeground=bg if primary else ink)

        bar = tk.Frame(root, bg=bg)
        bar.grid(row=0, column=0, columnspan=2, sticky='ew', padx=24, pady=16)
        label(bar, 'CCD', gold, 23, True).pack(side='left')
        label(bar, '  Portrait', ink, 21, True).pack(side='left')
        label(bar, '    /    人像工作室', muted).pack(side='left')
        button(bar, '＋  选择原图', self.choose).pack(side='right')

        view = tk.Frame(root, bg='#101113')
        view.grid(row=1, column=0, sticky='nsew', padx=(24, 8))
        view.columnconfigure(0, weight=1)
        view.rowconfigure(1, weight=1)
        self.caption = label(view, '', gold, 12, True)
        self.caption.grid(row=0, sticky='ew', padx=16, pady=12)
        self.canvas = tk.Canvas(view, width=1, height=1, bg=view['bg'], highlightthickness=0)
        self.canvas.grid(row=1, sticky='nsew')
        self.canvas.bind('<Configure>', self.draw)
        self.meta = label(view, '', muted, 12)
        self.meta.grid(row=2, sticky='ew', padx=16, pady=12)

        controls = tk.Frame(root, bg=panel, padx=18, pady=12)
        controls.grid(row=1, column=1, sticky='ns', padx=(8, 24))
        label(controls, '影像参数', size=17, bold=True).grid(row=0, column=0, sticky='w')
        button(controls, '重置参数', self.reset).grid(row=0, column=1, sticky='e')
        rows = [
            ('scene_mode', '场景', ('自动', '室内', '日光', '夜景')),
            ('face_mode', '面部', ('常规', '仅加颗粒', '保留原像素')),
            ('skin_tone', '肤色', ('自然', '原肤色', '提亮')),
            ('ccd_strength', 'CCD 强度', ('中', '弱', '强')),
            ('flash_strength', '闪光灯', ('中', '低', '高')),
            ('grain', '颗粒', ('轻', '关', '中', '重')),
            ('softness', '柔光', ('轻', '中', '强', '梦幻')),
            ('low_res_feel', '低像素感', ('关', '轻', '中', '强')),
            ('background_darkening', '背景压暗', ('关', '轻', '中', '强')),
        ]
        for row, (key, title, names) in enumerate(rows, 1):
            controls.rowconfigure(row, weight=1)
            label(controls, title, muted).grid(row=row, column=0, sticky='w', padx=(0, 14))
            strip = tk.Frame(controls, bg=panel, width=306, height=32)
            strip.grid(row=row, column=1)
            strip.grid_propagate(False)
            strip.rowconfigure(0, weight=1)
            self.options[key] = {}
            for col, (value, name) in enumerate(zip(CHOICES[key], names, strict=True)):
                strip.columnconfigure(col, weight=1, uniform='choice')
                item = button(strip, name, lambda k=key, v=value: self.select(k, v))
                item.configure(padx=0, pady=0, disabledforeground='#87898c')
                item.grid(row=0, column=col, sticky='nsew', padx=1)
                self.options[key][value] = item

        footer = tk.Frame(root, bg=bg)
        footer.grid(row=2, columnspan=2, sticky='ew', padx=24, pady=16)
        self.export_button = button(footer, '导出任务  →', self.export, True)
        self.export_button.pack(side='right')
        self.status = label(footer, '', muted)
        self.status.pack(side='left')
        self.reset()
        self.load(Path(__file__).parent / 'assets' / 'daylight-source.png', example=True)
        root.bind('<Control-o>', lambda _: self.choose())
        root.bind('<Control-s>', lambda _: self.export())

    def reset(self):
        self.values = {key: choices[0] for key, choices in CHOICES.items()}
        self.skin = self.values['skin_tone']
        self.select('face_mode', 'normal')

    def select(self, key, value):
        self.values[key] = value
        strict = self.values['face_mode'] != 'normal'
        if key == 'skin_tone' and not strict:
            self.skin = value
        self.values['skin_tone'] = 'original' if strict else self.skin
        for field, buttons in self.options.items():
            for choice, button in buttons.items():
                active = choice == self.values[field]
                locked = field == 'skin_tone' and strict and not active
                button.configure(bg='#ffbd6d' if active else '#30343a',
                                 fg='#16181b' if active else '#f3f1eb',
                                 state='disabled' if locked else 'normal')
        self.status.configure(text=('保脸模式已锁定原肤色   ·   ' if strict else '') +
                              '只保存本地 JSON 任务，不上传、不出图')

    def choose(self):
        from tkinter import filedialog
        selected = filedialog.askopenfilename(parent=self.root, title='选择原图',
                                              filetypes=[('照片', '*.png *.jpg *.jpeg *.webp *.tif *.tiff')])
        if selected:
            self.load(Path(selected))

    def clear_source(self):
        self.original = self.preview = self.preview_sha256 = self.photo = None
        self.canvas.delete('all')
        self.caption.configure(text='请选择一张原图')
        self.meta.configure(text='')
        self.export_button.configure(state='disabled')
        self.status.configure(text='重新选择原图后可导出，当前参数已保留')

    def load(self, path, example=False):
        from tkinter import messagebox
        try:
            data, info = canonical(path)
        except (OSError, ValueError, ImageCms.PyCMSError, Image.DecompressionBombError) as error:
            self.clear_source()
            if not example:
                messagebox.showerror('无法打开照片', str(error), parent=self.root)
            return
        self.original = None if example else path
        self.preview_sha256 = None if example else info['source_sha256']
        self.preview = Image.fromarray(data)
        self.preview.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
        self.caption.configure(text='示例原图   /   选择照片后即可导出' if example else '原图预览   /   未应用效果')
        name = path.name if len(path.name) <= 24 else path.stem[:15] + '…' + path.suffix
        self.meta.configure(text=f"{name}     {info['size'][0]} × {info['size'][1]}")
        self.export_button.configure(state='disabled' if example else 'normal')
        self.select('face_mode', self.values['face_mode'])
        self.draw()

    def draw(self, event=None):
        from PIL import ImageTk
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.preview is None or min(w, h) < 32:
            return
        image = ImageOps.contain(self.preview, (w - 24, h), Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(image, master=self.root)
        self.canvas.delete('all')
        self.canvas.create_image(w // 2, h // 2, image=self.photo)

    def export(self):
        from tkinter import filedialog, messagebox
        if not self.original:
            return
        target = filedialog.asksaveasfilename(parent=self.root, title='保存为新任务',
                                              initialfile=self.original.stem + '.ccd.json',
                                              defaultextension='.json', filetypes=[('JSON', '*.json')],
                                              confirmoverwrite=False)
        if not target:
            return
        try:
            prepare(self.original, target, self.values.copy(), no_reference=True,
                    expected_source_sha256=self.preview_sha256)
        except SourceChanged as error:
            self.clear_source()
            messagebox.showwarning('请重新确认原图', str(error), parent=self.root)
        except FileExistsError:
            messagebox.showwarning('文件已存在', '请换一个文件名，已有文件不会被覆盖。', parent=self.root)
        except (OSError, ValueError, ImageCms.PyCMSError, Image.DecompressionBombError) as error:
            messagebox.showerror('无法导出任务', str(error), parent=self.root)
        else:
            self.status.configure(text='任务已保存   /   ' + Path(target).name[:42])


def studio():
    import tkinter as tk
    root = tk.Tk()
    PortraitStudio(root)
    root.mainloop()
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('studio', help='Open the local portrait job editor')
    prep = commands.add_parser('prepare')
    prep.add_argument('original')
    prep.add_argument('job')
    prep.add_argument('--parent')
    prep.add_argument('--revision-note', help='Targeted correction; inherits with parent, empty text clears it')
    prep.add_argument('--blend-profile', choices=('legacy', 'wide'))
    prep.add_argument('--grain-strength', type=float, help='Explicit local grain 0..1.4; overrides named grain')
    prep.add_argument('--config')
    ref_group = prep.add_mutually_exclusive_group()
    ref_group.add_argument('--reference')
    ref_group.add_argument('--no-reference', action='store_true')
    for key, choices in CHOICES.items():
        prep.add_argument('--' + key.replace('_', '-'), choices=choices)
    complete = commands.add_parser('finish')
    for name in ('original', 'styled', 'job', 'output'):
        complete.add_argument(name)
    complete.add_argument('--mask')
    complete.add_argument('--reviewed', action='store_true')
    complete.add_argument('--jpeg', action='store_true')
    complete.add_argument('--keep-capture-time', action='store_true', help='Retain only original EXIF capture date, subseconds and offset; default strips EXIF')
    verify = commands.add_parser('verify')
    for name in ('original', 'styled', 'job', 'master'):
        verify.add_argument(name)
    verify.add_argument('--mask')
    proposal = commands.add_parser('propose-mask')
    proposal.add_argument('original')
    proposal.add_argument('output')
    proposal.add_argument('--detector-python', default=sys.executable)
    proposal.add_argument('--model', required=True, help='Existing local OpenCV frontal-face cascade XML')
    route = commands.add_parser('route', help='Select only from caller-confirmed available editors; no network calls')
    route.add_argument('--config')
    route.add_argument('--provider', choices=('agent-image-tool','openai','gemini'))
    route.add_argument('--model')
    route.add_argument('--available', action='append', default=[], help='Confirmed capability: agent-image-tool, openai:MODEL or gemini:MODEL; repeat as needed')
    args = parser.parse_args()
    try:
        if args.command == 'studio':
            return studio()
        if args.command == 'route':
            print(json.dumps(select_provider(args.config, args.provider, args.model, args.available)))
        elif args.command == 'prepare':
            updates = {k: getattr(args, k) for k in CHOICES if getattr(args, k) is not None}
            print(prompt(prepare(args.original, args.job, updates, args.parent, args.reference,
                                 args.config, args.no_reference, args.blend_profile, args.grain_strength, args.revision_note)))
        elif args.command == 'finish':
            finish(args)
        elif args.command == 'propose-mask':
            return propose_mask(args.original, args.output, args.detector_python, args.model)
        else:
            job, original, styled, core = inputs(args.original, args.styled, args.job, args.mask)
            qa = check_output(args.master, compose(original, styled, job, core), original, core)
            print(json.dumps(qa))
            return int(qa['whole_image_expected_diff_pixels'] != 0)
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
