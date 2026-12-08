import json
import subprocess
import sys
import unittest
from ezstimate.capabilities import execute, manifest


class CapabilityTests(unittest.TestCase):
    def test_manifest_and_receipt(self):
        m = manifest()
        self.assertEqual(m['contract'], 'axiom-capability/1')
        self.assertEqual([op['id'] for op in m['operations']], ['quantity_breaks'])
        request = {'version':1, 'operation':'quantity_breaks', 'spec':{'quantities':[1,10], 'route':{'material_each':'20','gross_margin_percent':20,'operations':[{'process':'laser','length_mm':100,'rate_per_unit':'0.02','setup_cost':100}]}}}
        receipt = execute(request)
        self.assertTrue(set(m['operations'][0]['receipt']) <= receipt.keys())
        self.assertEqual(receipt['quotes'][1]['sell_total'], '400.00')
        raw = subprocess.check_output([sys.executable,'-m','ezstimate.capabilities'], input=json.dumps(request), text=True)
        self.assertEqual(json.loads(raw), {'ok':True, **receipt})
        self.assertEqual(json.loads(subprocess.check_output([sys.executable,'-m','ezstimate.capabilities','--capabilities'], text=True)), m)
        for bad in ({**request,'operation':'unknown'},{**request,'version':True},{**request,'unexpected':1}):
            with self.assertRaises(ValueError):
                execute(bad)
        proc = subprocess.run([sys.executable,'-m','ezstimate.capabilities'],input=b'\\xff',capture_output=True)
        self.assertEqual(proc.returncode,2)
        self.assertFalse(json.loads(proc.stdout)['ok'])
