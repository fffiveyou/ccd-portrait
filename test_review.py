import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from PIL import Image
import ccd
import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.original = self.root/'original.png'
        self.styled = self.root/'styled.png'
        self.job = self.root/'job.json'
        self.master = self.root/'master.png'
        self.visual = self.root/'visual.json'
        self.output = self.root/'review.json'
        Image.new('RGB',(64,80),(100,110,120)).save(self.original)
        Image.new('RGB',(64,80),(125,120,115)).save(self.styled)
        job = ccd.prepare(self.original,self.job,{'face_mode':'normal'},no_reference=True)
        o,_=ccd.canonical(self.original);g,_=ccd.canonical(self.styled)
        Image.fromarray(ccd.compose(o,g,job)).save(self.master,icc_profile=ccd.SRGB)
        self.record={'schema':1,'reviewer':'test fixture, no real visual acceptance',
                     'original_sha256':ccd.digest(self.original.read_bytes()),
                     'master_sha256':ccd.digest(self.master.read_bytes()),
                     'scales':['360px','native'],
                     'checks':{key:{'status':'pass','observation':'Synthetic test assertion'} for key in review.CHECKS}}

    def run_review(self):
        self.visual.write_text(json.dumps(self.record),encoding='utf-8')
        return review.assess(self.original,self.styled,self.job,self.master,self.visual,self.output)

    def test_failure_cannot_be_overridden_by_numeric_pass(self):
        self.record['checks']['grain_softness']['status']='fail'
        result=self.run_review()
        self.assertEqual(result['numeric']['whole_image_expected_diff_pixels'],0)
        self.assertEqual(result['status'],'NOT_ACCEPTED')

    def test_uncertainty_is_not_acceptance(self):
        self.record['checks']['identity_expression']['status']='uncertain'
        self.assertEqual(self.run_review()['status'],'NOT_ACCEPTED')

    def test_stale_visual_review_rejected(self):
        Image.new('RGB',(64,80),(100,100,100)).save(self.master,icc_profile=ccd.SRGB)
        with self.assertRaises(ValueError):self.run_review()
        self.assertFalse(self.output.exists())

    def test_visual_pass_cannot_override_numeric_corruption(self):
        a=np.array(Image.open(self.master));a[0,0,0]^=1
        Image.fromarray(a).save(self.master,icc_profile=ccd.SRGB)
        self.record['master_sha256']=ccd.digest(self.master.read_bytes())
        self.assertEqual(self.run_review()['status'],'NOT_ACCEPTED')

    def test_missing_native_scale_rejected(self):
        self.record['scales']=['360px']
        with self.assertRaises(ValueError):self.run_review()

    def test_strict_requires_review_bound_to_actual_mask(self):
        self.job=self.root/'strict-job.json'
        job=ccd.prepare(self.original,self.job,{'face_mode':'pixel-exact'},no_reference=True)
        mask=self.root/'core.png'
        core=np.zeros((80,64),dtype=bool);core[15:55,15:45]=True
        Image.fromarray(core.astype('uint8')*255).save(mask)
        o,_=ccd.canonical(self.original);g,_=ccd.canonical(self.styled)
        Image.fromarray(ccd.compose(o,g,job,core)).save(self.master,icc_profile=ccd.SRGB)
        self.record['master_sha256']=ccd.digest(self.master.read_bytes())
        self.record.update(mask_reviewed=True,mask_sha256='wrong')
        self.visual.write_text(json.dumps(self.record),encoding='utf-8')
        with self.assertRaises(ValueError):
            review.assess(self.original,self.styled,self.job,self.master,self.visual,self.output,mask)
        self.record['mask_sha256']=ccd.digest(mask.read_bytes())
        self.visual.write_text(json.dumps(self.record),encoding='utf-8')
        result=review.assess(self.original,self.styled,self.job,self.master,self.visual,self.output,mask)
        self.assertEqual(result['numeric']['changed_from_original'],0)
        self.assertEqual(result['status'],'DELIVERY_PASS')

    def test_pass_does_not_authorize_publication_and_no_overwrite(self):
        result=self.run_review()
        self.assertEqual(result['status'],'DELIVERY_PASS')
        self.assertFalse(result['release_authorization'])
        with self.assertRaises(FileExistsError):self.run_review()


if __name__=='__main__':unittest.main()
