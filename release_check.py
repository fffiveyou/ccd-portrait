"""Read-only package audit; does not grant visual acceptance or publication permission."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image


REQUIRED = {'AGENTS.md', 'SKILL.md', 'README.md', 'README.zh-CN.md', 'LICENSE', '.gitignore',
            'requirements.txt', 'ccd.py', 'openai_edit.py', 'review.py', 'workflow.py',
            'test_ccd.py', 'test_review.py', 'test_budget_policy.py', 'test_workflow.py',
            'release_check.py', 'test_release_check.py', 'REPORT.md', 'EXECUTION.md', 'gemini_edit.py',
            'image_api.py', 'test_portability.py', 'llms.txt'}
ASSET_HASHES = {'assets/indoor-source.png': '7125c23896a739aaf356c5adc3a40a6fcedfeae76c1c5993681d78556d85bb2c', 'assets/indoor-master.png': '781e608806a05688b842562ff63f6c6019fdf920f183a846318812d3dfd0afb3', 'assets/daylight-source.png': '6f8a13a8a50fca1a235a0755b1d8ef2821e083940e8bd2bdef88192f5a10e331', 'assets/daylight-master.png': '9375e81aa05e1a9fcc8e93a7ecfdaafb39dd3979f0cb1efd5311edfa94ec2ec6', 'assets/night-source.png': '30935f4b9f72f1fa7644efca7fed1431e95855a27b140b4039464fc70525d434', 'assets/night-master.png': 'afc400a82703c92fafaece5c1c450dd6b058f7ded11d86bdc8dd2ad0e510dc2a'}
# Documentation is checked separately from the six portraits bound by provenance.json.
SCREENSHOT_HASHES = {
    'assets/studio.png': '50a80033ba810c62ae22906315e3f333af15f61cd992214100183f8b8d646bc0',
}
ASSET_FILES = set(ASSET_HASHES) | set(SCREENSHOT_HASHES) | {"assets/provenance.json"}

PATTERNS = {
    'google_credential_like': re.compile(r'AIza[0-9A-Za-z_-]{35}'),
    'credential_like': re.compile(r'sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}'),
    'private_windows_path': re.compile(r'[A-Za-z]:[\\/](?:Users|BaiduSyncdisk)[\\/]', re.I),
}


def inspect(root):
    root = Path(root).resolve()
    findings, manifest = [], {}
    entries = []
    for item in sorted(root.iterdir()):
        if item.name == 'assets' and item.is_dir() and not item.is_symlink() and not (item.stat(follow_symlinks=False).st_file_attributes & 0x400 if hasattr(item.stat(follow_symlinks=False), 'st_file_attributes') else False):
            entries.extend(sorted(item.iterdir()))
        else:
            entries.append(item)
    for item in entries:
        name = item.relative_to(root).as_posix()
        # Git metadata/history requires a separate audit; never claim it was scanned.
        if name == '.git':
            continue
        if item.is_symlink() or not item.is_file() or name not in REQUIRED | ASSET_FILES:
            findings.append({'kind':'unexpected_entry', 'file':name})
            continue
        if item.stat().st_size > 5_000_000:
            findings.append({'kind':'oversized_file', 'file':name})
            continue
        raw = item.read_bytes()
        manifest[name] = hashlib.sha256(raw).hexdigest()
        if name in ASSET_HASHES or name in SCREENSHOT_HASHES:
            screenshot = name in SCREENSHOT_HASHES
            hashes = SCREENSHOT_HASHES if screenshot else ASSET_HASHES
            expected_size = (944, 646) if screenshot else (1024, 1536)
            allowed_metadata = set() if screenshot else {'icc_profile'}
            if manifest[name] != hashes[name]:
                findings.append({'kind':'unapproved_asset_hash', 'file':name})
            try:
                with Image.open(item) as im:
                    im.load()
                    if im.format != 'PNG' or im.mode != 'RGB' or im.size != expected_size:
                        findings.append({'kind':'asset_format', 'file':name})
                    if im.getexif() or set(im.info) - allowed_metadata:
                        findings.append({'kind':'asset_metadata', 'file':name})
            except (OSError, ValueError):
                findings.append({'kind':'invalid_image', 'file':name})
            continue
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            findings.append({'kind':'non_utf8_file', 'file':name})
            continue
        for label, pattern in PATTERNS.items():
            if pattern.search(text):
                # Never include matched credential contents in reports.
                findings.append({'kind':label, 'file':name})
        if item.suffix == '.py':
            try:
                compile(text, item.name, 'exec')
            except SyntaxError:
                findings.append({'kind':'python_syntax', 'file':name})
    for missing in sorted((REQUIRED | ASSET_FILES) - manifest.keys()):
        findings.append({'kind':'missing_required_file', 'file':missing})
    if 'assets/provenance.json' in manifest:
        try:
            evidence = json.loads((root/'assets/provenance.json').read_text(encoding='utf-8'))
            bound = {value['file']:value['sha256'] for row in evidence['examples'] for value in row['files'].values()}
            if evidence.get('schema') != 1 or evidence.get('synthetic_only') is not True or evidence.get('showcase_approved') is not True or len(evidence['examples']) != 3 or bound != ASSET_HASHES:
                raise ValueError('provenance mismatch')
        except (ValueError, KeyError, TypeError, AttributeError):
            findings.append({'kind':'asset_provenance', 'file':'assets/provenance.json'})
    if 'SKILL.md' in manifest:
        text = (root/'SKILL.md').read_text(encoding='utf-8-sig')
        parts = text.split('---', 2)
        # Deliberately a bounded check of this package's plain frontmatter, not a YAML parser.
        if len(parts) != 3 or parts[0].strip() or not re.search(r'^name: ccd-portrait\s*$', parts[1], re.M) or not re.search(r'^description: \S.+$', parts[1], re.M):
            findings.append({'kind':'skill_header', 'file':'SKILL.md'})
    if 'LICENSE' in manifest:
        license_text = (root/'LICENSE').read_text(encoding='utf-8')
        if not license_text.startswith('MIT License') or 'Permission is hereby granted' not in license_text:
            findings.append({'kind':'license_header', 'file':'LICENSE'})
    return dict(static_status='PASS' if not findings else 'FAIL', findings=findings,
                manifest_sha256=manifest,
                scope='Allowlisted UTF-8 files, exact approved portrait and Studio screenshot hashes, sizes and metadata, and basic Skill/MIT headers. Provenance is a recorded assertion, not legal verification. Git history and secret-pattern coverage are not exhaustive.')


def audit(root, run_tests=True):
    root = Path(root).resolve()
    result = inspect(root)
    result['environment'] = {'python':sys.version.split()[0]}
    for name in ('Pillow', 'numpy'):
        try:
            result['environment'][name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            result['environment'][name] = 'MISSING'
            result['findings'].append({'kind':'missing_dependency', 'file':name})
            result['static_status'] = 'FAIL'
    result['tests'] = {'status':'NOT_RUN'}
    if run_tests and result['static_status'] == 'PASS':
        completed = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover',
                                    '-s', str(root), '-p', 'test_*.py', '-q'],
                                   cwd=root, capture_output=True, text=True, timeout=180)
        result['tests'] = {'status':'PASS' if completed.returncode == 0 else 'FAIL',
                           'exit_code':completed.returncode,
                           'stdout':completed.stdout, 'stderr':completed.stderr}
    result['status'] = ('PACKAGE_CHECK_PASS' if result['static_status']=='PASS' and
                        result['tests']['status']=='PASS' else 'PACKAGE_CHECK_INCOMPLETE_OR_FAILED')
    result['beta_ready'] = False
    result['publication_authorized'] = False
    # Package checks do not read private reviews or user approvals.
    result['readiness_assessment'] = 'NOT_EVALUATED'
    result['not_evaluated_gates'] = ['installed natural-language invocation',
        'cross-scene visual and identity acceptance', 'user style acceptance',
        'authorized real-photo coverage testing', 'final release approval']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--root', type=Path, default=Path(__file__).parent)
    parser.add_argument('--skip-tests', action='store_true')
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(args.root.resolve()):
        parser.error('Keep the audit result outside the public package')
    if args.output.exists():
        parser.error('Refuse to overwrite prior audit evidence')
    try:
        result = audit(args.root, not args.skip_tests)
        with args.output.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        print(result['status'])
        return 0 if result['status']=='PACKAGE_CHECK_PASS' else 2
    except (OSError, subprocess.TimeoutExpired) as error:
        parser.error(type(error).__name__ + ': audit did not complete')


if __name__ == '__main__':
    raise SystemExit(main())
