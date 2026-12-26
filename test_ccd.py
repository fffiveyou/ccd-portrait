import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageCms
import ccd
import openai_edit


class PipelineTests(unittest.TestCase):
    def test_background_defaults_inheritance_reset_and_legacy_prompt(self):
        job=ccd.prepare(self.original,self.jobpath,{'background_darkening':'medium'})
        self.assertIn('BACKGROUND DARKENING',ccd.prompt(job))
        child=ccd.prepare(self.original,self.root/'child.json',parent=self.jobpath)
        self.assertEqual(child['parameters']['background_darkening'],'medium')
        reset=ccd.prepare(self.original,self.root/'reset.json',{'background_darkening':'off'},parent=self.jobpath)
        self.assertNotIn('BACKGROUND DARKENING',ccd.prompt(reset))
        del reset['parameters']['background_darkening']
        ccd.validate_job_parameters(reset)
        ccd.write_json(self.root/'legacy.json',reset)
        legacy_prompt=ccd.prompt(reset)
        # Missing new key does not mutate an old frozen job.
        self.assertNotIn('background_darkening',reset['parameters'])
        migrated=ccd.prepare(self.original,self.root/'migrated.json',parent=self.root/'legacy.json')
        self.assertEqual(migrated['parameters']['background_darkening'],'off')
        self.assertEqual(migrated['provenance']['background_darkening'],'default')
        self.assertEqual(ccd.prompt(reset),legacy_prompt)
        for key in ['grain','scene_mode']:
            broken=json.loads(json.dumps(reset));del broken['parameters'][key]
            with self.assertRaises(ValueError):ccd.validate_job_parameters(broken)
        with self.assertRaises(ValueError):ccd.validate_parameters({'background_darkening':'invalid'})

    def test_background_strict_locks_and_config(self):
        for mode in ['face-grain','pixel-exact']:
            job=ccd.prepare(self.original,self.root/(mode+'.json'),{'face_mode':mode,'background_darkening':'strong'})
            text=ccd.prompt(job)
            self.assertIn('HARD FACE LOCK',text)
            self.assertIn('no new facial fill',text)
            self.assertNotIn('Illuminate the whole subject',text)
        path=self.root/'bgconfig.json'
        ccd.write_json(path,{'schema':1,'parameters':{'background_darkening':'light'}})
        job=ccd.prepare(self.original,self.jobpath,config_path=path)
        self.assertEqual(job['parameters']['background_darkening'],'light')

    def test_provider_priority_order_override_and_capability_gate(self):
        config=self.root/'routes.json'
        ccd.write_json(config,{'schema':1,'provider_priority':[
            {'provider':'agent-image-tool'}, {'provider':'openai','model':'image-test'}]})
        available=['agent-image-tool','openai:image-test']
        first=ccd.select_provider(config,available=available)
        self.assertEqual(first['selected'],{'provider':'agent-image-tool'})
        self.assertFalse(first['execution_authorized'])
        self.assertEqual(first['network_calls'],0)
        explicit=ccd.select_provider(config,provider='openai',available=available)
        self.assertEqual(explicit['selected'],{'provider':'openai','model':'image-test'})
        fallback=ccd.select_provider(config,available=['openai:image-test'])
        self.assertEqual(fallback['selected'],explicit['selected'])
        with self.assertRaises(ValueError):ccd.select_provider(config,provider='agent-image-tool',available=['openai:image-test'])
        with self.assertRaises(ValueError):ccd.select_provider(config,available=[])
        with self.assertRaises(ValueError):ccd.select_provider(config,model='unverified',available=available)
        override=ccd.select_provider(config,model='other-model',available=['openai:other-model'])
        self.assertEqual(override['selected']['model'],'other-model')

    def test_provider_config_rejects_keys_duplicates_unknown_and_bad_models(self):
        for i,priority in enumerate([[],[{'provider':'unknown'}],[{'provider':'openai'}],
            [{'provider':'openai','model':'bad model'}],[{'provider':'agent-image-tool','api_key':'secret'}],
            [{'provider':'agent-image-tool'},{'provider':'agent-image-tool'}]]):
            path=self.root/('bad-route'+str(i)+'.json')
            ccd.write_json(path,{'schema':1,'provider_priority':priority})
            with self.assertRaises(ValueError):ccd.private_config(path)

    def test_provider_route_cli_and_environment_config(self):
        from unittest.mock import patch
        import os
        path=self.root/'route-env.json';ccd.write_json(path,{'schema':1,'provider_priority':[{'provider':'openai','model':'configured-model'}]})
        with patch.dict(os.environ,{'CCD_PORTRAIT_CONFIG':str(path)}):
            result=subprocess.run([sys.executable,'-B',str(Path(ccd.__file__)),'route','--available','openai:configured-model'],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        out=json.loads(result.stdout);self.assertEqual(out['selected']['model'],'configured-model')
        self.assertFalse(out['execution_authorized'])

    def test_capture_time_opt_in_excludes_sensitive_exif_and_keeps_pixels(self):
        from contextlib import redirect_stdout
        exif=Image.Exif()
        exif[271]='PrivateCamera'; exif[272]='PrivateModel'
        exif[34853]={1:'N',2:(1.0,2.0,3.0)}
        exif[34665]={36867:'2026:11:13 10:20:30',37521:'123',36881:'+08:00',42033:'PRIVATE-SERIAL'}
        Image.fromarray(self.o).save(self.original,exif=exif)
        ccd.prepare(self.original,self.jobpath,{'face_mode':'pixel-exact'})
        outputs=[]
        for enabled in (False,True):
            out=self.root/('meta-'+str(enabled))
            args=SimpleNamespace(original=self.original,styled=self.styled,job=self.jobpath,
                mask=self.mask,reviewed=True,jpeg=True,output=out,keep_capture_time=enabled)
            with redirect_stdout(io.StringIO()):ccd.finish(args)
            outputs.append(out)
            for name in ['master.png','share.jpg']:
                with Image.open(out/name) as image:
                    e=image.getexif()
                    self.assertEqual(set(e),{34665} if enabled else set())
                    if enabled:
                        self.assertEqual(e.get_ifd(34665),{36867:'2026:11:13 10:20:30',37521:'123',36881:'+08:00'})
            qa=ccd.read_json(out/'qa.json')
            self.assertEqual(qa['expected_diff_pixels'],0)
            self.assertEqual(qa['metadata_policy']['keep_capture_time'],enabled)
        with Image.open(outputs[0]/'master.png') as a, Image.open(outputs[1]/'master.png') as b:
            self.assertTrue(np.array_equal(np.array(a),np.array(b)))

    def test_capture_time_invalid_date_rejected_and_missing_not_invented(self):
        for value in ['2026:02:30 10:00:00','private-path',123]:
            e=Image.Exif();e[36867]=value
            Image.fromarray(self.o).save(self.original,exif=e)
            with self.assertRaises(ValueError):ccd.capture_time_metadata(self.original,True)
            self.assertEqual(ccd.capture_time_metadata(self.original,False),{})
        e=Image.Exif();e[36881]='+08:00'
        Image.fromarray(self.o).save(self.original,exif=e)
        self.assertEqual(ccd.capture_time_metadata(self.original,True),{})

    def test_revision_note_inherits_clears_and_binds_request(self):
        Image.fromarray(self.o).resize((1024,1536)).save(self.original)
        first=ccd.prepare(self.original,self.jobpath,revision_note='Preserve the printed cup pattern and original gaze.')
        child=ccd.prepare(self.original,self.root/'note-child.json',parent=self.jobpath)
        self.assertEqual(child['revision_note'],first['revision_note'])
        self.assertEqual(child['seed'],first['seed'])
        self.assertEqual(child['parameters'],first['parameters'])
        plan=openai_edit.make_plan('edit','gpt-image-2.6-sunburst','1024x1536',original=self.original,job_path=self.jobpath)
        self.assertIn(first['revision_note'],plan['prompt'])
        changed=ccd.prepare(self.original,self.root/'changed-note.json',parent=self.jobpath,revision_note='Preserve eyeglass rims.')
        plan2=openai_edit.make_plan('edit','gpt-image-2.6-sunburst','1024x1536',original=self.original,job_path=self.root/'changed-note.json')
        self.assertNotEqual(openai_edit.fingerprint(plan),openai_edit.fingerprint(plan2))
        cleared=ccd.prepare(self.original,self.root/'cleared-note.json',parent=self.jobpath,revision_note='')
        self.assertNotIn('revision_note',cleared)
        self.assertNotIn('Targeted revision details',ccd.prompt(cleared))

    def test_invalid_revision_notes_stop_before_job_write(self):
        for value in [123,False,'x'*2001,'bad\x00note']:
            with self.assertRaises(ValueError):
                ccd.prepare(self.original,self.jobpath,revision_note=value)
            self.assertFalse(self.jobpath.exists())


    def test_strong_flash_prompt_respects_strict_face_lock(self):
        normal = ccd.prepare(self.original, self.jobpath, {'flash_strength':'high','ccd_strength':'strong','softness':'dreamy'})
        self.assertIn('frontal face and hands brighter', ccd.prompt(normal))
        strict = ccd.prepare(self.original, self.root/'strict-prompt.json', {'face_mode':'pixel-exact','skin_tone':'original'}, parent=self.jobpath)
        self.assertNotIn('frontal face and hands brighter', ccd.prompt(strict))
        self.assertIn('HARD FACE LOCK', ccd.prompt(strict))

    def test_numeric_grain_inherits_and_named_update_resets(self):
        first = ccd.prepare(self.original,self.jobpath,grain_strength=.3)
        second = ccd.prepare(self.original,self.root/'child.json',parent=self.jobpath)
        self.assertEqual(second['grain_strength'],.3)
        third = ccd.prepare(self.original,self.root/'reset.json',{'grain':'light'},parent=self.root/'child.json')
        self.assertIsNone(third['grain_strength'])
        self.assertEqual(first['seed'],third['seed'])

    def test_numeric_grain_matches_named_and_reduces_energy(self):
        named=ccd.grain_delta(self.o,73,'light')
        numeric=ccd.grain_delta(self.o,73,.6)
        lower=ccd.grain_delta(self.o,73,.3)
        self.assertTrue(np.array_equal(named,numeric))
        self.assertLess(np.mean(lower.astype(float)**2),np.mean(named.astype(float)**2))
        self.assertFalse(ccd.grain_delta(self.o,73,0).any())

    def test_invalid_numeric_grain_rejected_before_write(self):
        for value in [float('nan'),float('inf'),-.1,1.41,True]:
            with self.assertRaises(ValueError):
                ccd.prepare(self.original,self.jobpath,grain_strength=value)
            self.assertFalse(self.jobpath.exists())

    def test_numeric_grain_cannot_change_exact_core(self):
        job=ccd.prepare(self.original,self.jobpath,{'face_mode':'pixel-exact'},grain_strength=1.4)
        actual=ccd.compose(self.o,self.g,job,self.core)
        self.assertTrue(np.array_equal(actual[self.core],self.o[self.core]))

    def test_wide_blend_exact_and_inherited(self):
        job = ccd.prepare(self.original, self.jobpath,
                          {'face_mode': 'pixel-exact', 'skin_tone': 'original'}, blend_profile='wide')
        out = ccd.compose(self.o, self.g, job, self.core)
        self.assertTrue(np.array_equal(out[self.core], self.o[self.core]))
        a = ccd.weights(self.core, 'wide')
        self.assertTrue(np.all(a[self.core] == 1))
        self.assertTrue(np.all((a >= 0) & (a <= 1)))
        revised = ccd.prepare(self.original, self.root/'revision.json', parent=self.jobpath)
        self.assertEqual(revised['blend_profile'], 'wide')

    def test_wide_blend_invalid_profile_fails(self):
        with self.assertRaises(ValueError):
            ccd.prepare(self.original, self.jobpath, blend_profile='unknown')
        with self.assertRaises(ValueError):
            ccd.weights(self.core, 'unknown')

    def test_dreamy_revision_inherits_other_controls(self):
        parent = self.job('normal', skin_tone='brighter', flash_strength='high')
        revised = ccd.prepare(self.original, self.root / 'revision.json',
                              {'softness': 'dreamy'}, parent=self.jobpath)
        self.assertEqual(revised['seed'], parent['seed'])
        for key in parent['parameters']:
            if key != 'softness':
                self.assertEqual(revised['parameters'][key], parent['parameters'][key])
        self.assertIn('Dreamy optical diffusion', ccd.prompt(revised))

    def test_dreamy_keeps_strict_face_rule_last(self):
        job = self.job('pixel-exact', softness='dreamy')
        prompt = ccd.prompt(job)
        self.assertGreater(prompt.index('HARD FACE LOCK'), prompt.index('Dreamy optical diffusion'))

    def setUp(self):
        import os
        from unittest.mock import patch
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop('CCD_PORTRAIT_CONFIG', None)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.o = np.random.default_rng(7).integers(35, 220, (72, 96, 3), dtype=np.uint8)
        self.g = np.full_like(self.o, 120)
        self.core = np.zeros((72, 96), dtype=bool)
        self.core[12:55, 20:70] = True
        self.original = self.root / 'original.png'
        self.styled = self.root / 'styled.png'
        self.mask = self.root / 'mask.png'
        self.jobpath = self.root / 'job.json'
        Image.fromarray(self.o).save(self.original)
        Image.fromarray(self.g).save(self.styled)
        Image.fromarray(self.core.astype('uint8') * 255).save(self.mask)

    def test_source_snapshot_decoded_and_hashed_from_one_read(self):
        from unittest.mock import patch
        data = self.original.read_bytes()
        with patch.object(Path, 'read_bytes', side_effect=[data]) as fetch:
            pixels, source = ccd.canonical(self.original)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(source['source_sha256'], ccd.digest(data))
        np.testing.assert_array_equal(pixels, self.o)

    def test_job_rejects_changed_file_even_with_identical_pixels(self):
        original_hash = ccd.digest(self.original.read_bytes())
        Image.fromarray(self.o).save(self.original, compress_level=0)
        self.assertNotEqual(original_hash, ccd.digest(self.original.read_bytes()))
        with self.assertRaises(ccd.SourceChanged):
            ccd.prepare(self.original, self.jobpath, expected_source_sha256=original_hash)
        self.assertFalse(self.jobpath.exists())

    def test_studio_invalidates_stale_preview_and_preserves_settings(self):
        from unittest.mock import Mock, patch
        try:
            from tkinter import filedialog, messagebox
        except ImportError:
            self.skipTest('Optional Tk unavailable')
        studio = ccd.PortraitStudio.__new__(ccd.PortraitStudio)
        for name in ('root', 'canvas', 'status', 'caption', 'meta', 'export_button', 'draw', 'select'):
            setattr(studio, name, Mock())
        studio.values = {'face_mode':'normal', 'scene_mode':'night'}
        studio.load(self.original)
        self.assertEqual(studio.preview_sha256, ccd.digest(self.original.read_bytes()))
        with patch.object(filedialog, 'asksaveasfilename', return_value=str(self.jobpath)), \
             patch.object(messagebox, 'showwarning') as warn, patch.object(messagebox, 'showerror') as fail:
            self.original.write_bytes(self.styled.read_bytes())
            studio.export()
            warn.assert_called_once()
            self.assertFalse(self.jobpath.exists())
            self.assertIsNone(studio.original)
            studio.export_button.configure.assert_called_with(state='disabled')
            studio.load(self.original)
            studio.export()
            self.assertEqual(ccd.read_json(self.jobpath)['parameters']['scene_mode'], 'night')
            saved = self.jobpath.read_bytes()
            studio.export()
            self.assertEqual(warn.call_count, 2)
            self.assertEqual(saved, self.jobpath.read_bytes())
            studio.load(self.root/'missing.png')
            fail.assert_called_once()
            self.assertIsNone(studio.preview_sha256)
            self.assertIsNone(studio.original)
            self.assertEqual(studio.values['scene_mode'], 'night')
            studio.load(self.original, example=True)
            self.assertIsNone(studio.original)

    def job(self, mode='pixel-exact', **updates):
        updates['face_mode'] = mode
        return ccd.prepare(self.original, self.jobpath, updates)

    def master(self, result):
        path = self.root / 'master.png'
        Image.fromarray(result).save(path, icc_profile=ccd.SRGB)
        return path

    def test_exact_core(self):
        result = ccd.compose(self.o, self.g, self.job(), self.core)
        self.assertTrue(np.array_equal(result[self.core], self.o[self.core]))
        qa = ccd.check_output(self.master(result), result, self.o, self.core)
        self.assertEqual(qa['changed_from_original'], 0)
        self.assertEqual(qa['max_channel_diff'], 0)

    def test_grain_only_independent_expectation(self):
        job = self.job('face-grain')
        result = ccd.compose(self.o, self.g, job, self.core)
        a = ccd.weights(self.core)
        base = np.rint(self.o*a+self.g*(1-a)).astype('uint8')
        expected = np.clip(self.o.astype('int16')+ccd.grain_delta(base,job['seed'],'light'),0,255)
        self.assertTrue(np.array_equal(result[self.core],expected[self.core]))
        self.assertTrue(np.any(result[self.core] != self.o[self.core]))

    def test_normal_uses_candidate(self):
        job = self.job('normal', grain='off')
        self.assertTrue(np.array_equal(ccd.compose(self.o,self.g,job),self.g))

    def test_single_pixel_tampering(self):
        result=ccd.compose(self.o,self.g,self.job(),self.core)
        changed=result.copy();changed[20,30,0]+=1
        qa=ccd.check_output(self.master(changed),result,self.o,self.core)
        self.assertEqual(qa['expected_diff_pixels'],1)
        self.assertEqual(qa['max_channel_diff'],1)

    def test_outside_tampering(self):
        result=ccd.compose(self.o,self.g,self.job(),self.core)
        changed=result.copy();changed[0,0,0]+=1
        qa=ccd.check_output(self.master(changed),result,self.o,self.core)
        self.assertEqual(qa['expected_diff_pixels'],0)
        self.assertEqual(qa['whole_image_expected_diff_pixels'],1)

    def test_feather_only_outside(self):
        a=ccd.weights(self.core)[...,0]
        self.assertTrue(np.all(a[self.core]==1))
        self.assertTrue(np.any((a[~self.core]>0)&(a[~self.core]<1)))

    def test_seed_repeatability(self):
        self.assertTrue(np.array_equal(ccd.grain_delta(self.o,123,'medium'),ccd.grain_delta(self.o,123,'medium')))
        self.assertFalse(np.array_equal(ccd.grain_delta(self.o,123,'medium'),ccd.grain_delta(self.o,124,'medium')))

    def test_mismatch_size(self):
        with self.assertRaises(ValueError):ccd.compose(self.o,self.g[:50],self.job(),self.core)

    def test_mask_missing(self):
        with self.assertRaises(ValueError):ccd.compose(self.o,self.g,self.job())

    def test_mask_errors(self):
        for value in (0,128,255):
            Image.new('L',(96,72),value).save(self.mask)
            with self.assertRaises(ValueError):ccd.load_mask(self.mask,(72,96))

    def test_inheritance(self):
        a=self.job('normal',skin_tone='brighter')
        b=ccd.prepare(self.original,self.root/'next.json',{'grain':'heavy'},self.jobpath)
        self.assertEqual(b['parameters']['skin_tone'],'brighter')
        self.assertEqual(b['parameters']['grain'],'heavy')
        self.assertEqual(b['seed'],a['seed'])

    def test_wrong_parent_source(self):
        self.job()
        with self.assertRaises(ValueError):ccd.prepare(self.styled,self.root/'next.json',parent=self.jobpath)

    def test_no_overwrite(self):
        self.job()
        with self.assertRaises(FileExistsError):ccd.prepare(self.original,self.jobpath)

    def test_alpha_rejected(self):
        path=self.root/'alpha.png';Image.new('RGBA',(10,10),(100,50,20,0)).save(path)
        with self.assertRaises(ValueError):ccd.canonical(path)

    def test_exif_orientation(self):
        path=self.root/'oriented.jpg';exif=Image.Exif();exif[274]=6
        Image.fromarray(self.o).save(path,exif=exif)
        a,meta=ccd.canonical(path)
        self.assertEqual(a.shape,(96,72,3));self.assertEqual(meta['size'],[72,96])

    def test_metadata_stripped(self):
        self.job()
        args=SimpleNamespace(original=self.original,styled=self.styled,job=self.jobpath,
                             mask=self.mask,reviewed=True,output=self.root/'out',jpeg=True)
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):ccd.finish(args)
        with Image.open(args.output/'master.png') as im:self.assertEqual(len(im.getexif()),0)
        qa=ccd.read_json(args.output/'qa.json')
        self.assertEqual(qa['status'],'TECHNICAL_PASS')
        self.assertEqual(qa['visual_status'],'HUMAN_REVIEW_PENDING')
        with self.assertRaises(FileExistsError):ccd.finish(args)

    def test_unreviewed_mask_stops(self):
        self.job()
        args=SimpleNamespace(original=self.original,styled=self.styled,job=self.jobpath,
                             mask=self.mask,reviewed=False,output=self.root/'out',jpeg=False)
        with self.assertRaises(ValueError):ccd.finish(args)
        self.assertFalse(args.output.exists())

    def test_png_without_profile_rejected(self):
        p=self.root/'bare.png';Image.fromarray(self.o).save(p)
        with self.assertRaises(ValueError):ccd.check_output(p,self.o,self.o)

    def test_cli_roundtrip_and_failure_exit(self):
        program=str(Path(ccd.__file__))
        def run(*args):
            return subprocess.run([sys.executable,'-B',program,*map(str,args)],capture_output=True)
        self.assertEqual(run('prepare',self.original,self.jobpath,'--face-mode','pixel-exact').returncode,0)
        output=self.root/'out'
        self.assertEqual(run('finish',self.original,self.styled,self.jobpath,output,'--mask',self.mask,'--reviewed').returncode,0)
        self.assertEqual(run('verify',self.original,self.styled,self.jobpath,output/'master.png','--mask',self.mask).returncode,0)
        with Image.open(output/'master.png') as im:a=np.array(im)
        a[20,30,0]+=1;Image.fromarray(a).save(output/'master.png',icc_profile=ccd.SRGB)
        self.assertEqual(run('verify',self.original,self.styled,self.jobpath,output/'master.png','--mask',self.mask).returncode,1)

    def authorization(self):
        path=self.root/'auth.json'
        ledger=self.root/'ledger.jsonl'
        self.plan=openai_edit.make_plan('generate','test-only','1024x1536',scene='indoor')
        value={'approved':True,'provider':'openai','input_sha256':[],
               'plan_sha256':openai_edit.fingerprint(self.plan),'round_id':'round1','round_limit_usd':'2',
               'expires_at':'2099-01-01T00:00:00+00:00','reserve_usd':'0.50',
               'total_limit_usd':'15','task_limit_usd':'1.50','cost_basis':'MOCK ONLY',
               'ledger':str(ledger),'task_id':'fixture'}
        ccd.write_json(path,value)
        return path,ledger,value

    def test_budget_attempt_limit(self):
        path,ledger,_=self.authorization()
        for _ in range(3):openai_edit.reserve(path,ledger,self.plan)
        with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)
        self.assertEqual(len(ledger.read_text().splitlines()),3)

    def test_unauthorized_input(self):
        path,ledger,_=self.authorization()
        self.plan['input_sha256']=['private-unapproved']
        with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)
        self.assertFalse(ledger.exists())

    def test_budget_cross_task(self):
        path,ledger,value=self.authorization()
        value.update(reserve_usd='10',task_limit_usd='15',round_limit_usd='15')
        path.write_text(json.dumps(value))
        openai_edit.reserve(path,ledger,self.plan)
        value['task_id']='another';path.write_text(json.dumps(value))
        with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)

    def test_budget_lock(self):
        path,ledger,_=self.authorization()
        Path(str(ledger)+'.lock').write_text('busy')
        with self.assertRaises(FileExistsError):openai_edit.reserve(path,ledger,self.plan)
        self.assertFalse(ledger.exists())

    def test_invalid_budget(self):
        path,ledger,value=self.authorization()
        for amount in ('NaN','Infinity','-1','16'):
            value['reserve_usd']=amount;path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)

    def test_mock_api_contract(self):
        from unittest.mock import patch
        import base64
        stream=io.BytesIO();Image.fromarray(self.o).save(stream,format='PNG')
        response=io.BytesIO(json.dumps({'data':[{'b64_json':base64.b64encode(stream.getvalue()).decode()}],
                                      'usage':{'total_tokens':123}}).encode())
        response.headers={'x-request-id':'MOCK'}
        with patch('openai_edit.urllib.request.build_opener') as factory:
            factory.return_value.open.return_value=response
            plan=openai_edit.make_plan('generate','test-only','1024x1536',scene='indoor')
            plan['operation']='edit'
            plan['rgb_sha256']=[ccd.digest(self.o.tobytes())]
            data,receipt=openai_edit.request_image('TEST_KEY',plan,[self.o])
            req=factory.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,'https://api.openai.com/v1/images/edits')
            self.assertIn(b'name="image[]"',req.data)
            self.assertNotIn(b'TEST_KEY',req.data)
        self.assertEqual(receipt['request_id'],'MOCK')
        self.assertGreaterEqual(receipt['network_seconds'],0)
        self.assertLessEqual(receipt['request_started_at'],receipt['response_received_at'])
        self.assertEqual(data,stream.getvalue())


    def test_round_budget_generation_and_edit(self):
        path,ledger,value=self.authorization()
        value.update(task_limit_usd='2',reserve_usd='1.20')
        path.write_text(json.dumps(value))
        openai_edit.reserve(path,ledger,self.plan)
        self.plan['operation']='edit';self.plan['input_sha256']=['new-synthetic']
        value.update(task_id='edit',reserve_usd='0.80',input_sha256=['new-synthetic'],
                     plan_sha256=openai_edit.fingerprint(self.plan))
        path.write_text(json.dumps(value))
        openai_edit.reserve(path,ledger,self.plan)
        value.update(task_id='another-edit',reserve_usd='0.01')
        path.write_text(json.dumps(value))
        with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)
        self.assertEqual(len(ledger.read_text().splitlines()),2)

    def test_round_ceiling_cannot_increase(self):
        path,ledger,value=self.authorization()
        openai_edit.reserve(path,ledger,self.plan)
        value['round_limit_usd']='3';path.write_text(json.dumps(value))
        with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)

    def test_changed_prompt_quality_and_model_need_authorization(self):
        path,ledger,_=self.authorization()
        from copy import deepcopy
        for key,val in [('model','changed'),('quality','high'),('size','1024x1024')]:
            changed=deepcopy(self.plan);changed['settings'][key]=val
            with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,changed)
        changed=deepcopy(self.plan);changed['prompt']='different'
        with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,changed)
        self.assertFalse(ledger.exists())

    def test_expired_or_naive_consent(self):
        path,ledger,value=self.authorization()
        for date in ('2000-01-01T00:00:00+00:00','2099-01-01T00:00:00'):
            value['expires_at']=date;path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)

    def test_invalid_ledger_no_budget_reduction(self):
        path,ledger,_=self.authorization()
        _,entry=openai_edit.reserve(path,ledger,self.plan)
        for cost in ('-10','NaN','Infinity'):
            entry['reserve_usd']=cost;ledger.write_text(json.dumps(entry)+'\n')
            with self.assertRaises(ValueError):openai_edit.reserve(path,ledger,self.plan)
        self.assertFalse(Path(str(ledger)+'.lock').exists())

    def test_plan_rejects_unbudgeted_size(self):
        for size in ('auto','1086x1448','16x16','5000x5000'):
            with self.assertRaises(ValueError):openai_edit.make_plan('generate','test-only',size,scene='indoor')

    def test_plan_generation_has_no_private_input(self):
        plan=openai_edit.make_plan('generate','test-only','1024x1536',scene='indoor')
        self.assertEqual(plan['input_sha256'],[])
        self.assertIn('fictional adult',plan['prompt'])
        self.assertIsNone(plan['job_sha256'])

    def test_generation_json_transport(self):
        from unittest.mock import patch
        import base64
        stream=io.BytesIO();Image.fromarray(self.o).save(stream,format='PNG')
        response=io.BytesIO(json.dumps({'data':[{'b64_json':base64.b64encode(stream.getvalue()).decode()}]}).encode())
        response.headers={'x-request-id':'MOCK'}
        plan=openai_edit.make_plan('generate','test-only','1024x1536',scene='indoor')
        with patch('openai_edit.urllib.request.build_opener') as factory:
            factory.return_value.open.return_value=response
            openai_edit.request_image('TEST_KEY',plan,[])
            req=factory.return_value.open.call_args.args[0]
            payload=json.loads(req.data)
            self.assertTrue(req.full_url.endswith('/images/generations'))
            self.assertEqual(payload['size'],'1024x1536')
            self.assertEqual(payload['n'],1)
            self.assertNotIn('image',payload)
            self.assertNotIn(b'TEST_KEY',req.data)

    def run_arguments(self):
        path,ledger,_=self.authorization()
        plan_path=self.root/'api-plan.json';ccd.write_json(plan_path,self.plan)
        return SimpleNamespace(plan=plan_path,authorization=path,ledger=ledger,output=self.root/'api-out',
                               original=None,job=None,reference=None)

    def test_timeout_keeps_reservation_without_retry(self):
        from unittest.mock import patch
        args=self.run_arguments()
        with patch('openai_edit.request_image',side_effect=TimeoutError('TEST_KEY')) as call:
            self.assertEqual(openai_edit.run(args,'TEST_KEY'),1)
            self.assertEqual(call.call_count,1)
        self.assertEqual(len(args.ledger.read_text().splitlines()),1)
        receipt=(args.output/'receipt.json').read_text()
        self.assertNotIn('TEST_KEY',receipt)
        self.assertEqual(json.loads(receipt)['status'],'FAILED')
        self.assertGreaterEqual(json.loads(receipt)['provider_seconds'],0)
        self.assertIn('run_finished_at',json.loads(receipt))

    def test_invalid_authorization_never_reaches_network(self):
        from unittest.mock import patch
        args=self.run_arguments()
        value=ccd.read_json(args.authorization);value['approved']=False
        args.authorization.write_text(json.dumps(value))
        with patch('openai_edit.request_image') as call:
            self.assertEqual(openai_edit.run(args,'TEST_KEY'),1)
            call.assert_not_called()
        self.assertFalse(args.ledger.exists())

    def test_generation_success_records_synthetic_origin(self):
        from unittest.mock import patch
        args=self.run_arguments()
        stream=io.BytesIO();Image.new('RGB',(1024,1536),(100,90,80)).save(stream,format='PNG')
        receipt={'actual_size':[1024,1536],'request_id':'MOCK','usage':{},'billing':'UNRECONCILED'}
        with patch('openai_edit.request_image',return_value=(stream.getvalue(),receipt)):
            self.assertEqual(openai_edit.run(args,'TEST_KEY'),0)
        saved=ccd.read_json(args.output/'receipt.json')
        self.assertTrue(saved['synthetic_origin'])
        self.assertGreaterEqual(saved['run_seconds'],saved['provider_seconds'])
        self.assertTrue((args.output/'synthetic.png').exists())
        with self.assertRaises(FileExistsError):openai_edit.run(args,'TEST_KEY')

    def test_provider_wrong_size_is_retained_as_failed(self):
        from unittest.mock import patch
        args=self.run_arguments()
        stream=io.BytesIO();Image.fromarray(self.o).save(stream,format='PNG')
        with patch('openai_edit.request_image',return_value=(stream.getvalue(),{'actual_size':[96,72]})):
            self.assertEqual(openai_edit.run(args,'TEST_KEY'),1)
        self.assertEqual(ccd.read_json(args.output/'receipt.json')['status'],'FAILED')
        self.assertTrue((args.output/'synthetic.png').exists())

    def test_generation_rejects_accidental_photo_inputs(self):
        args=self.run_arguments();args.original=self.original
        with self.assertRaises(ValueError):openai_edit.run(args,'TEST_KEY')
        self.assertFalse(args.output.exists())

    def test_cli_plan_without_key_and_live_stops_without_key(self):
        import os
        env=dict(os.environ);env.pop('OPENAI_API_KEY',None)
        program=str(Path(openai_edit.__file__));plan=self.root/'planned.json'
        prepared=subprocess.run([sys.executable,'-B',program,'plan-generate','indoor',str(plan),
                                 '--model','test-only'],env=env,capture_output=True)
        self.assertEqual(prepared.returncode,0)
        self.assertEqual(json.loads(prepared.stdout)['network_calls'],0)
        missing=subprocess.run([sys.executable,'-B',program,'run',str(plan),'unused-auth','unused-ledger',
                                str(self.root/'out')],env=env,capture_output=True)
        self.assertNotEqual(missing.returncode,0)
        self.assertIn(b'OPENAI_API_KEY',missing.stderr)
        self.assertFalse((self.root/'out').exists())

    def test_upload_pixels_must_match_plan(self):
        from unittest.mock import patch
        plan=openai_edit.make_plan('generate','test-only','1024x1536',scene='indoor')
        with patch('openai_edit.urllib.request.build_opener') as factory:
            with self.assertRaises(ValueError):openai_edit.request_image('TEST_KEY',plan,[self.o])
            factory.assert_not_called()

    def test_fidelity_rejects_incompatible_request(self):
        for operation, model, level in [('generate','gpt-image-1.5','high'),('edit','gpt-image-2','high'),('edit','gpt-image-1.5','invalid')]:
            with self.assertRaises(ValueError):
                openai_edit.make_plan(operation,model,'1024x1536',scene='indoor',input_fidelity=level)

    def test_high_fidelity_is_bound_to_authorized_plan(self):
        from unittest.mock import patch
        Image.new('RGB',(1024,1536),(100,90,80)).save(self.original)
        self.job('normal')
        plan=openai_edit.make_plan('edit','gpt-image-1.5','1024x1536',original=self.original,job_path=self.jobpath,input_fidelity='high')
        self.assertEqual(plan['settings']['input_fidelity'],'high')
        args=self.run_arguments()
        args.plan.write_text(json.dumps(plan));args.original=self.original;args.job=self.jobpath
        auth=ccd.read_json(args.authorization)
        auth.update(plan_sha256=openai_edit.fingerprint(plan),input_sha256=plan['input_sha256'])
        args.authorization.write_text(json.dumps(auth))
        with patch('openai_edit.request_image',return_value=(self.original.read_bytes(),{'actual_size':[1024,1536]})) as call:
            self.assertEqual(openai_edit.run(args,'TEST_KEY'),0)
            self.assertEqual(call.call_args.args[1]['settings']['input_fidelity'],'high')

    def test_mock_edit_run_validates_job_and_inputs(self):
        from unittest.mock import patch
        Image.new('RGB',(1024,1536),(100,90,80)).save(self.original)
        self.job('normal',skin_tone='brighter')
        plan=openai_edit.make_plan('edit','test-only','1024x1536',original=self.original,job_path=self.jobpath)
        args=self.run_arguments()
        args.plan.write_text(json.dumps(plan));args.original=self.original;args.job=self.jobpath
        auth=ccd.read_json(args.authorization)
        auth.update(plan_sha256=openai_edit.fingerprint(plan),input_sha256=plan['input_sha256'])
        args.authorization.write_text(json.dumps(auth))
        with patch('openai_edit.request_image',return_value=(self.original.read_bytes(),{'actual_size':[1024,1536]})) as call:
            self.assertEqual(openai_edit.run(args,'TEST_KEY'),0)
            self.assertEqual(call.call_count,1)
        self.assertTrue((args.output/'candidate.png').exists())
        self.assertFalse(ccd.read_json(args.output/'receipt.json')['synthetic_origin'])


    def config(self, **settings):
        path=self.root/'private-config.json'
        ccd.write_json(path,dict(schema=1,**settings))
        return path

    def test_private_parameter_precedence(self):
        config=self.config(parameters={'skin_tone':'brighter','grain':'heavy','softness':'medium'},
                           scenes={'indoor':{'parameters':{'grain':'medium','flash_strength':'high'}}})
        job=ccd.prepare(self.original,self.jobpath,{'scene_mode':'indoor','grain':'light'},config_path=config)
        self.assertEqual(job['parameters']['grain'],'light')
        self.assertEqual(job['parameters']['skin_tone'],'brighter')
        self.assertEqual(job['parameters']['flash_strength'],'high')
        self.assertEqual(job['provenance']['grain'],'user')
        self.assertEqual(job['provenance']['flash_strength'],'private_scene')
        self.assertEqual(job['provenance']['skin_tone'],'private_default')
        self.assertNotIn(str(config),self.jobpath.read_text())

    def test_config_environment_and_explicit_override(self):
        import os
        config=self.config(parameters={'grain':'heavy'})
        other=self.root/'other.json';ccd.write_json(other,{'schema':1,'parameters':{'grain':'off'}})
        os.environ['CCD_PORTRAIT_CONFIG']=str(config)
        a=ccd.prepare(self.original,self.jobpath)
        b=ccd.prepare(self.original,self.root/'b.json',config_path=other)
        self.assertEqual(a['parameters']['grain'],'heavy')
        self.assertEqual(b['parameters']['grain'],'off')

    def test_revision_ignores_changed_preset(self):
        import os
        config=self.config(parameters={'grain':'heavy','skin_tone':'brighter'})
        os.environ['CCD_PORTRAIT_CONFIG']=str(config)
        first=ccd.prepare(self.original,self.jobpath)
        config.write_text('{bad-json')
        second=ccd.prepare(self.original,self.root/'second.json',{'softness':'strong'},parent=self.jobpath)
        self.assertEqual(second['parameters']['grain'],'heavy')
        self.assertEqual(second['parameters']['skin_tone'],'brighter')
        self.assertEqual(second['configuration'],first['configuration'])
        self.assertEqual(second['seed'],first['seed'])

    def test_configured_reference_freeze_and_resolve(self):
        config=self.config(reference='styled.png',scenes={'night':{'reference':'original.png'}})
        job=ccd.prepare(self.original,self.jobpath,{'scene_mode':'night'},config_path=config)
        self.assertEqual(job['reference']['source_sha256'],ccd.digest(self.original.read_bytes()))
        self.assertTrue(Path(ccd.reference_for_job(job,config_path=config)).samefile(self.original))
        _,images,hashes=openai_edit.edit_inputs(self.original,self.jobpath,config_path=config)
        self.assertEqual(len(images),2)
        self.assertEqual(len(hashes),2)
        encoded=json.dumps(job)
        self.assertNotIn('private-config.json',encoded)
        self.assertNotIn('original.png',encoded)

    def test_reference_change_requires_exact_frozen_file(self):
        config=self.config(reference='styled.png')
        job=ccd.prepare(self.original,self.jobpath,config_path=config)
        config.write_text(json.dumps({'schema':1,'reference':'original.png'}))
        with self.assertRaises(ValueError):ccd.reference_for_job(job,config_path=config)
        _,images,_=openai_edit.edit_inputs(self.original,self.jobpath,self.styled,config)
        self.assertEqual(len(images),2)
        with self.assertRaises(ValueError):openai_edit.edit_inputs(self.original,self.jobpath,self.original,config)

    def test_explicit_reference_beats_missing_configured_file(self):
        config=self.config(reference='missing.png')
        job=ccd.prepare(self.original,self.jobpath,reference=self.styled,config_path=config)
        self.assertEqual(job['reference_source'],'user')
        self.assertIsNone(job['reference_binding'])
        with self.assertRaises(ValueError):ccd.reference_for_job(job,config_path=config)

    def test_disable_reference_initial_and_revision(self):
        config=self.config(reference='missing.png')
        job=ccd.prepare(self.original,self.jobpath,config_path=config,no_reference=True)
        self.assertIsNone(job['reference'])
        parent=self.root/'with-ref.json';ccd.prepare(self.original,parent,reference=self.styled)
        revised=ccd.prepare(self.original,self.root/'without-ref.json',parent=parent,no_reference=True)
        self.assertIsNone(revised['reference'])
        self.assertEqual(revised['reference_source'],'disabled_by_user')

    def test_scene_null_reference_disables_default(self):
        config=self.config(reference='missing.png',scenes={'daylight':{'reference':None}})
        job=ccd.prepare(self.original,self.jobpath,{'scene_mode':'daylight'},config_path=config)
        self.assertIsNone(job['reference'])

    def test_invalid_config_stops(self):
        config=self.config()
        for data in ({'schema':1,'api_key':'not-a-real-secret'},
                     {'schema':1,'parameters':{'grain':'invalid'}},
                     {'schema':1,'scenes':{'indoor':{'parameters':{'scene_mode':'night'}}}},
                     {'schema':1,'reference':''}):
            config.write_text(json.dumps(data))
            with self.assertRaises(ValueError):ccd.prepare(self.original,self.jobpath,config_path=config)
            self.assertFalse(self.jobpath.exists())

    def test_config_inside_public_folder_rejected(self):
        from unittest.mock import patch
        config=self.config()
        with patch('ccd.__file__',str(self.root/'ccd.py')):
            with self.assertRaises(ValueError):ccd.private_config(config)

    def test_unavailable_configured_reference_stops(self):
        config=self.config(reference='missing.png')
        with self.assertRaises(FileNotFoundError):ccd.prepare(self.original,self.jobpath,config_path=config)
        self.assertFalse(self.jobpath.exists())

    def test_strict_skin_conflict_before_job_creation(self):
        with self.assertRaises(ValueError):
            ccd.prepare(self.original,self.jobpath,{'face_mode':'pixel-exact','skin_tone':'brighter'})
        self.assertFalse(self.jobpath.exists())
        parent=self.root/'normal.json'
        ccd.prepare(self.original,parent,{'skin_tone':'brighter'})
        with self.assertRaises(ValueError):
            ccd.prepare(self.original,self.jobpath,{'face_mode':'face-grain'},parent=parent)
        job=ccd.prepare(self.original,self.jobpath,{'face_mode':'face-grain','skin_tone':'original'},parent=parent)
        self.assertEqual(job['parameters']['skin_tone'],'original')

    def test_strict_overrides_background_preset_skin_without_face_flash(self):
        config=self.config(parameters={'skin_tone':'brighter','flash_strength':'high'})
        job=ccd.prepare(self.original,self.jobpath,{'face_mode':'pixel-exact'},config_path=config)
        self.assertEqual(job['parameters']['skin_tone'],'original')
        self.assertEqual(job['provenance']['skin_tone'],'strict_mode')
        self.assertIn('No added face or eye highlights',ccd.prompt(job))
        self.assertIn('Flash strength applies only to the environment',ccd.prompt(job))

    def test_tampered_strict_job_rejected_by_provider(self):
        job=self.job('pixel-exact');job['parameters']['skin_tone']='brighter'
        self.jobpath.write_text(json.dumps(job))
        with self.assertRaises(ValueError):openai_edit.edit_inputs(self.original,self.jobpath)
        with self.assertRaises(ValueError):ccd.prompt(job)

    def test_cli_configured_reference_plan(self):
        import os
        config=self.config(reference='styled.png',parameters={'skin_tone':'brighter'})
        Image.new('RGB',(1024,1536),(100,90,80)).save(self.original)
        env=dict(os.environ);env['CCD_PORTRAIT_CONFIG']=str(config)
        prepare=subprocess.run([sys.executable,'-B',str(Path(ccd.__file__)),'prepare',
                                str(self.original),str(self.jobpath)],env=env,capture_output=True)
        self.assertEqual(prepare.returncode,0)
        plan=self.root/'edit-plan.json'
        result=subprocess.run([sys.executable,'-B',str(Path(openai_edit.__file__)),'plan-edit',
                               str(self.original),str(self.jobpath),str(plan),'--model','test-only'],
                              env=env,capture_output=True)
        self.assertEqual(result.returncode,0)
        self.assertEqual(len(ccd.read_json(plan)['input_sha256']),2)
        self.assertNotIn(str(config),plan.read_text())


    def test_mask_draft_covers_face_and_outer_margin(self):
        box=[30,25,20,20]
        core=ccd.draft_core((100,100),box)
        self.assertTrue(core[25:45,30:50].all())
        self.assertTrue(core[15,25])
        self.assertFalse(core[0,0])
        self.assertTrue((ccd.weights(core)[...,0][core]==1).all())

    def test_mask_draft_invalid_bounds(self):
        for box in ([0,0,100,100],[-1,20,10,10],[20,20,0,20],[1.5,20,20,20],[90,90,20,20]):
            with self.assertRaises(ValueError):ccd.draft_core((100,100),box)

    def test_mask_proposal_never_marks_coverage_approved(self):
        from unittest.mock import patch
        model=self.root/'model.xml';model.write_text('mock model')
        with patch('ccd.detect_faces',return_value={'boxes':[[30,25,20,20]],'opencv':'MOCK'}):
            self.assertEqual(ccd.propose_mask(self.original,self.root/'proposal','not-used',model),0)
        proposal=ccd.read_json(self.root/'proposal'/'mask-proposal.json')
        self.assertEqual(proposal['status'],'DRAFT_REQUIRES_REVIEW')
        self.assertFalse(proposal['anatomical_coverage_verified'])
        self.assertEqual(proposal['visual_status'],'HUMAN_REVIEW_PENDING')
        mask=ccd.load_mask(self.root/'proposal'/'core-proposal.png',self.o.shape[:2])
        self.assertTrue(mask[25:45,30:50].all())
        self.assertNotIn(str(model),json.dumps(proposal))
        with self.assertRaises(FileExistsError):ccd.propose_mask(self.original,self.root/'proposal','not-used',model)

    def test_mask_ambiguity_requires_manual_input(self):
        from unittest.mock import patch
        model=self.root/'model.xml';model.write_text('mock model')
        for index,boxes in enumerate(([],[[20,20,15,15],[50,20,15,15]])):
            target=self.root/str(index)
            with patch('ccd.detect_faces',return_value={'boxes':boxes,'opencv':'MOCK'}):
                self.assertEqual(ccd.propose_mask(self.original,target,'not-used',model),2)
            self.assertFalse((target/'core-proposal.png').exists())
            self.assertEqual(ccd.read_json(target/'mask-proposal.json')['status'],'MANUAL_MASK_REQUIRED')

    def test_mask_detector_timeout_keeps_failure_receipt(self):
        from unittest.mock import patch
        model=self.root/'model.xml';model.write_text('mock model')
        with patch('ccd.detect_faces',side_effect=subprocess.TimeoutExpired('local-detector',60)):
            self.assertEqual(ccd.propose_mask(self.original,self.root/'proposal','not-used',model),2)
        self.assertEqual(ccd.read_json(self.root/'proposal'/'mask-proposal.json')['status'],'FAILED')


if __name__=='__main__':unittest.main(verbosity=2)
