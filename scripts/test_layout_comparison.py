"""Regression tests for changed geometry, provenance, and path validity."""
import copy
import unittest
import layout_comparison as c

class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=c.read('data/layout.json')
        cls.specs={x['id']:x for x in c.read('data/schedules/layout_comparison.json')['candidates']}

    def test_rotation_preserves_relative_geometry_and_pull_direction(self):
        d,m=c.apply_candidate(self.base,self.specs['dining_rotate'])
        for seats in (4,6):
            key=f'chair{seats}_0';t=m['transforms'][f'table{seats}']
            before=c.pull(self.base['furniture'][key]['box'],self.base['furniture'][key]['facing'])
            after=c.pull(d['furniture'][key]['box'],d['furniture'][key]['facing'])
            self.assertEqual(after,c.transform(before,t['origin'],90,-500,0))
        self.assertEqual(d['furniture']['island'],self.base['furniture']['island'])

    def test_wardrobe_preserves_capacity_beds_and_bedside_tables(self):
        d,_=c.apply_candidate(self.base,self.specs['wardrobe'])
        for key in ('bedA','A_bedside_west','A_bedside_east','master_narrow'):
            self.assertEqual(d['furniture'][key],self.base['furniture'][key])
        for key in ('net_mm','hanging_mm','rail_mm','drawers'):
            self.assertEqual(sum(x[key] for x in c.capacity(d['furniture'])),sum(x[key] for x in c.capacity(self.base['furniture'])))
        self.assertNotIn('master_filler',d['furniture'])

    def test_side_search_clears_all_declared_operation_zones(self):
        d,_=c.apply_candidate(self.base,self.specs['side'])
        b=d['furniture']['family_side_table']['box']
        self.assertEqual(b[2:],self.base['furniture']['family_side_table']['box'][2:])
        self.assertFalse(any(c.overlap(b,q) for q in c.family_zones(d).values()))

    def test_route_search_detours_and_rejects_impossible_passage(self):
        import json
        bounds=json.dumps([[0,0,3000,3000]])
        obs={'block':[1300,0,400,1800]}
        path=c.search_cached(bounds,json.dumps(list(obs.values())),(500,500),(2500,500),600)
        self.assertTrue(path)
        self.assertFalse(c.sweep_hits(path,600,obs))
        blocked=json.dumps([[1300,0,400,3000]])
        self.assertIsNone(c.search_cached(bounds,blocked,(500,500),(2500,500),600))

    def test_union_containment_rejects_shortcut_through_outside(self):
        import json
        bounds=json.dumps([[0,0,1000,3000],[0,0,3000,1000]])
        path=c.search_cached(bounds,'[]',(500,2500),(2500,500),600)
        self.assertTrue(path)
        self.assertGreaterEqual(c.length(path),4000)

    def test_expansion_keeps_appliances_and_exposes_capacity_loss(self):
        d,_=c.apply_candidate(self.base,self.specs['bath300'])
        self.assertEqual(d['parts']['dishwasher'],self.base['parts']['dishwasher'])
        self.assertEqual(d['furniture']['prep']['box'][2],500)
        self.assertEqual(d['furniture']['hob']['box'][2:],self.base['furniture']['hob']['box'][2:])
        self.assertIn([1720.0,0.0,2256.0,1250.0],d['rooms']['Kitchen'])

    def test_reroute_is_an_explicit_candidate_input_change(self):
        before=copy.deepcopy(self.base)
        d,m=c.apply_candidate(self.base,self.specs['route'])
        path=d['workflow_routes']['洗烘归柜']['points']
        self.assertLess(c.length(path),c.length(before['workflow_routes']['洗烘归柜']['points']))
        self.assertTrue(any(x['section']=='workflow_routes' for x in m['changes']))
        for width in (500,600,620):self.assertFalse(c.sweep_hits(path,width,c.obstacles(d)))
        self.assertEqual(before,self.base)

if __name__=='__main__':unittest.main()
