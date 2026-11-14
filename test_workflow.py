import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
import ccd
import openai_edit as api
import review
import workflow as w


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.original = self.root/'original.png'; self.candidate = self.root/'candidate.png'
        Image.new('RGB', (64,96), (90,120,130)).save(self.original)
        Image.new('RGB', (64,96), (130,140,150)).save(self.candidate)
        self.job = self.root/'job.json'; ccd.prepare(self.original, self.job)
        self.state = self.root/'state.json'; self.ledger = self.root/'budget.jsonl'
        w.start(self.state, self.original, self.job, 'one', self.ledger)

    def begin(self, provider='agent-image-tool'):
        return w.begin(self.state, self.job, provider)

    def attach(self, index=1, **kwargs):
        out = self.root/('output'+str(index))
        with contextlib.redirect_stdout(io.StringIO()):
            w.attach(self.state, self.candidate, out, **kwargs)
        return out

    def visual(self, out, status='pass', mask=None):
        value = dict(schema=1, reviewer='offline fixture, not actual photo review',
                     original_sha256=ccd.digest(self.original.read_bytes()),
                     master_sha256=ccd.digest((out/'master.png').read_bytes()),
                     scales=['360px','native'],
                     checks={k:dict(status=status, observation='MOCK visual assertion') for k in review.CHECKS})
        if mask:
            value.update(mask_sha256=ccd.digest(mask.read_bytes()), mask_reviewed=True)
        path = out/'visual.json'; ccd.write_json(path,value)
        return path

    def test_attach_forwards_capture_time_option(self):
        self.begin()
        out=self.attach(keep_capture_time=True)
        qa=ccd.read_json(out/'qa.json')
        self.assertTrue(qa['metadata_policy']['keep_capture_time'])
        self.assertEqual(qa['metadata_policy']['retained_exif_tags'],[])
        self.assertEqual(w.read(self.state)['status'],'REVIEW_PENDING')

    def test_agent_local_pipeline_accepts_only_after_review(self):
        self.begin(); out=self.attach()
        self.assertEqual(w.read(self.state)['status'],'REVIEW_PENDING')
        with self.assertRaises(ValueError): self.begin()
        self.assertEqual(w.assess(self.state,self.visual(out))['status'],'ACCEPTED')
        with self.assertRaises(ValueError): self.begin()
        self.assertTrue((out/'delivery.json').exists())

    def test_three_failures_exhaust_across_providers(self):
        for i in range(3):
            self.begin('openai' if i==1 else 'agent-image-tool')
            result=w.fail(self.state,'MOCK provider failure')
        self.assertEqual(result['status'],'EXHAUSTED')
        with self.assertRaises(ValueError): self.begin()
        self.assertEqual(len(w.read(self.state)['attempts']),3)

    def test_visual_failures_allow_exactly_two_reworks(self):
        for i in range(3):
            self.begin();out=self.attach(i)
            result=w.assess(self.state,self.visual(out,'uncertain'))
        self.assertEqual(result['status'],'EXHAUSTED')
        with self.assertRaises(ValueError): self.begin()

    def test_original_job_seed_and_concurrent_changes_rejected(self):
        Path(str(self.state)+'.lock').write_text('busy')
        with self.assertRaises(FileExistsError): self.begin()
        Path(str(self.state)+'.lock').unlink()
        data=ccd.read_json(self.job);data['seed']+=1;self.job.write_text(json.dumps(data))
        with self.assertRaises(ValueError): self.begin()
        data['seed']-=1;self.job.write_text(json.dumps(data));self.begin()
        data['parameters']['grain']='heavy';self.job.write_text(json.dumps(data))
        with self.assertRaises(ValueError): self.attach()
        Image.new('RGB',(64,96),(0,0,0)).save(self.original)
        with self.assertRaises(ValueError): w.read(self.state)

    def test_no_reset_or_import_exhausted_task(self):
        with self.assertRaises(FileExistsError): w.start(self.state,self.original,self.job,'one')
        self.ledger.write_text(json.dumps({'task_id':'one'})+'\n')
        with self.assertRaises(ValueError): w.start(self.root/'new.json',self.original,self.job,'one',self.ledger)

    def test_mutated_output_or_missing_scale_cannot_pass(self):
        self.begin();out=self.attach();visual=self.visual(out)
        value=ccd.read_json(visual);value['scales']=['360px'];visual.write_text(json.dumps(value))
        with self.assertRaises(ValueError): w.assess(self.state,visual)
        self.assertFalse((out/'delivery.json').exists())
        Image.new('RGB',(64,96),(0,0,0)).save(out/'master.png')
        with self.assertRaises(ValueError): w.assess(self.state,visual)
        self.assertEqual(w.read(self.state)['status'],'REVIEW_PENDING')

    def test_strict_review_and_numeric_core(self):
        strict=self.root/'strict.json'
        ccd.prepare(self.original,strict,{'face_mode':'pixel-exact','skin_tone':'original'},parent=self.job)
        self.job=strict
        mask=self.root/'mask.png';array=np.zeros((96,64),dtype=np.uint8);array[30:65,20:45]=255
        Image.fromarray(array).save(mask)
        self.begin()
        with self.assertRaises(ValueError):self.attach(mask=mask)
        out=self.attach(mask=mask,reviewed=True)
        result=w.assess(self.state,self.visual(out,mask=out/'core.png'))
        self.assertEqual(result['status'],'ACCEPTED')
        self.assertEqual(ccd.read_json(out/'qa.json')['changed_from_original'],0)

    def test_processing_error_consumes_attempt_and_preserves_evidence(self):
        self.begin()
        with patch('ccd.finish',side_effect=OSError('MOCK storage failure')):
            with self.assertRaises(OSError):self.attach()
        result=w.read(self.state)
        self.assertEqual(result['status'],'REWORK_ALLOWED')
        self.assertEqual(len(result['attempts']),1)

    def test_mock_api_receipt_is_bound_to_job_task_and_budget(self):
        # Independent API workflow; transport is mocked, all ledger/postprocessing steps are real.
        source=self.root/'api-source.png';Image.new('RGB',(1024,1024),(90,100,110)).save(source)
        job=self.root/'api-job.json';ccd.prepare(source,job)
        state=self.root/'api-state.json';w.start(state,source,job,'api-one',self.ledger)
        w.begin(state,job,'openai')
        plan=api.make_plan('edit','test-only','1024x1024',original=source,job_path=job)
        planpath=self.root/'plan.json';ccd.write_json(planpath,plan)
        auth=self.root/'auth.json'
        ccd.write_json(auth,dict(provider='openai',approved=True,plan_sha256=api.fingerprint(plan),input_sha256=plan['input_sha256'],expires_at='2099-01-01T00:00:00+00:00',round_id='test',task_id='api-one',cost_basis='MOCK',reserve_usd='.5',task_limit_usd='1.5',round_limit_usd='2',total_limit_usd='15',ledger=str(self.ledger)))
        provider=self.root/'provider'
        args=SimpleNamespace(plan=planpath,original=source,job=job,reference=None,config=None,output=provider,authorization=auth,ledger=self.ledger)
        with patch('openai_edit.request_image',return_value=(source.read_bytes(),{'actual_size':[1024,1024],'billing':'MOCK'})):
            self.assertEqual(api.run(args,'MOCK_KEY'),0)
        out=self.root/'api-output'
        record=ccd.read_json(provider/'receipt.json');record['job_sha256']='wrong'
        wrong=self.root/'wrong.json';ccd.write_json(wrong,record)
        with self.assertRaises(ValueError): w.attach(state,provider/'candidate.png',out,receipt=wrong)
        with contextlib.redirect_stdout(io.StringIO()):
            w.attach(state,provider/'candidate.png',out,receipt=provider/'receipt.json')
        self.assertEqual(w.read(state)['status'],'REVIEW_PENDING')

    def test_real_cli_transition_exit_status(self):
        base=[sys.executable,'-B',str(Path(w.__file__))]
        run=lambda *args:subprocess.run(base+list(map(str,args)),capture_output=True)
        self.assertEqual(run('begin',self.state,self.job,'--provider','agent-image-tool').returncode,0)
        self.assertEqual(run('fail',self.state,'--reason','fixture cancellation').returncode,2)
        self.assertEqual(w.read(self.state)['status'],'REWORK_ALLOWED')


if __name__=='__main__':unittest.main()
