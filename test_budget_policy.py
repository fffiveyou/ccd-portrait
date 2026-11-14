"""Offline remaining-credit grants; no API calls or real ledger writes."""
import json
from pathlib import Path
import tempfile
import unittest

import ccd
import openai_edit as api


class BudgetPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = self.root / 'ledger.jsonl'
        self.authpath = self.root / 'auth.json'
        self.policy_path = self.root / 'policy.json'
        self.plan = api.make_plan('generate', 'test-only', '1024x1536', scene='indoor')
        self.auth = dict(provider='openai', approved=True,
                         plan_sha256=api.fingerprint(self.plan), input_sha256=[],
                         expires_at='2099-01-01T00:00:00+00:00', round_id='old',
                         task_id='old', cost_basis='MOCK ONLY', reserve_usd='.50',
                         task_limit_usd='1.50', round_limit_usd='2', total_limit_usd='15',
                         ledger=str(self.ledger))
        self.save_auth()
        api.reserve(self.authpath, self.ledger, self.plan)
        entries = self.entries()
        self.policy = dict(schema=1, approved=True, provider='openai',
                           expires_at='2099-01-01T00:00:00+00:00', ledger=str(self.ledger),
                           baseline_entry_count=1, baseline_sha256=api.fingerprint(entries),
                           baseline_reserved_usd='.50', remaining_spend_cap_usd='37.33')
        self.auth.update(round_id='new', task_id='new', round_limit_usd='37.33',
                         total_limit_usd='37.83', budget_policy=str(self.policy_path))
        self.save_policy()

    def entries(self):
        return [json.loads(x) for x in self.ledger.read_text().splitlines()]

    def save_auth(self):
        self.authpath.write_text(json.dumps(self.auth))

    def save_policy(self):
        self.policy_path.write_text(json.dumps(self.policy))
        self.auth['budget_policy_sha256'] = ccd.digest(self.policy_path.read_bytes())
        self.save_auth()

    def reserve(self):
        return api.reserve(self.authpath, self.ledger, self.plan)

    def test_expanded_grant_pins_hash_and_retains_prefix(self):
        before = self.entries()[0]
        self.reserve()
        self.assertEqual(self.entries()[0], before)
        self.assertEqual(self.entries()[-1]['budget_policy_sha256'], self.auth['budget_policy_sha256'])

    def test_remaining_balance_cap_across_tasks(self):
        self.auth.update(reserve_usd='37.33', task_limit_usd='37.33')
        self.save_auth(); self.reserve()
        self.auth.update(task_id='another', reserve_usd='.01'); self.save_auth()
        with self.assertRaises(ValueError): self.reserve()
        self.assertEqual(len(self.entries()), 2)

    def test_expiry_and_naive_time_rejected(self):
        for expiry in ['2000-01-01T00:00:00+00:00', '2099-01-01T00:00:00']:
            self.policy['expires_at'] = expiry; self.save_policy()
            with self.assertRaises(ValueError): self.reserve()
        self.assertEqual(len(self.entries()), 1)

    def test_hash_and_baseline_tampering_rejected(self):
        self.policy_path.write_text(self.policy_path.read_text() + ' ')
        with self.assertRaises(ValueError): self.reserve()
        self.save_policy()
        entries = self.entries(); entries[0]['reserve_usd'] = '.40'
        self.ledger.write_text(json.dumps(entries[0]) + '\n')
        with self.assertRaises(ValueError): self.reserve()

    def test_policy_cannot_be_dropped_or_changed_after_pinning(self):
        self.reserve()
        saved = dict(self.auth)
        self.auth.pop('budget_policy'); self.auth.pop('budget_policy_sha256')
        self.auth['total_limit_usd'] = '15'; self.auth['round_limit_usd'] = '15'
        self.save_auth()
        with self.assertRaises(ValueError): self.reserve()
        self.auth = saved; self.policy['remaining_spend_cap_usd'] = '38'; self.save_policy()
        with self.assertRaises(ValueError): self.reserve()

    def test_existing_attempt_limit_survives_new_policy(self):
        self.auth.update(task_id='old'); self.save_auth()
        self.reserve(); self.reserve()
        with self.assertRaises(ValueError): self.reserve()
        self.assertEqual(sum(e['task_id']=='old' for e in self.entries()), 3)

    def test_invalid_grant_and_foreign_ledger(self):
        for value in ['NaN', 'Infinity', '-1', '0']:
            self.policy['remaining_spend_cap_usd'] = value; self.save_policy()
            with self.assertRaises(ValueError): self.reserve()
        self.policy['remaining_spend_cap_usd'] = '37.33'
        self.policy['ledger'] = str(self.root/'other.jsonl'); self.save_policy()
        with self.assertRaises(ValueError): self.reserve()

    def test_prefix_length_and_declared_total_must_match(self):
        for count in [True, -1, 2]:
            self.policy['baseline_entry_count'] = count; self.save_policy()
            with self.assertRaises(ValueError): self.reserve()
        self.policy['baseline_entry_count'] = 1
        self.policy['baseline_reserved_usd'] = '.49'; self.save_policy()
        with self.assertRaises(ValueError): self.reserve()

    def test_higher_ceiling_without_policy_still_rejected(self):
        self.auth.pop('budget_policy'); self.auth.pop('budget_policy_sha256'); self.save_auth()
        with self.assertRaises(ValueError): self.reserve()

    def test_duplicate_reservations_and_lock_not_bypassed(self):
        data = self.ledger.read_text(); self.ledger.write_text(data+data)
        with self.assertRaises(ValueError): self.reserve()
        self.ledger.write_text(data)
        Path(str(self.ledger)+'.lock').write_text('busy')
        with self.assertRaises(FileExistsError): self.reserve()


if __name__ == '__main__':
    unittest.main()
