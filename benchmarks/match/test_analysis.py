#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Dry Linux handoffs, deliberately incomplete controls and malformed result fixtures."""
import contextlib
import json
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import measure
import dispatch
import codecs_test
import isolation
import linux
import layout_report
import readout
import paired
import phases
import display_report
from experts import report as routed
import series_report
import tiles_report as tiles
import visit
from windows import read, report


def dump(path,rows):
    path.write_text(''.join(json.dumps(x)+'\n' for x in rows))


class Temporary(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)


class Handoff(Temporary):
    def test_period_totals(self):
        from statistics import median
        rows=read(readout.REFERENCE/'periods.jsonl')
        self.assertEqual(len(rows),90)
        for (workers,chains),plan in series_report.PLANS.items():
            mac=readout.load_reference(plan)['metrics']
            values=[r for r in rows if r['plan']==plan]
            data=dict(version=1,platform='macos',plan=plan,periods=values,
                      workers=workers,chains_per_tick=chains)
            self.assertEqual(list(series_report.period_rows(data)),values)
            for k in ('late','skipped','on_time'):
                self.assertEqual(sum(r[k] for r in values),mac[k]['median'])
            for k in ('wakeup_us_p99','response_us_p99','late_or_skipped_pct',
                      'work_system_W','cycle_system_J','high_C'):
                self.assertAlmostEqual(median(r[k] for r in values),mac[k]['median'],delta=1.5e-6)
            values[-1]=dict(values[-1],scheduled=5399)
            with self.assertRaises(ValueError):
                list(series_report.period_rows(data))

    def test_shipped_references(self):
        """Every advertised group must be comparable from a source-only clone."""
        import fingerprint
        plans=[p for group in visit.GROUPS.values() for p in group]
        self.assertCountEqual(plans,(*readout.PLANS,'fingerprint'))
        self.assertEqual({p.stem for p in readout.REFERENCE.glob('*.json')},set(plans))
        for name in plans:
            with self.subTest(plan=name):
                ref=readout.load_reference(name)
                if name=='fingerprint':
                    self.assertTrue(all(fingerprint.compare(ref,ref)['equal'].values()))
                    continue
                self.assertEqual(set(ref),{'protocol','plan','system','metrics'})
                # Exercise formatting without a physical sensor or a fabricated run.
                control=dict(ref,diagnostics=dict(jobs=0,samples=0))
                with contextlib.redirect_stdout(io.StringIO()) as text:
                    readout.show(control,ref)
                results=[s for s in text.getvalue().splitlines() if s.startswith('| ')][2:]
                self.assertEqual(len(results),len(ref['metrics']))
                for row,value in zip(results,ref['metrics'].values()):
                    comparable=value['prefer']!='context' and value['median']>0
                    self.assertTrue(row.endswith(' 1.000× |' if comparable else ' — |'))

    def test_preview(self):
        for group,plans in visit.GROUPS.items():
            jobs=visit.schedule(group,'a-1',self.root)
            self.assertEqual(plans,tuple(j[0] for j in jobs))
            self.assertTrue(all(1<=j[2]<=90 for j in jobs))
        for label in ('../x','..','-name',' ','','a'*41):
            with self.assertRaises(ValueError):
                visit.schedule('pilot',label,self.root)
        with patch.object(sys,'argv',['visit.py','pilot','new']),patch.object(linux,'qualify') as q:
            with contextlib.redirect_stdout(io.StringIO()):
                visit.main()
            q.assert_not_called()

    def test_skip_existing(self):
        path=self.root/'a-priorities'
        path.symlink_to(self.root/'missing')
        with self.assertRaises(ValueError):
            visit.schedule('pilot','a',self.root)

    def test_no_further_work_after_failure(self):
        jobs=visit.schedule('pilot','a',self.root)
        for name,_,_ in jobs:
            ref=dict(system='macos',protocol=1,plan=name,metrics={'value':readout.value('W',[20])})
            (self.root/(name+'.json')).write_text(json.dumps(ref))
        with patch.object(linux,'run',side_effect=RuntimeError('hot')) as start:
            with self.assertRaises(RuntimeError),contextlib.redirect_stdout(io.StringIO()):
                visit.execute(jobs,self.root)
            self.assertEqual(start.call_count,1)
        ref['metrics']['value']['median']=21
        (self.root/(name+'.json')).write_text(json.dumps(ref))
        with patch.object(linux,'run') as start,self.assertRaises(ValueError):
            try:
                visit.execute(jobs,self.root)
            finally:
                start.assert_not_called()

    def test_video_reference(self):
        import fingerprint
        h='a'*64
        packets={k:dict(count=1,digest=h) for k in ('vcl','sei','parameter','other')}
        frame=dict(count=120,digest=h,blocks=[h]*12)
        doc=dict(protocol=1,stream=h,hash_muxer=h,bytes=1024,nals=packets,source=frame,decoded=frame)
        path=self.root/'fingerprint.json'
        path.write_text(json.dumps(doc))
        checked=readout.load_reference('fingerprint',self.root)
        self.assertTrue(all(fingerprint.compare(doc,checked)['equal'].values()))
        checked['decoded']['blocks'][3]='b'*64
        self.assertEqual(fingerprint.compare(doc,checked)['different_ten_frame_groups']['decoded'],[3])
        checked['decoded']['blocks'].pop()
        with self.assertRaises(ValueError):
            fingerprint.compare(doc,checked)

    def test_lock(self):
        with patch.object(linux,'ROOT',self.root),patch.object(linux,'OUT',self.root/'build/match'):
            with patch.object(linux.shutil,'disk_usage') as disk:
                disk.return_value.free=1<<30
                with linux.exclusive(),self.assertRaises(RuntimeError):
                    with linux.exclusive():
                        self.fail('second job was allowed')
                with linux.exclusive():
                    pass

    def test_plan_selection(self):
        with patch.object(linux,'ready') as preflight:
            for plan,name,kw in [('bad','a',{}),('cpu','a',dict(limit_min=12)),
                                ('idle','../a',{}),('idle','a',dict(gpu_stats=True)),
                                ('idle','a',dict(limit_min=91))]:
                with self.assertRaises((RuntimeError,ValueError)):
                    linux.run(plan,name,**kw)
            preflight.assert_not_called()

    def test_readout_rejects_invalid_values(self):
        for values in ([],[True],[-1],[float('nan')],[1,float('inf')]):
            with self.assertRaises(ValueError):
                readout.value('W',values)

    def test_fixed_horizon(self):
        events=[dict(event='launch',t=1,name='a'),dict(event='done',name='a',start=2,end=5),
                dict(event='launch',t=18,name='b'),dict(event='done',name='b',start=22,end=33)]
        samples=[dict(t=i,PSTR=20+i%2,TCMb=53) for i in range(38)]
        self.assertEqual(readout.fixed_horizon(events,samples),{'a':307.5,'b':307.5})
        self.assertFalse(readout.fixed_horizon(events,samples[:-1]))
        events[2]['t']=16.9
        self.assertFalse(readout.fixed_horizon(events,samples))
        events[2]['t']=18
        events[3]['end']=34.5
        self.assertFalse(readout.fixed_horizon(events,samples))

    def test_mirrored_pairs(self):
        runs=[]
        for i,tag in enumerate(paired.ORDER):
            metric=readout.value('ms',[500+i-(10 if tag=='B' else 0)],'lower')
            runs.append(dict(begin=i*10+1,end=i*10+5,conditions={'cap':1992},temp=60,
                             diagnostics=dict(brightness=[.4],screen_asleep=[0]),metrics={'time':metric}))
        r=paired.paired(runs)
        self.assertEqual(r['results']['time']['B_minus_A'],-10)
        self.assertEqual(r['results']['time']['wins'],4)
        self.assertEqual(r['cautions'],[])
        with self.assertRaises(ValueError):
            paired.paired(runs[:3]+runs[:1])
        runs[2]['conditions']['cap']=3000
        with self.assertRaises(ValueError):
            paired.paired(runs)

    def test_miss_groups(self):
        rows=[dict(late_or_skipped_pct=i,wakeup_us_p99=2*i) for i in reversed(range(30))]
        self.assertEqual(phases.period_contrast(rows)['most']['wakeup_us_p99'],49)
        self.assertEqual(phases.period_contrast(rows)['fewest']['wakeup_us_p99'],9)
        rows[10]['late_or_skipped_pct']=rows[9]['late_or_skipped_pct']
        self.assertIsNone(phases.period_contrast(rows))

    def test_clock_association(self):
        rows=[dict(bad=i,rate=i,blocks_s=50) for i in range(45)]
        low,high=phases.quarters(rows,'rate')
        self.assertEqual(low['level'],5)
        self.assertEqual(high['level'],39)
        self.assertIsNone(phases.quarters(rows,'blocks_s'))
        self.assertIsNone(phases.quarters(rows,'unknown'))

    def test_display_cadence(self):
        h=dict(event='ready',mode='passive',rate=120,fixture=tiles.fixture_hash(),check=0)
        # An OS may deliver 60 callbacks despite a 120 Hz request.
        data=[h,dict(event='start'),dict(event='end')]
        data.extend(dict(stamp=i/60,target=(i+1)/60,begin=i/60+.001,end=i/60+.003)
                    for i in range(720))
        data.append(dict(event='complete',elapsed=12,count=720))
        r=display_report.trial(data,'passive','120')
        self.assertEqual(r['before_target_hz'],60)
        data[140]['end']=data[140]['target']+.0005
        self.assertEqual(display_report.trial(data,'passive','120')['late'],1)
        data[30]['end']=15
        with self.assertRaises(ValueError):
            display_report.trial(data,'passive','120')


class Runs(Temporary):
    def install(self,n,plan,jobs):
        env=dict(event='env',os='linux',mode='as-found',ac=True,clusters=[0,6,12],page_size=16384)
        events=[dict(event='open',interval=1,ceiling=85),env,dict(event='plan',name=plan)]
        for name,a,b in jobs:
            events.extend([dict(event='launch',name=name),
                           dict(event='done',name=name,start=a,end=b,tail=0)])
        events.extend([env,dict(event='close')])
        dump(self.root/'events.jsonl',events)
        dump(self.root/'samples.jsonl',
             [dict(t=i+1,dt=1,TCMb=56,ac=1,PSTR=20+i%2,guard='ilinux-thermald',
                   daemon_C=60,cap_mhz=1992,brightness=.4) for i in range(n)])

    def test_idle(self):
        self.install(126,'idle',[('idle',3,123)])
        d=readout.extract('idle',self.root)
        self.assertEqual(d['metrics']['system_W']['median'],20.5)
        self.assertEqual(d['system'],'linux')
        self.assertNotIn(str(self.root),json.dumps(d))
        ref=dict(d,system='macos')
        visit.compare('idle',self.root,ref)
        self.assertTrue((self.root/'comparison.md').is_file())
        with self.assertRaises(ValueError):
            readout.extract('cpu',self.root)
        with self.assertRaises(ValueError),contextlib.redirect_stdout(io.StringIO()):
            readout.show(d,dict(ref,protocol=2))

    def test_steady(self):
        jobs=[(f'work-{i+1:02d}',3+i*60,48.2+i*60) for i in range(30)]
        self.install(1806,'cpu',jobs)
        for name,t,_ in jobs:
            start=t*10**9+10**8
            h=dict(type='pace',version=1,seconds=45,workers=1,policy='default',chains=0,backend='cpu',
                   bytes=0,hz=120,begin_ns=start,cpu_checks=[2494026416,2328116563,2176839755,516670331,
                   4113660931,493763133,3109234379,3328982043],gpu_checks=[0,0])
            rows=[dict(type='rate',s=i+1,t_ns=start+(i+1)*10**9,dt_ns=10**9,blocks=10,
                       ticks=119,miss=2,skipped=1) for i in range(45)]
            end=dict(type='complete',serviced=5355,skipped=45,miss=90,chains=0,elapsed_ns=45*10**9,
                     blocks=450,wakeup_us=[1,2,3,4],response_us=[100,500,9000,12000])
            dump(self.root/(name+'.out'),[h,*rows,end])
        v=series_report.aggregate(self.root)
        self.assertEqual(v['totals']['on_time'],30*45*117)
        self.assertEqual(v['totals']['cycle_system_J'],1800*20.5)
        self.assertEqual(v['median_phase'][12]['late'],60)
        self.assertEqual(len(v['median_phase']),60)
        path=self.root/'work-30.out'
        failed=read(path)
        failed[0]['policy']='background'
        dump(path,failed)
        with self.assertRaisesRegex(ValueError,'workload differs'):
            series_report.aggregate(self.root)

    def test_tiles(self):
        head=dict(event='ready',version=1,backend='vulkan',software=False,tile_bytes=4194304,
                  fixture=tiles.fixture_hash(),check=3576079247,prefixes=5,variant='drain')
        ticks=[dict(i=i,skipped=False,wake=100,response=900,stage=50,gpu_host=610,
                    thread=210,encode=100,submit=100,wait=400) for i in range(tiles.N)]
        end=dict(event='complete',elapsed_ns=10**10,serviced=tiles.N,late=0)
        trial=[head,dict(event='start'),dict(event='end'),*ticks,end]
        tiles.validate(trial,'drain')
        self.assertTrue(tiles.over_budget(dict(i=0,wake=10,response=8333344)))
        self.assertFalse(tiles.over_budget(dict(i=2,wake=10,response=8333344)))
        self.assertFalse(tiles.over_budget(dict(i=0,wake=4000000,response=10000000)))
        for override in (dict(i=2),dict(skipped=True),dict(wait=999),dict(wake=-1),
                         dict(response=10000000)):
            with self.assertRaises(ValueError):
                tiles.validate([*trial[:3],dict(ticks[0],**override),*trial[4:]],'drain')
        with self.assertRaises(ValueError):
            tiles.validate([dict(head,software=True),*trial[1:]],'drain')

    def test_layout_order_partial(self):
        with self.assertRaises(ValueError):
            layout_report.validate([dict(type='setup',rows=32768,direct='O_DIRECT',version=1),
                                    dict(type='complete',verified=True)],True)

    def test_routed_accuracy_and_order(self):
        data=[dict(type='expert',protocol=1,backend='metal',fixture=routed.digest())]
        for name,(dispatches,submits,waits) in routed.SHAPE.items():
            data.append(dict(type='correct',name=name,dispatches=dispatches,submits=submits,
                             waits=waits,rel_l2=1e-6,peak=1e-6))
        for r in range(40):
            for k in routed.ROTATION:
                data.append(dict(type='timing',name=list(routed.SHAPE)[(k+r)%8],round=r,
                                 wall=100,encode=10,submit=20,wait=60,
                                 span=80 if r>=32 else 0,sum=80 if r>=32 else 0))
        data.append(dict(type='complete',source='fixture',inputs=2,measured=256,profiled=64))
        result=routed.validate(data)
        self.assertEqual(len(result['cases']['drain']['span']),8)
        for i,change in [(1,dict(rel_l2=1)),(2,dict(waits=2)),(11,dict(span=1)),
                         (12,dict(wall=80)),(8,dict(peak=-1)),(9,dict(name='drain'))]:
            with self.assertRaises(ValueError):
                routed.validate([*data[:i],dict(data[i],**change),*data[i+1:]])

    def test_software_replay_is_never_timed(self):
        data=[dict(bench='expert-memory'),
              dict(bench='expert-replay',scope='software-check',arithmetic=True,
                   weights='fixture',weight_bytes=26738688),
              dict(type='expert',protocol=1,backend='vulkan',fixture=routed.digest())]
        for name,(dispatches,submits,waits) in routed.SHAPE.items():
            data.append(dict(type='correct',name=name,dispatches=dispatches,submits=submits,
                             waits=waits,rel_l2=1e-6,peak=1e-6))
        data.append(dict(type='complete',source='fixture',inputs=2,measured=0,profiled=0))
        routed.validate(data,smoke=True)
        with self.assertRaises(ValueError):
            routed.validate(data)


class Pipe(Temporary):
    def test_worker(self):
        result=dispatch.experiment('session',2,0)
        dispatch.validate(result,'session',2,0)
        result['requests'][6]['launch']=True
        with self.assertRaises(ValueError):
            dispatch.validate(result,'session',2,0)

    def test_changed_document(self):
        a,b=isolation.documents()
        self.assertNotEqual(a[0],b[0])
        self.assertEqual(a[1],b[1])
        self.assertEqual(a[2][1:]+a[2][:1],b[2])

    def test_frame_types(self):
        log=b''.join(f'[Parsed_showinfo_3 @ 0xf] n: {i} pts: {i} iskey: {int(i%30==0)} type:{"P" if i%30 else "I"} x\n'.encode()
                     for i in range(90))
        self.assertEqual(codecs_test.frame_types(log,90),dict(max_gop=30,keyframes=3,b_frames=0))
        for bad in [b'',log.replace(b'type:P',b'type:B',1),
                    log.replace(b'iskey: 1',b'iskey: 0'),log.replace(b'iskey: 0',b'iskey: 1')]:
            with self.assertRaises(ValueError):
                codecs_test.frame_types(bad,90)

    def test_drain(self):
        sampler="""import json,time
while True:
 t=time.clock_gettime(time.CLOCK_MONOTONIC)
 print(json.dumps(dict(t=t,dt=.05,TCMb=60,PSTR=20+int(t)%2,thermal=0,ac=1)),flush=True)
 time.sleep(.05)
"""
        worker="""import sys,json
print('{"event":"ready"}',flush=True)
assert input()=='go'
print('{"event":"start"}')
print('{"event":"end"}',flush=True)
assert input()=='done'
for i in range(9000):
 print('{"i":%d,"padding":"abcdefghij"}'%i)
print('{"event":"complete"}')
"""
        dest=self.root/'pipe'
        with measure.Session(dest,[sys.executable,'-I','-B','-c',sampler],interval_ms=250) as s:
            with patch.object(s,'wait'),contextlib.redirect_stdout(io.StringIO()):
                s.job('heavy',[sys.executable,'-I','-B','-c',worker],gate=True,timeout=10)
        values=read(dest/'heavy.out')
        self.assertEqual(len(values),9004)
        self.assertEqual(values[-2]['i'],8999)
        self.assertEqual(values[-1]['event'],'complete')


if __name__=='__main__':
    unittest.main()
