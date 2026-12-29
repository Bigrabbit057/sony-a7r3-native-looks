"""Portable-publication checks; does not access USB or emulate a complete ISP."""
import copy,json,struct,sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build
import verify_bank

class PublicBuild(unittest.TestCase):
    def test_exact_seven_recipe_packets(self):
        docs=[build.read(build.ROOT/'recipes'/(c+'.json')) for c in build.CODES]
        raw=bytes(2056)+b''.join(build.recipe_packet(d,i) for i,d in enumerate(docs,1))
        ref=build.read(build.ROOT/'reference/accepted-artifacts.json')
        self.assertEqual(len(raw),16448)
        self.assertEqual(raw,build.recipe_bank())
        self.assertEqual(build.sha(raw[:6*2056]),'0ae1670a9c9327b7436ed006a04917949954b95f0b8e359b72304a4263b99c42')
        self.assertEqual(build.sha(raw[7*2056:]),'10fb76a8b2e5562c3f6ade8853178aee318f34969f8b820f227a12c9bee0f244')
        self.assertEqual([docs[-1]['gamma_u10'][i] for i in (0,-1)],[19,915])
        self.assertEqual(build.sha(raw),ref['recipe_sha256'])
        for i,d in enumerate(docs,1):
            p=raw[2056*i:2056*(i+1)]
            self.assertEqual(struct.unpack_from('<4I',p),(i,13,0,1))
            self.assertEqual(list(struct.unpack_from('<96I',p,52)),d['gamma_u10'])
            self.assertEqual(p[436:].hex(),d['packed_grid_hex'])

    def test_invalid_recipes_rejected(self):
        source=build.read(build.ROOT/'recipes/cc.json')
        for kind in ('slot','gamma','matrix','grid','packed','stale_grid','stale_packed'):
            d=copy.deepcopy(source)
            if kind=='slot':d['slot']=6
            if kind=='gamma':d['gamma_u10'][1]=0
            if kind=='matrix':d['native_matrix'][0][0]=5000
            if kind=='grid':d['grid_absolute'][0][0]=64
            if kind=='packed':d['packed_grid_hex']='ff'*1620
            if kind=='stale_grid':d['grid_absolute'][0][0]^=1
            if kind=='stale_packed':d['packed_grid_hex']='00'*1620
            with self.subTest(kind=kind),self.assertRaises(ValueError):build.recipe_packet(d,1)

    def test_public_user_example(self):
        example=build.read(build.ROOT/'recipes/user.json')
        cc=build.read(build.ROOT/'recipes/cc.json')
        for key in ('native_matrix','grid_absolute','packed_grid_hex'):
            self.assertEqual(example[key],cc[key])
        self.assertEqual(example['gamma_u10'],build.read(build.ROOT/'recipes/grp.json')['gamma_u10'])

    def test_local_recipe_can_change_only_slot_6(self):
        public=build.recipe_bank()
        recipe=build.read(build.ROOT/'recipes/rvp.json')
        draft={k:recipe[k] for k in ('native_matrix','grid_absolute','gamma_u10')}
        draft.update(schema='r3-recipe-lab-hsl-draft/2',slot=7)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'local.json'
            for source in (recipe,draft):
                path.write_text(json.dumps(source),encoding='utf-8-sig')
                local=build.recipe_bank(path)
                self.assertEqual(local[6*2056:6*2056+4],struct.pack('<I',6))
                self.assertEqual(local[6*2056+4:7*2056],public[2*2056+4:3*2056])
                self.assertTrue(verify_bank.compare(local,path)['matches'])
                self.assertEqual(verify_bank.compare(local)['different_slots'],[{'slot':6,'code':'USER'}])
        with self.assertRaises(ValueError):build.recipe_packet(draft,7,user=True)
        with self.assertRaises(ValueError):build.recipe_packet(draft,8)

    def test_bank_rejects_truncation_extra_bytes_and_wrong_gold(self):
        bank=build.recipe_bank()
        for data in (bank[:-1],bank+b'X',bank[:-1]+b'X'):
            self.assertFalse(verify_bank.compare(data)['matches'])
        self.assertEqual(verify_bank.compare(bank[:-1])['different_slots'],[{'slot':7,'code':'GOLD200'}])

    def test_menu_and_selector_limits(self):
        ui=(build.ROOT/'src/ui/overlay_selection.inc').read_text(encoding='utf8')
        self.assertIn('selection_cursor<4?0:selection_cursor-3',ui)
        self.assertIn('(selection_cursor+7)%8',ui)
        self.assertIn('(selection_cursor+1)%8',ui)
        self.assertIn('"> USER COLOR"',ui)
        self.assertIn('"> GOLD 200"',ui)
        self.assertIn('bank_rx.sel > 7u',(build.ROOT/'src/backend/gamma_core.c').read_text(encoding='utf8'))
        self.assertIn("argv[3][0]<='7'",(build.ROOT/'src/backend/control.c').read_text(encoding='utf8'))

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
        self.assertFalse(report['camera_accessed'])
        self.assertFalse(report['user_override'])
        self.assertTrue({'backend.ko','control.elf','ui.so','recipes.bin'} <= set(report['matches_accepted_runtime']))
        self.assertEqual((build.ROOT/'build/recipes.bin').read_bytes(),build.recipe_bank())
        for name,ok in report['matches_accepted_runtime'].items():
            with self.subTest(artifact=name):
                self.assertTrue(ok)
                if name!='recipes.bin':
                    expected=build.read(build.ROOT/'reference/accepted-artifacts.json')['artifacts'][name]['sections']
                    self.assertEqual(build.allocated_sections(build.ROOT/'build'/name),expected)
        for name,data in report['files'].items():self.assertEqual(build.sha((build.ROOT/'build'/name).read_bytes()),data['sha256'])

if __name__=='__main__':unittest.main()
