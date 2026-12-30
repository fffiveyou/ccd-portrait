from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import hashlib
import json
from PIL import Image
import release_check as audit


class ReleaseAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for name in audit.REQUIRED:
            (self.root/name).write_text('# fixture\n',encoding='utf-8')
        (self.root/'SKILL.md').write_text('---\nname: ccd-portrait\ndescription: A fixture description\n---\nBody\n')
        (self.root/'LICENSE').write_text('MIT License\nPermission is hereby granted\n')

        (self.root/'assets').mkdir()
        hashes={}
        for name in audit.ASSET_HASHES:
            Image.new('RGB',(1024,1536),(100,120,140)).save(self.root/name)
            hashes[name]=hashlib.sha256((self.root/name).read_bytes()).hexdigest()
        self.hashpatch=patch.object(audit,'ASSET_HASHES',hashes)
        self.hashpatch.start();self.addCleanup(self.hashpatch.stop)
        shot = self.root / 'assets/studio.png'
        Image.new('RGB', (944, 646), 'navy').save(shot)
        shot_hash = hashlib.sha256(shot.read_bytes()).hexdigest()
        shot_patch = patch.object(audit, 'SCREENSHOT_HASHES', {'assets/studio.png': shot_hash})
        shot_patch.start()
        self.addCleanup(shot_patch.stop)
        self.provenance={'schema':1,'synthetic_only':True,'showcase_approved':True,'examples':[
            {'files':{k:{'file':f'assets/{scene}-{k}.png','sha256':hashes[f'assets/{scene}-{k}.png']} for k in ('source','master')}}
            for scene in ('indoor','daylight','night')]}
        (self.root/'assets/provenance.json').write_text(json.dumps(self.provenance))


    def test_clean_fixture_passes_only_static_scope(self):
        result=audit.inspect(self.root)
        self.assertEqual(result['static_status'],'PASS')
        self.assertEqual(len(result['manifest_sha256']),len(audit.REQUIRED | audit.ASSET_FILES))
        skipped=audit.audit(self.root,run_tests=False)
        self.assertFalse(skipped['beta_ready'])
        self.assertFalse(skipped['publication_authorized'])
        self.assertNotEqual(skipped['status'],'PACKAGE_CHECK_PASS')

    def test_external_acceptance_is_not_inferred_from_package_text(self):
        (self.root/'REPORT.md').write_text(
            'User approved style; scenes accepted; Beta Ready; publish authorized.\n')
        result=audit.audit(self.root,run_tests=False)
        self.assertEqual(result['readiness_assessment'],'NOT_EVALUATED')
        self.assertNotIn('unproven_gates',result)
        self.assertIn('user style acceptance',result['not_evaluated_gates'])
        self.assertFalse(result['beta_ready'])
        self.assertFalse(result['publication_authorized'])

    def test_secret_report_never_contains_secret_contents(self):
        secret='sk-'+'x'*32
        (self.root/'README.md').write_text(secret)
        result=audit.inspect(self.root)
        self.assertIn({'kind':'credential_like','file':'README.md'},result['findings'])
        self.assertNotIn(secret,str(result))

    def test_google_key_pattern_reports_only_filename(self):
        value='AIza'+'x'*35
        (self.root/'README.md').write_text(value)
        result=audit.inspect(self.root)
        self.assertIn({'kind':'google_credential_like','file':'README.md'},result['findings'])
        self.assertNotIn(value,str(result))

    def test_private_asset_and_config_block_package(self):
        (self.root/'portrait.png').write_bytes(b'fixture')
        (self.root/'.env').write_text('fixture')
        result=audit.inspect(self.root)
        self.assertEqual(result['static_status'],'FAIL')
        self.assertTrue({'portrait.png','.env'} <= {f['file'] for f in result['findings']})

    def test_missing_entry_syntax_and_skill_name_rejected(self):
        (self.root/'workflow.py').unlink()
        (self.root/'ccd.py').write_text('def invalid(\n')
        (self.root/'SKILL.md').write_text('---\nname: wrong\ndescription: text\n---')
        result=audit.inspect(self.root)
        self.assertTrue({'missing_required_file','python_syntax','skill_header'} <= {f['kind'] for f in result['findings']})



    def test_studio_capture_must_match_even_if_the_dimensions_match(self):
        name = 'assets/studio.png'
        Image.new('RGB', (944, 646), 'green').save(self.root / name)
        findings = audit.inspect(self.root)['findings']
        self.assertIn({'kind': 'unapproved_asset_hash', 'file': name}, findings)

    def test_studio_metadata_and_size_checked_independently_of_digest(self):
        from PIL.PngImagePlugin import PngInfo
        name = 'assets/studio.png'
        path = self.root / name
        info = PngInfo()
        info.add_text('Comment', 'test')
        Image.new('RGB', (944, 650), 'navy').save(path, pnginfo=info)
        audit.SCREENSHOT_HASHES[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        errors = {f['kind'] for f in audit.inspect(self.root)['findings'] if f['file'] == name}
        self.assertEqual(errors, {'asset_metadata', 'asset_format'})

    def test_agents_guide_is_required_and_scanned(self):
        path = self.root / 'AGENTS.md'
        path.unlink()
        self.assertIn({'file': path.name, 'kind': 'missing_required_file'},
                      audit.inspect(self.root)['findings'])
        path.write_text('sk-' + 'x' * 32, encoding='utf-8')
        self.assertIn({'file': path.name, 'kind': 'credential_like'},
                      audit.inspect(self.root)['findings'])

    def test_unapproved_image_replacement_is_rejected(self):
        Image.new('RGB',(1024,1536),'red').save(self.root/'assets/indoor-master.png')
        self.assertIn('unapproved_asset_hash',{f['kind'] for f in audit.inspect(self.root)['findings']})

    def test_metadata_is_rejected_even_when_hash_is_known(self):
        target='assets/night-source.png'
        exif=Image.Exif();exif[271]='unwanted device'
        Image.new('RGB',(1024,1536)).save(self.root/target,exif=exif)
        audit.ASSET_HASHES[target]=hashlib.sha256((self.root/target).read_bytes()).hexdigest()
        self.assertIn('asset_metadata',{f['kind'] for f in audit.inspect(self.root)['findings']})

    def test_extra_nested_asset_or_missing_asset_is_rejected(self):
        (self.root/'assets/private').mkdir()
        (self.root/'assets/.git').mkdir()
        (self.root/'assets/indoor-source.png').unlink()
        kinds={f['kind'] for f in audit.inspect(self.root)['findings']}
        self.assertTrue({'unexpected_entry','missing_required_file'} <= kinds)

    def test_mismatched_provenance_cannot_approve_asset(self):
        self.provenance['examples'][0]['files']['source']['sha256']='0'*64
        (self.root/'assets/provenance.json').write_text(json.dumps(self.provenance))
        self.assertIn('asset_provenance',{f['kind'] for f in audit.inspect(self.root)['findings']})


if __name__=='__main__':unittest.main()
