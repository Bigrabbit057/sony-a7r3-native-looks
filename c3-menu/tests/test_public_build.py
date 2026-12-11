"""Portable-publication checks; does not access USB or emulate a complete ISP."""
import copy,json,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build

class PublicBuild(unittest.TestCase):
    def test_exact_five_recipe_packets(self):
        docs=[build.read(build.ROOT/'recipes'/(c+'.json')) for c in build.CODES]
        raw=bytes(2056)+b''.join(build.recipe_packet(d,i) for i,d in enumerate(docs,1))
        ref=build.read(build.ROOT/'reference/accepted-artifacts.json')
        self.assertEqual(len(raw),12336)
        self.assertEqual(build.sha(raw),ref['recipe_sha256'])
        for i,d in enumerate(docs,1):
            p=raw[2056*i:2056*(i+1)]
            self.assertEqual(struct.unpack_from('<4I',p),(i,13,0,1))
            self.assertEqual(list(struct.unpack_from('<96I',p,52)),d['gamma_u10'])
            self.assertEqual(p[436:].hex(),d['packed_grid_hex'])

    def test_invalid_recipes_rejected(self):
        source=build.read(build.ROOT/'recipes/cc.json')
        for kind in ('slot','gamma','matrix','grid','packed'):
            d=copy.deepcopy(source)
            if kind=='slot':d['slot']=6
            if kind=='gamma':d['gamma_u10'][1]=0
            if kind=='matrix':d['native_matrix'][0][0]=5000
            if kind=='grid':d['grid_absolute'][0][0]=64
            if kind=='packed':d['packed_grid_hex']='ff'*1620
            with self.subTest(kind=kind),self.assertRaises(ValueError):build.recipe_packet(d,1)

    def test_accepted_source_preserved(self):
        ref=build.read(build.ROOT/'reference/accepted-artifacts.json')
        for name,digest in ref['source_sha256'].items():
            with self.subTest(path=name):self.assertEqual(build.sha((build.ROOT/name).read_bytes()),digest)

    def test_no_pin_dump_in_public_inputs(self):
        layout=build.read(build.ROOT/'reference/boot-layout.json')
        self.assertEqual(len(layout['pins']),28)
        for pin in layout['pins']:
            self.assertNotIn('hex',pin)
            self.assertEqual(len(pin['sha256']),64)
        self.assertEqual({p.stem for p in (build.ROOT/'recipes').glob('*.json')},set(build.CODES))

    def test_built_runtime_matches_accepted_sections(self):
        report_path=build.ROOT/'build/build-report.json'
        if not report_path.exists():self.skipTest('Run build.py first for compiled artifact comparison')
        report=build.read(report_path)
        for name,ok in report['matches_accepted_runtime'].items():
            with self.subTest(artifact=name):
                self.assertTrue(ok)
                if name!='recipes.bin':
                    expected=build.read(build.ROOT/'reference/accepted-artifacts.json')['artifacts'][name]['sections']
                    self.assertEqual(build.allocated_sections(build.ROOT/'build'/name),expected)
        for name,data in report['files'].items():self.assertEqual(build.sha((build.ROOT/'build'/name).read_bytes()),data['sha256'])

if __name__=='__main__':unittest.main()
