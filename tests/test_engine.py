from unittest import TestCase
from tempfile import TemporaryDirectory
from shutil import copytree
from pathlib import Path
from engine import simulate, DATA

def scenario(**kwargs):
    return {r['id']:r for r in simulate(**kwargs)['nodes']}

class EngineTests(TestCase):
    def test_clean(self):
        self.assertTrue(all(not n['late'] and n['slip']==0 for n in scenario(delay=0).values()))

    def test_delay(self):
        r=scenario()
        self.assertEqual([r['SHIP-'+k]['late'] for k in 'ABC'], [9,4,0])
        self.assertEqual(r['SHIP-A']['path'],['PO-71','DRIVE','CELL','SOAK','SHIP-A'])

    def test_float(self):
        self.assertEqual(scenario(delay=5)['SHIP-A']['late'],0)

    def test_hold(self):
        r=scenario(hold=True)
        self.assertIsNone(r['SHIP-A']['forecast'])
        self.assertEqual(r['SHIP-B']['late'],4)
        self.assertEqual(r['SHIP-C']['slip'],0)

    def test_no_mutation(self):
        base=simulate(delay=0)
        simulate(hold=True)
        self.assertEqual(base,simulate(delay=0))

    def test_other_order(self):
        self.assertEqual(scenario(po='PO-82')['SHIP-B']['slip'],0)

    def test_invalid(self):
        for kw in [dict(delay=-1),dict(delay=61),dict(po='unknown'),dict(hold='false')]:
            with self.assertRaises(ValueError):
                simulate(**kw)

    def test_bad_links(self):
        for link in ['CELL,FRAME','ZZ,CELL','CELL,SOAK']:
            with TemporaryDirectory() as tmp:
                root=copytree(DATA,Path(tmp)/'data')
                with (root/'dependencies.csv').open('a') as f:
                    f.write(link+'\n')
                with self.assertRaises(ValueError):
                    simulate(root=root)
