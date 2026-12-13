#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Desktop supply changes, sensor failures and balanced synthetic periods."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desktop
import linux_meter
import measure
import windows
from test_match import dump, sample


def meter(t,ac):
    return sample(t,PSTR=15+t%3,screen_asleep=0,brightness=.5,capacity_pct=84,ac=ac,
                  charging=0,external=ac,pack_V=15,pack_A=-1 if ac==0 else 0)


class Power(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)

    def test_ac_only_default(self):
        with patch.object(measure,'clock',return_value=8):
            measure.check(meter(8,1),85)
            with self.assertRaises(RuntimeError):
                measure.check(meter(8,0),85)
            for ac in (0,1):
                r=meter(8,ac)
                measure.check(r,75,expected_ac=ac)
                for supply in (1-ac,None,-1,False,2):
                    with self.assertRaises(RuntimeError):
                        measure.check(dict(r,ac=supply),75,expected_ac=ac)
                with self.assertRaises(RuntimeError):
                    measure.check(dict(r,TCMb=75),75,expected_ac=ac)

    def test_battery_qualification(self):
        r=meter(1,0)
        desktop.inspect_power(r,0)
        for key,x in [('external',1),('screen_asleep',1),('charging',1),
                      ('brightness',None),('capacity_pct',39),('capacity_pct',float('nan'))]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                desktop.inspect_power(dict(r,**{key:x}),0)
        with self.assertRaises(ValueError):
            windows.verify([r,meter(2,0)],1)

    def test_linux(self):
        root=self.path/'sys/class/power_supply'
        b=root/'system'
        b.mkdir(parents=True)
        for k,value in dict(type='Battery',scope='System',capacity=75,status='Discharging',
                            voltage_now=15100000,current_now=1100000).items():
            (b/k).write_text(str(value))
        out=linux_meter.desktop_battery(self.path)
        self.assertEqual(out,dict(capacity_pct=75,charging=0,discharging=1,pack_V=15.1,pack_A=-1.1))
        r=dict(meter(1,0),guard='ilinux-thermald')
        r.update(out)
        desktop.inspect_power(r,0)
        with self.assertRaises(ValueError):
            desktop.inspect_power(dict(r,discharging=0),0)
        c=root/'device'
        c.mkdir()
        (c/'type').write_text('Battery')
        (c/'scope').write_text('Device')
        self.assertEqual(out,linux_meter.desktop_battery(self.path))
        (c/'scope').write_text('System')
        with self.assertRaises(ValueError):
            linux_meter.desktop_battery(self.path)

    def make_run(self,ac,single=None):
        env=dict(event='env',mode=1,ac=bool(ac))
        source='ac' if ac else 'battery'
        events=[dict(event='open',interval=1,ceiling=75),env,dict(event='plan',name='desktop',source=source)]
        samples=[meter(t,ac) for t in range(420)]
        events[-1]['single']=single
        for i,k in enumerate(desktop.sequence(single)):
            name=f'{k}-{i+1}'
            t=25+i*48
            events.extend([dict(event='launch',name=name,t=t),
                           dict(event='done',name=name,start=t,end=t+45.1,tail=0)])
            if k=='quiet':
                continue
            for v in samples[t:t+46]:
                v['PSTR']+=2
            h=dict(type='pace',version=1,hz=120,seconds=45,backend='cpu',workers=0,
                   chains=0,bytes=0,policy='default',gpu_checks=[0,0],begin_ns=t*10**9,
                   cpu_checks=[2494026416,2328116563,2176839755,516670331,4113660931,
                               493763133,3109234379,3328982043])
            rows=[dict(type='rate',s=j,t_ns=(t+j)*10**9,dt_ns=10**9,ticks=120,skipped=0,
                       blocks=0,miss=0) for j in range(1,46)]
            f=dict(type='complete',serviced=5400,blocks=0,chains=0,skipped=0,miss=0,
                   elapsed_ns=45*10**9,wakeup_us=[2,3,4,5],response_us=[5,6,7,8])
            dump(self.path/(name+'.out'),[h,*rows,f])
        events.extend([env,dict(event='close')])
        dump(self.path/'events.jsonl',events)
        dump(self.path/'samples.jsonl',samples)
        return events,samples

    def test_pairs_and_rejections(self):
        for ac in (1,0):
            ev,rows=self.make_run(ac)
            v=desktop.summarize(self.path)
            self.assertAlmostEqual(v['paired_W'],2,places=12)
            self.assertEqual(len(v['periods']),8)
            self.assertEqual(not ac,'pack_discharge_p50_W' in v['periods'][0])
            rows[252]['ac']=1-ac
            with self.assertRaises(ValueError):
                desktop.conditions(ev,rows)
            rows[252]['ac']=ac
            with self.assertRaises(ValueError):
                desktop.conditions(ev[:-1],rows)
            ev[4]['end']+=1
            dump(self.path/'events.jsonl',ev)
            with self.assertRaises(ValueError):
                desktop.summarize(self.path)

    def test_short_window_is_never_a_pair(self):
        for k in ('quiet','timer'):
            self.make_run(0,k)
            d=desktop.summarize(self.path)
            self.assertEqual(d['design'],'single')
            self.assertIsNone(d['paired_W'])
            self.assertEqual(list(d['watts']),[k])
            self.assertEqual(len(d['periods']),1)
        with self.assertRaises(ValueError):
            desktop.sequence('heavy')


if __name__=='__main__':
    unittest.main()
