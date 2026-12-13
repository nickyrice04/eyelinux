#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline battery schedule, workload and integrity tests. No device access."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'battery'), str(HERE)]
import journey
import short
import study
from test_desktop import meter
from test_match import dump
from importlib.util import spec_from_file_location, module_from_spec

# Other benchmark families also supply a compare.py.
spec = spec_from_file_location('battery_compare', HERE/'battery/compare.py')
comparison = module_from_spec(spec)
spec.loader.exec_module(comparison)


def environment(t):
    return dict(t=t, event='env', ac=False, mode=0, percent=95, chip='Apple M5 Max',
                os='mock', build='mock', clang='mock', python='mock', page_size=16384)


def timeline():
    events = [dict(event='open', t=1, interval=1, ceiling=85), environment(2),
              dict(event='plan', name='battery90', source='battery', t=2,
                   clip=journey.CLIP, duration=5400),
              dict(event='begin', t=4)]
    t = 4
    for name,length in journey.PLAN:
        events.append(dict(event='phase', name=name, t=t, start=t, budget=length))
        if name in ('build','mixed'):
            step = 30 if name == 'build' else 60
            tasks = [(f'{name}-{j+1:02}', t+j*step, step-5) for j in range(length//step)]
        elif name in ('web','video','seymour'):
            tasks = [(name, t, length-2)]
        else:
            tasks = []
        for label, begin, duration in tasks:
            events.extend([dict(event='launch', name=label, t=begin),
                           dict(event='done', name=label, t=begin+duration,
                                start=begin, end=begin+duration, code=0)])
        t += length
    events.extend([dict(event='finish', t=t, start=4, end=t),environment(t+2),dict(event='close',t=t+3)])
    return events, [meter(i,0) for i in range(1,t+4)]


def page(kind):
    return [dict(kind=kind, elapsed=t, final=t==55, ok=True, hidden=0,
                 width=1440, height=810, dpr=2, frames=60*t, stalls=0,
                 distance=d if kind=='web' else 0, callbacks=t*30, loops=t//12,
                 maxGap=17, videoWidth=3840, videoHeight=2160, total=t*30,
                 drops=0, mediaTime=t%12)
            for t,d in [(0,0),(15,8000),(30,16000),(45,24000),(55,30000)]]


def pulse():
    h = dict(type='pace',version=1,hz=120,seconds=45,backend='vulkan',workers=1,
             chains=4,bytes=4194304,policy='default',gpu_checks=[1726645945,1933756980],
             begin_ns=10**10,cpu_checks=[2494026416,2328116563,2176839755,516670331,
                                        4113660931,493763133,3109234379,3328982043])
    rows = [dict(type='rate',s=i,t_ns=(10+i)*10**9,dt_ns=10**9,ticks=119,
                 skipped=1,blocks=123,miss=2) for i in range(1,46)]
    f = dict(type='complete',serviced=5355,blocks=5535,chains=21420,skipped=45,miss=90,
             elapsed_ns=45*10**9,wakeup_us=[2,3,4,5],response_us=[5,6,7,8],gpu_host_us=[2,3,4,5])
    return [h,*rows,f]


class Battery(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_plan(self):
        e,s = timeline()
        before,a,b,phases,jobs = study.validate_trace(e,s)
        self.assertEqual((b-a,len(phases),len(jobs)),(5400,7,33))
        self.assertEqual(len(study.profile(s,[r['t'] for r in s],a,90)),90)
        for item, key, value in [(e[-3],'end',5403),(s[500],'ac',1),(s[50],'capacity_pct',39),
                                  (s[234],'screen_asleep',1),(s[87],'TCMb',85),
                                  (e[2],'clip','x'),(phases[-1],'budget',598),
                                  (jobs['mixed-01'],'code',2),(jobs['web'],'end',1806),
                                  (e[-2],'mode',2),(s[391],'external',1),(s[721],'brightness',.1)]:
            old = item[key]
            item[key] = value
            with self.assertRaises(ValueError, msg=key):
                study.validate_trace(e,s)
            item[key] = old
        with self.assertRaises(ValueError):
            study.validate_trace(e,s[:300]+s[303:])

    def test_gauge(self):
        samples = [dict(meter(i,0), pack_V=12, pack_A=-1-i%2) for i in range(20)]
        self.assertAlmostEqual(study.section(samples,2.25,12.25)['pack_Wh'],18*10/3600)
        for invalid in (None,1,float('nan')):
            samples[6]['pack_A']=invalid
            self.assertIsNone(study.section(samples,2.25,12.25)['pack_Wh'])
        flat = [meter(i,0) for i in range(20)]
        self.assertIsNone(study.section(flat,2,12)['pack_Wh'])

    def test_visible_web_and_video(self):
        self.assertEqual(study.browser(page('web'),'web',55)['scroll_css_px'],30000)
        data = page('video')
        self.assertEqual(study.browser(data,'video',55)['frame_callbacks_s'],30)
        data[-1]['total']=35
        self.assertNotIn('quality_dropped',study.browser(data,'video',55))
        for key, value in [('hidden',1), ('width',720), ('ok',False), ('final',False),
                           ('callbacks',0),('videoHeight',1080), ('elapsed',51),('drops',58)]:
            altered = page('video')
            altered[-1][key] = value
            if key=='drops':
                altered[-1]['total'] = 10
            with self.assertRaises(ValueError, msg=key):
                study.browser(altered,'video',55)
        broken = page('web')
        broken[-1]['distance']=25000
        with self.assertRaises(ValueError):
            study.browser(broken,'web',55)

    def test_checked_build(self):
        row = dict(type='build',compiler='cc',cpu='-mcpu=native',
                   sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in study.cycle.SOURCES},
                   checks=study.cycle.TESTS, begin_ns=10**9,lap_ns=[10**8]*4,
                   test_ns=1400000000,end_ns=1500000000)
        job = dict(start=.9,end=1.6)
        self.assertAlmostEqual(study.build([row],job,False)['compile_s'],.4)
        row['sources'].pop('membench.c')
        with self.assertRaises(ValueError):
            study.build([row],job,False)

    def test_pairs(self):
        order = study.inference.ORDER
        self.assertEqual(len(order),56)
        self.assertEqual(sum(order[i:i+2]==(4,1) for i in range(0,56,2)),14)
        s = [meter(i,0) for i in range(925)]
        times = list(range(len(s)))
        setup = dict(type='setup', revision=study.stride.MANIFEST['revision'],
                     pad_decode=True,lexical='mmap',layers=40,load_ns=2*10**9)
        data = [setup]
        for i,k in enumerate((4,*order)):
            t = 30+15*i
            data.append(dict(type='case',rep=i-1,stride=k,input_sha256=study.stride.IN,
                             output_sha256=study.stride.OUT,async_calls_per_step=39//k,batch=1,
                             prompt_tokens=128,cached_tokens=0,tokens_per_lane=64,begin_ns=t*10**9,
                             end_ns=(t+1)*10**9,end_to_end_s=1,first_token_ms=30,
                             decode_aggregate_tps=64 if k==1 else 62))
        data.append(dict(type='complete',cases=56,tokens=3584))
        job = dict(start=10,end=879)
        report = study.model(data,job,10,s,times)
        self.assertEqual(report['paired_1_minus_4']['decode_tps']['positive'],28)
        data[1]['output_sha256']='bad warm-up'
        with self.assertRaises(ValueError):
            study.model(data,job,10,s,times)

    def test_linux_period(self):
        env = dict(event='env', kernel='test', os='linux', mode='as-found', ac=False)
        events = [dict(event='open',interval=1,ceiling=85),env,
                  dict(event='begin',protocol='battery60',name='mixed',t=9),
                  dict(event='launch',name='part0',t=9),
                  dict(event='done',name='part0',start=9,end=56,code=0),
                  dict(event='finish',t=69),env,dict(event='close')]
        samples = [dict(meter(i,0),guard='ilinux-thermald',daemon_C=52,cap_mhz=3700,
                        discharging=1) for i in range(1,72)]
        dump(self.root/'events.jsonl',events)
        dump(self.root/'samples.jsonl',samples)
        dump(self.root/'part0.out',pulse())
        report = short.summarize(self.root)
        self.assertEqual(report['work'][0]['late_or_skipped_pct'],2.5)
        self.assertEqual(report['total']['seconds'],60)
        for k,v in [('discharging',0),('brightness',.3),('guard','bad'),('daemon_C',85)]:
            damaged = samples.copy()
            damaged[35] = dict(samples[35],**{k:v})
            dump(self.root/'samples.jsonl',damaged)
            with self.assertRaises(ValueError, msg=k):
                short.summarize(self.root)

    def test_live_stop(self):
        with journey.interrupted(), patch('measure.clock',return_value=10):
            session = short.Panel(self.root/'run',['unused'],interval_ms=1000)
            try:
                session.latest = {}
                session.check_sample(meter(10,0))
                session.latest = meter(10,0)
                with self.assertRaises(ValueError):
                    session.check_sample(dict(meter(10,0),brightness=.3))
                with self.assertRaises(RuntimeError):
                    session.check_sample(meter(10,1))
            finally:
                session.close()

    def test_compare(self):
        a = dict(protocol='battery60',kind='quiet',os='linux',middle_W=14,
                 total=dict(brightness_median=.5,system_J=840,peak_C=55))
        b = dict(a,middle_W=16)
        ref = dict(protocol=1,seconds=5400,source='battery',reference60={
            'quiet':{k:dict(median=v,n=15) for k,v in comparison.metrics(a).items()}})
        result = comparison.compare([a,b],ref)
        self.assertEqual(result['measures']['middle_W']['linux_minus_mac'],1)
        for group in [[a],[a,dict(b,kind='mixed')],[a,dict(b,os='macos')],
                      [a,dict(b,total=dict(b['total'],brightness_median=.1))]]:
            with self.assertRaises(ValueError):
                comparison.compare(group,ref)


if __name__ == '__main__':
    unittest.main()
