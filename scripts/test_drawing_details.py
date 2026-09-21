"""Regression tests reject missing details, wrong motion and glass occlusion."""
import copy
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from drawing_checks import check_drawings
from projection import load_snapshot, ROOT


class DrawingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout=json.loads((ROOT/'data/layout.json').read_text(encoding='utf-8'))
        cls.snapshot=load_snapshot()
        cls.figures=json.loads((ROOT/'reports/drawing_index.json').read_text(encoding='utf-8'))

    def test_current_geometry_and_coverage(self):
        self.assertEqual(check_drawings(ROOT,self.layout,self.snapshot,self.figures)['errors'],[])
        for c in self.snapshot['components']:
            if c['owner'] in self.layout['furniture']:self.assertEqual(c['assembly'],c['owner'])

    def mutation(self, mutate):
        tree=ET.parse(ROOT/'drawings/svg/01-furniture.svg');mutate(tree.getroot())
        with tempfile.TemporaryDirectory() as path:
            root=Path(path);(root/'drawings/svg').mkdir(parents=True)
            tree.write(root/'drawings/svg/01-furniture.svg',encoding='utf-8')
            return check_drawings(root,self.layout,self.snapshot,[('01-furniture.svg','test')])['errors']

    def test_sliding_rotation_rejected(self):
        def mutate(root):
            for e in root.iter():
                if e.get('data-door')=='bath_door_leaf' and e.get('data-motion'):e.set('data-motion','rotation')
        self.assertTrue(any('wrong door motion' in e for e in self.mutation(mutate)))

    def test_opaque_transom_rejected(self):
        def mutate(root):
            for e in root.iter():
                if e.get('data-component')=='family_entry_main_leaf_rail_h1':e.set('fill','#000000')
        self.assertTrue(any('frame obscures glass' in e for e in self.mutation(mutate)))

    def test_missing_secondary_leaf_rejected(self):
        def mutate(root):
            for group in root.iter():
                for e in list(group):
                    if e.get('data-component')=='family_entry_secondary_leaf':group.remove(e)
        self.assertTrue(any('missing glass leaf' in e for e in self.mutation(mutate)))

    def test_wrong_leaf_width_rejected(self):
        snapshot=copy.deepcopy(self.snapshot)
        for c in snapshot['components']:
            if c['name']=='family_entry_main_leaf':c['polygon_mm']=[[x*1.02,y] for x,y in c['polygon_mm']]
        errors=check_drawings(ROOT,self.layout,snapshot,self.figures)['errors']
        self.assertTrue(any('family leaf width' in e for e in errors))

    def test_internal_component_without_sheet_rejected(self):
        snapshot=copy.deepcopy(self.snapshot);c=copy.deepcopy(next(c for c in snapshot['components'] if c['category']=='internal_support'))
        c['name']='regression_missing_internal_component';snapshot['components'].append(c)
        errors=check_drawings(ROOT,self.layout,snapshot,self.figures)['errors']
        self.assertIn('unaccounted '+c['name'],errors)


if __name__=='__main__':unittest.main()
