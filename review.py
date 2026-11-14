"""Shared local delivery gate. Visual findings are reviewer assertions, not machine vision."""
import argparse
from pathlib import Path
import ccd

CHECKS = ('identity_expression', 'hands_and_occlusions', 'background_and_text',
          'skin_and_flash', 'grain_softness', 'boundaries_and_seams')


def assess(original, styled, job_path, master, visual_path, output, mask=None):
    job, o, g, core = ccd.inputs(original, styled, job_path, mask)
    visual = ccd.read_json(visual_path)
    source_hash = ccd.digest(Path(original).read_bytes())
    master_hash = ccd.digest(Path(master).read_bytes())
    if visual.get('schema') != 1:
        raise ValueError('Visual review schema must be 1')
    if visual.get('original_sha256') != source_hash or visual.get('master_sha256') != master_hash:
        raise ValueError('Visual review must identify these exact original and master files')
    if not isinstance(visual.get('reviewer'), str) or not visual['reviewer'].strip():
        raise ValueError('Name the human or agent reviewer')
    if visual.get('scales') != ['360px', 'native']:
        raise ValueError('Both 360px and native-scale visual inspection are required')
    checks = visual.get('checks')
    if not isinstance(checks, dict) or set(checks) != set(CHECKS):
        raise ValueError('All six visual checks are required')
    for value in checks.values():
        if (not isinstance(value, dict) or set(value) != {'status', 'observation'}
                or value['status'] not in ('pass', 'fail', 'uncertain')
                or not isinstance(value['observation'], str) or not value['observation'].strip()):
            raise ValueError('Each visual check needs pass/fail/uncertain and an observation')
    if job['parameters']['face_mode'] != 'normal':
        if (core is None or visual.get('mask_sha256') != ccd.digest(Path(mask).read_bytes())
                or visual.get('mask_reviewed') is not True):
            raise ValueError('Strict mode requires review bound to the actual mask')
    expected = ccd.compose(o, g, job, core)
    numeric = ccd.check_output(master, expected, o, core)
    passed = numeric['whole_image_expected_diff_pixels'] == 0 and all(
        item['status'] == 'pass' for item in checks.values())
    record = {'schema': 1, 'status': 'DELIVERY_PASS' if passed else 'NOT_ACCEPTED',
              'numeric': numeric, 'visual': visual,
              'visual_evidence_kind': 'reviewer_assertion_not_automated_detection',
              'original_sha256': source_hash, 'master_sha256': master_hash,
              'styled_sha256': ccd.digest(Path(styled).read_bytes()),
              'job_sha256': ccd.digest(Path(job_path).read_bytes()),
              'release_authorization': False}
    ccd.write_json(output, record)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('original', 'styled', 'job', 'master', 'visual', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--mask', type=Path)
    args = parser.parse_args(argv)
    try:
        record = assess(args.original, args.styled, args.job, args.master,
                        args.visual, args.output, args.mask)
        print(record['status'])
        return 0 if record['status'] == 'DELIVERY_PASS' else 2
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
