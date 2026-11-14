"""Offline portability checks; no credentials, service calls or aesthetic acceptance."""
import base64
import contextlib
from datetime import datetime, timezone, timedelta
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
import gemini_edit as gemini
import image_api
import openai_edit as api
import workflow


class PortabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.source=self.root/'source.png';Image.new('RGB',(848,1264),(90,120,130)).save(self.source)
        self.job=self.root/'job.json';ccd.prepare(self.source,self.job)
        self.plan=gemini.make_plan('edit',gemini.MODELS[0],original=self.source,job_path=self.job)
        self.planpath=self.root/'plan.json';ccd.write_json(self.planpath,self.plan)
        self.ledger=self.root/'ledger.jsonl';self.authpath=self.root/'auth.json';self.policy_path=self.root/'policy.json'
        expires=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
        self.policy=dict(schema=1,approved=True,provider='gemini',expires_at=expires,
                         ledger=str(self.ledger),baseline_entry_count=0,baseline_sha256=api.fingerprint([]),
                         baseline_reserved_usd='0',remaining_spend_cap_usd='2')
        self.auth=dict(provider='gemini',approved=True,expires_at=expires,plan_sha256=api.fingerprint(self.plan),
                       input_sha256=self.plan['input_sha256'],ledger=str(self.ledger),round_id='mock',task_id='mock',
                       cost_basis='MOCK TRANSPORT ONLY',reserve_usd='.5',task_limit_usd='1.5',round_limit_usd='2',
                       total_limit_usd='2',budget_policy=str(self.policy_path))
        self.save_auth()
        self.args=SimpleNamespace(plan=self.planpath,original=self.source,job=self.job,reference=None,config=None,
                                  output=self.root/'provider',authorization=self.authpath,ledger=self.ledger)
        self.network=patch('urllib.request.build_opener',side_effect=AssertionError('Unexpected network'))
        self.network.start();self.addCleanup(self.network.stop)

    def save_auth(self):
        self.policy_path.write_text(json.dumps(self.policy))
        self.auth['budget_policy_sha256']=ccd.digest(self.policy_path.read_bytes())
        self.authpath.write_text(json.dumps(self.auth))

    def reserve(self):return api.reserve(self.authpath,self.ledger,self.plan,provider='gemini')

    def payload(self, data=None):
        return {'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'mock'},
                  {'inlineData':{'mimeType':'image/png','data':base64.b64encode(data or self.source.read_bytes()).decode()}}]}}],
                'usageMetadata':{'totalTokenCount':42}}

    def request(self,payload=None,images=None):
        response=io.StringIO(json.dumps(payload or self.payload()));response.headers={'x-request-id':'mock-id'}
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=response
            result=gemini.request_image('MOCK_KEY',self.plan,images if images is not None else [ccd.canonical(self.source)[0]])
            request=opener.return_value.open.call_args.args[0]
        return result,request

    def run_mock(self,data=None,size=None):
        with patch('gemini_edit.request_image',return_value=(data or self.source.read_bytes(),
                   {'actual_size':size or [848,1264],'billing':'MOCK'})):
            return api.run(self.args,'MOCK_KEY',adapter=gemini)

    def test_plan_is_provider_bound_and_no_openai_quality(self):
        self.assertEqual(self.plan['provider'],'gemini');self.assertNotIn('quality',self.plan['settings'])
        self.assertEqual(self.plan['settings']['aspect_ratio'],'2:3')

    def test_unsupported_size_and_model_stop_before_network(self):
        with self.assertRaises(ValueError):gemini.make_plan('edit',gemini.MODELS[0],'1024x1536',original=self.source,job_path=self.job)
        with self.assertRaises(ValueError):gemini.make_plan('generate','unverified-model',scene='indoor')

    def test_synthetic_plan_does_not_accept_photos(self):
        with self.assertRaises(ValueError):gemini.make_plan('generate',gemini.MODELS[0],scene='indoor',original=self.source)
        plan=gemini.make_plan('generate',gemini.MODELS[0],scene='night')
        self.assertEqual(plan['input_sha256'],[])

    def test_reference_hash_and_order_are_bound(self):
        ref=self.root/'reference.png';Image.new('RGB',(64,64),'red').save(ref)
        job=self.root/'ref-job.json';ccd.prepare(self.source,job,reference=ref)
        plan=gemini.make_plan('edit',gemini.MODELS[0],original=self.source,job_path=job,reference=ref)
        self.assertEqual(len(plan['rgb_sha256']),2)
        Image.new('RGB',(64,64),'blue').save(ref)
        with self.assertRaises(ValueError):gemini.make_plan('edit',gemini.MODELS[0],original=self.source,job_path=job,reference=ref)

    def test_rest_contract_and_key_stays_out_of_body(self):
        (data,receipt),request=self.request()
        self.assertEqual(data,self.source.read_bytes());self.assertEqual(receipt['usage']['totalTokenCount'],42)
        self.assertTrue(request.full_url.startswith(gemini.ENDPOINT));self.assertNotIn('MOCK_KEY',request.full_url)
        body=json.loads(request.data);self.assertNotIn('MOCK_KEY',str(body))
        self.assertEqual(body['generationConfig']['imageConfig'],{'aspectRatio':'2:3','imageSize':'1K'})
        self.assertEqual(len(body['contents'][0]['parts']),2)
        self.assertEqual(request.get_header('X-goog-api-key'),'MOCK_KEY')

    def test_changed_upload_pixels_rejected(self):
        with self.assertRaises(ValueError):gemini.request_image('MOCK_KEY',self.plan,[np.zeros((1264,848,3),dtype=np.uint8)])

    def test_text_only_blocked_and_multiple_images_rejected(self):
        cases=[{'promptFeedback':{'blockReason':'SAFETY'}}, {'candidates':[]},
               {'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'no image'}]}}]}]
        multi=self.payload();multi['candidates'][0]['content']['parts'].append(multi['candidates'][0]['content']['parts'][-1]);cases.append(multi)
        stopped=self.payload();stopped['candidates'][0]['finishReason']='MAX_TOKENS';cases.append(stopped)
        for case in cases:
            with self.subTest(case=case),self.assertRaises(ValueError):self.request(case)

    def test_thought_images_not_delivered(self):
        value=self.payload();value['candidates'][0]['content']['parts'].insert(0,{'thought':True,'inlineData':{'mimeType':'image/png','data':'invalid'}})
        self.assertEqual(self.request(value)[0][0],self.source.read_bytes())

    def test_invalid_png_and_mime_rejected(self):
        value=self.payload(b'not a png')
        with self.assertRaises(OSError):self.request(value)
        value=self.payload();value['candidates'][0]['content']['parts'][-1]['inlineData']['mimeType']='image/jpeg'
        with self.assertRaises(ValueError):self.request(value)

    def test_openai_authorization_cannot_pay_gemini(self):
        self.auth['provider']='openai';self.save_auth()
        with self.assertRaises(ValueError):self.reserve()
        self.assertFalse(self.ledger.exists())

    def test_gemini_requires_separate_policy(self):
        self.auth.pop('budget_policy');self.save_auth()
        with self.assertRaises(ValueError):self.reserve()
        self.assertFalse(self.ledger.exists())

    def test_policy_provider_and_expiry_enforced(self):
        self.policy['provider']='openai';self.save_auth()
        with self.assertRaises(ValueError):self.reserve()
        self.policy['provider']='gemini';self.policy['expires_at']='2000-01-01T00:00:00+00:00';self.save_auth()
        with self.assertRaises(ValueError):self.reserve()

    def test_tampered_plan_rejected_before_reservation(self):
        value=dict(self.plan,prompt='changed');self.planpath.write_text(json.dumps(value))
        with self.assertRaises(ValueError):api.run(self.args,'MOCK_KEY',adapter=gemini)
        self.assertFalse(self.ledger.exists());self.assertFalse(self.args.output.exists())

    def test_three_attempts_stay_bounded(self):
        for _ in range(3):self.reserve()
        with self.assertRaises(ValueError):self.reserve()
        self.assertEqual(len(self.ledger.read_text().splitlines()),3)

    def test_provider_ledger_cannot_be_relabelled(self):
        self.reserve();entry=json.loads(self.ledger.read_text());entry.pop('provider');self.ledger.write_text(json.dumps(entry)+'\n')
        with self.assertRaises(ValueError):self.reserve()

    def test_size_mismatch_keeps_candidate_failed_without_resize(self):
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(self.run_mock(size=[1024,1024]),1)
        record=ccd.read_json(self.args.output/'receipt.json')
        self.assertEqual(record['status'],'FAILED');self.assertTrue((self.args.output/'candidate.png').exists())
        self.assertEqual(len(self.ledger.read_text().splitlines()),1)

    def test_transport_failure_holds_reserve_and_records_time(self):
        with patch('gemini_edit.request_image',side_effect=TimeoutError('mock')),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(api.run(self.args,'MOCK_KEY',adapter=gemini),1)
        record=ccd.read_json(self.args.output/'receipt.json')
        self.assertEqual(record['provider'],'gemini');self.assertIn('provider_seconds',record)
        self.assertEqual(len(self.ledger.read_text().splitlines()),1)

    def test_receipt_to_shared_workflow_and_numeric_check(self):
        state=self.root/'state.json';workflow.start(state,self.source,self.job,'mock',self.ledger)
        workflow.begin(state,self.job,'gemini');self.assertEqual(self.run_mock(),0)
        receipt=self.args.output/'receipt.json';wrong=ccd.read_json(receipt);wrong['provider']='openai'
        wrongpath=self.root/'wrong.json';ccd.write_json(wrongpath,wrong)
        with self.assertRaises(ValueError):workflow.attach(state,self.args.output/'candidate.png',self.root/'out',receipt=wrongpath)
        with contextlib.redirect_stdout(io.StringIO()):workflow.attach(state,self.args.output/'candidate.png',self.root/'out',receipt=receipt)
        self.assertEqual(workflow.read(state)['status'],'REVIEW_PENDING')
        self.assertNotIn('MOCK_KEY',receipt.read_text())

    def test_failed_receipt_cannot_enter_shared_delivery(self):
        state=self.root/'state.json';workflow.start(state,self.source,self.job,'mock',self.ledger)
        workflow.begin(state,self.job,'gemini');self.assertEqual(self.run_mock(),0)
        receipt=self.args.output/'receipt.json';record=ccd.read_json(receipt);record['status']='FAILED'
        receipt.write_text(json.dumps(record))
        with self.assertRaises(ValueError):workflow.attach(state,self.args.output/'candidate.png',self.root/'out',receipt=receipt)
        self.assertFalse((self.root/'out').exists())

    def test_both_strict_modes_keep_local_guarantees(self):
        for mode in ('face-grain','pixel-exact'):
            with self.subTest(mode=mode):
                job=self.root/(mode+'.json');ccd.prepare(self.source,job,updates={'face_mode':mode,'skin_tone':'original'})
                plan=gemini.make_plan('edit',gemini.MODELS[0],original=self.source,job_path=job)
                self.assertIn('original',plan['prompt'].lower())
                mask=self.root/(mode+'-mask.png');core=np.zeros((1264,848),dtype=np.uint8);core[120:1100,120:700]=255;Image.fromarray(core).save(mask)
                out=self.root/mode
                with contextlib.redirect_stdout(io.StringIO()):
                    ccd.finish(SimpleNamespace(original=self.source,styled=self.source,job=job,mask=mask,reviewed=True,jpeg=False,output=out,keep_capture_time=False))
                run=subprocess.run([sys.executable,'-B',str(Path(ccd.__file__)),'verify',str(self.source),str(self.source),str(job),str(out/'master.png'),'--mask',str(mask)],capture_output=True)
                self.assertEqual(run.returncode,0,run.stderr)
                if mode=='pixel-exact':self.assertTrue(np.array_equal(ccd.canonical(self.source)[0][core==255],ccd.canonical(out/'master.png')[0][core==255]))

    def test_route_and_dispatch_preserve_explicit_provider(self):
        result=ccd.select_provider(provider='gemini',model=gemini.MODELS[0],available=['gemini:'+gemini.MODELS[0]])
        self.assertEqual(result['selected']['provider'],'gemini');self.assertFalse(result['execution_authorized'])
        with patch('openai_edit.main',return_value=7) as old:self.assertEqual(image_api.main(['--provider','openai','--help']),7);old.assert_called_once_with(['--help'])

    def test_cli_planning_works_without_key_or_network(self):
        path=self.root/'cli-plan.json'
        result=subprocess.run([sys.executable,'-B',str(Path(image_api.__file__)),'--provider','gemini','plan-generate','indoor',str(path),'--model',gemini.MODELS[0]],capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(ccd.read_json(path)['provider'],'gemini')


if __name__=='__main__':unittest.main()
