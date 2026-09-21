"""Numerical/geometry regressions; does not invoke Blender or any rendering."""
import copy, math, unittest
import bedroom_study as b
from bed_geometry import parts

class StudyTests(unittest.TestCase):
    def setUp(self):
        self.a=b.read('data/schedules/bedroom_solar.json')
    def test_solar_solstice_noon(self):
        summer=b.solar('2026-06-21',12,self.a);winter=b.solar('2026-12-22',12,self.a)
        self.assertAlmostEqual(summer['altitude_deg'],73.4,delta=1)
        self.assertAlmostEqual(winter['altitude_deg'],26.6,delta=1)
        self.assertLess(b.solar('2026-03-20',8,self.a)['azimuth_deg'],180)
        self.assertGreater(b.solar('2026-03-20',16,self.a)['azimuth_deg'],180)
    def test_clock_longitude(self):
        a=dict(self.a,longitude_deg=120);p=b.solar('2026-06-21',12,self.a);q=b.solar('2026-06-21',12,a)
        self.assertAlmostEqual(q['solar_minutes']-p['solar_minutes'],14)
        a=dict(self.a,utc_offset_hours=0)
        # Same instant expressed UTC: fractional-year approximation differs slightly.
        self.assertAlmostEqual(b.solar('2026-06-21',4,a)['altitude_deg'],p['altitude_deg'],delta=.02)
    def test_finite_window_backface_and_shadow(self):
        portals=[(1,0,[-500,-50,1000,100],900,1500,[0,-1])]
        p=[0,1000,500];v=[0,-1,1]
        self.assertTrue(b.sunlit(p,v,portals,[]))
        self.assertFalse(b.sunlit(p,[0,1,1],portals,[]))
        self.assertFalse(b.sunlit(p,[2,-1,1],portals,[]))
        self.assertFalse(b.sunlit(p,v,portals,[[-500,400,0,1000,100,2800]]))
        self.assertFalse(b.sunlit(p,[0,-1,.1],portals,[]))
    def test_bay_ledge_and_return(self):
        d=b.read('data/layout.json');s=b.read('data/style3d.json');sol,ports=b.architecture(d,s)
        self.assertEqual(len(ports['B_bay']),3)
        self.assertFalse(b.sunlit([3800,4200,0],[1,0,.1],ports['B_bay'],sol))
        self.assertTrue(any(b.ray_box([4100,4200,500],[0,0,1],q) is not None for q in sol))
    def test_cardinal_bed(self):
        for head,box in [('north',[0,0,1200,2000]),('south',[0,0,1200,2000]),('east',[0,0,2000,1200]),('west',[0,0,2000,1200])]:
            p=parts(box,head);h=p['headboard'];pill=p['pillow0']
            self.assertEqual(h[2]*h[3],1200*80)
            self.assertTrue(b.inside(b.center(pill),box))
            self.assertEqual(pill[2]*pill[3],480*360)
        self.assertEqual(parts([0,0,2000,1200],'east')['headboard'][0],1920)
    def test_detour_and_turn(self):
        bounds=[[0,0,3000,3000]];obs=[[1200,500,600,1800]]
        self.assertIsNotNone(b.route(bounds,obs,[500,1500],[2500,1500],500))
        self.assertIsNone(b.route(bounds,obs,[500,1500],[2500,1500],900))
        # The direct line fails, but 500 can turn around the north end.
        p=b.route(bounds,obs,[500,1500],[2500,1500],500)
        self.assertGreater(max(q[1] for q in p),2300)
    def test_frame_and_state_change(self):
        bounds=[[0,0,2000,2000]];bed=[0,0,1000,1400]
        self.assertIsNotNone(b.route(bounds,[bed],[1300,300],[1300,1700],500))
        self.assertIsNone(b.route(bounds,[bed,[1000,800,1000,400]],[1300,300],[1300,1700],500))
        self.assertEqual(b.expand(bed,50),[-50,-50,1100,1500])
    def test_candidates_isolated_and_dimensions(self):
        d=b.read('data/layout.json');before=copy.deepcopy(d)
        for key,c in d['bedroom_study']['candidates'].items():
            f=b.state(d,c);r=c['room'];bed=f['bed'+r]
            self.assertEqual(sorted(bed['box'][2:]),sorted(d['furniture']['bed'+r]['mattress_size_mm']))
            name={'A':'entry_wardrobe','B':'wardrobeB','D':'wardrobeD'}[r]
            self.assertEqual(sorted(f[name]['box'][2:]),sorted(d['bedroom_study']['before_furniture'][name]['box'][2:]))
        self.assertEqual(d,before)
    def test_doorway_alternate_entry(self):
        d=b.read('data/layout.json');c=b.check_candidate(d,dict(d['bedroom_study']['candidates']['D_rotate'],id='D_rotate'),self.a)
        v=next(v for v in c['routes'] if v['frame_mm']==50 and v['state']=='关闭' and v['target']=='窗帘')
        self.assertEqual(v['width_lower_mm'],550)
        self.assertTrue(v['path'])
    def test_child_combination_all_chair_states(self):
        d=b.read('data/layout.json');c=b.check_candidate(d,dict(d['bedroom_study']['candidates']['B_combined'],id='B_combined'),self.a)
        self.assertFalse(c['fixed_hits']);self.assertFalse(c['door_sweep_hits'])
        for state in ('收拢','就座','拉出'):
            for target in ('窗帘','照护'):
                v=next(v for v in c['routes'] if v['frame_mm']==50 and v['state']==state and v['target']==target)
                self.assertGreaterEqual(v['width_lower_mm'],650)
                self.assertFalse(v['frame_hits'])

    def test_adopted_layout_capacity_and_clearance(self):
        from wardrobe_geometry import capacity
        d=b.read('data/layout.json');f=d['furniture'];rows=capacity(f)
        self.assertEqual([sum(v[k] for v in rows) for k in ('net_mm','hanging_mm','rail_mm')],[2132,1628,2442])
        self.assertEqual(sum(v['drawers'] for v in rows),3)
        self.assertEqual(f['master_narrow']['front'],'east')
        self.assertEqual(f['bedB']['head_direction'],'west')
        self.assertEqual(d['accessories']['B_head_shelf']['box'][2:],[120,700])
        self.assertEqual(d['accessories']['B_head_shelf']['z'],1100)
        self.assertEqual(f['bedA'],d['bedroom_study']['before_furniture']['bedA'])
        self.assertEqual(f['child_desk'],d['bedroom_study']['before_furniture']['child_desk'])
        self.assertEqual(f['bedD'],d['bedroom_study']['before_furniture']['bedD'])
        self.assertEqual(f['wardrobeD'],d['bedroom_study']['before_furniture']['wardrobeD'])
        expanded=b.expand(f['bedA']['box'],100)
        self.assertEqual(expanded[0]-sum(f['A_bedside_west']['box'][i] for i in (0,2)),20)
        self.assertEqual(f['A_bedside_east']['box'][0]-expanded[0]-expanded[2],20)
        for room in 'AB':
            c=b.check_candidate(d,dict(id=room+'_current',room=room,label='当前'),self.a)
            self.assertFalse(c['fixed_hits']);self.assertFalse(c['door_sweep_hits'])
            self.assertTrue(all(not v['frame_hits'] for v in c['routes']))
            if room=='B':
                for v in c['routes']:
                    if v['frame_mm']==50 and v['state'] in ('收拢','就座','拉出') and v['target'] in ('窗帘','照护'):
                        self.assertGreaterEqual(v['width_lower_mm'],650)

if __name__=='__main__':unittest.main()
