#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Small controller and analysis tests. No power, GPU or input access."""
import contextlib
import io
import itertools
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import measure
import windows
import pace_report
import linux
import linux_meter as lm
import series
import branches
import stride
import locality
import transactions


def sample(t, **kw):
    return dict(dict(t=t, dt=1, thermal=0, TCMb=60, ac=1, PSTR=10+t,
                     p_busy=0.5, p_mhz=2000, cpu_W=3, ticks=[10*t,2*t,8*t,0]), **kw)


def dump(path, rows):
    path.write_text(''.join(json.dumps(row)+'\n' for row in rows))


class Intervals(unittest.TestCase):
    def setUp(self):
        self.samples = [sample(i) for i in range(1, 21)]

    def test_fractional(self):
        # A linear 10+t watt ramp. Total includes the tail, CPU mean does not.
        self.samples[-1]['cpu_W']=50
        v=windows.window(self.samples,1.5,13.5,6)
        self.assertAlmostEqual(v['system_J'],(10+10.5)*18)
        self.assertAlmostEqual(v['system_W'],20.5)
        self.assertAlmostEqual(v['cpu_W'],3.0)
        self.assertAlmostEqual(v['cpu_busy_pct'],60)
        self.assertEqual(v['p_active_mhz'],2000)

    def test_weighted_clock_avoids_idle(self):
        s=[sample(1), sample(2,p_mhz=1000,p_busy=.25), sample(3,p_mhz=None,p_busy=0),
           sample(4,p_mhz=3000,p_busy=.75)]
        self.assertEqual(windows.window(s,1,4)['p_active_mhz'],2500)

    def test_insufficient_window_or_stale_rail(self):
        self.assertNotIn('system_J',windows.window(self.samples,1,4))
        s=[sample(i, PSTR=20) for i in range(1,11)]
        self.assertNotIn('system_W',windows.window(s,1,9))
        for a,b,tail in [(0,3,5),(1,2,-1),(1,3,18),(1,1,8)]:
            with self.assertRaises(ValueError):
                windows.window(self.samples,a,b,tail)

    def test_missing_or_invalid_data(self):
        windows.verify(self.samples,1)
        for k,v in [('PSTR',float('nan')),('thermal',2),('ac',0),('TCMb',85),('t',1)]:
            data=self.samples.copy()
            data[1]=sample(2)
            data[1][k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):
                windows.verify(data,1)
        with self.assertRaises(ValueError):
            windows.verify(self.samples[:2]+self.samples[5:],1)

    def test_reject_incomplete_or_changed_state(self):
        env=dict(event='env',mode='as-found',ac=True,limits_mhz=[1992,1992,1980])
        events=[dict(event='open',ceiling=85,interval=1),env,dict(event='launch',name='z'),
                dict(event='done',name='z',start=2,end=8,tail=6),env,dict(event='close')]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            dump(path/'samples.jsonl',self.samples)
            dump(path/'events.jsonl',events)
            self.assertEqual(windows.report(path)['z']['system_J'],216)
            for i,new in [(5,dict(event='abort')),(4,dict(env,mode=None)),
                          (4,dict(env,limits_mhz=[3000]*3)),(2,dict(event='launch',name='other'))]:
                data=events.copy()
                data[i]=new
                dump(path/'events.jsonl',data)
                with self.assertRaises(ValueError):
                    windows.report(path)


class Controller(unittest.TestCase):
    def test_guard(self):
        r=sample(8)
        with patch.object(measure,'clock',return_value=8):
            measure.check(r,85)
            for key,x in [('TCMb',85),('PSTR',None),('thermal',False),('thermal',3),
                          ('t',5.4),('t',float('nan')),('ac',0),('dt',4)]:
                with self.subTest(key=key),self.assertRaises(RuntimeError):
                    measure.check(dict(r,**{key:x}),85)
            linux_row=dict(r,guard='ilinux-thermald',daemon_C=50,cap_mhz=1992)
            measure.check(linux_row,85)
            with self.assertRaises(RuntimeError):
                measure.check(dict(linux_row,daemon_C=85),85)

    def test_abort_drains_a_launched_process(self):
        sampler = """import json,time
for i in range(50):
 t=time.clock_gettime(time.CLOCK_MONOTONIC)
 print(json.dumps(dict(t=t,dt=.05,TCMb=60 if i<4 else 86,PSTR=20,thermal=0,ac=1)),flush=True)
 time.sleep(.05)
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'stopped'
            s=measure.Session(folder,[sys.executable,'-I','-B','-c',sampler],interval_ms=250)
            launched=[]
            start=measure.sp.Popen

            def remember(*args,**kwargs):
                launched.append(start(*args,**kwargs))
                return launched[-1]
            with patch.object(measure.sp,'Popen',side_effect=remember):
                with self.assertRaisesRegex(RuntimeError,'TCMb'),s:
                    s.job('child',[sys.executable,'-I','-B','-c','import time;time.sleep(15)'],timeout=4)
            self.assertEqual(len(launched),2)
            self.assertTrue(all(p.poll() is not None for p in launched))
            self.assertEqual(windows.read(folder/'events.jsonl')[-1]['event'],'abort')
            with self.assertRaises(FileExistsError):
                measure.Session(folder, [])

    def test_duration(self):
        fake=SimpleNamespace(cool=lambda **kw:None)
        calls=[]
        waits=[]
        fake.job=lambda name,cmd,**kw:calls.append((name,cmd,kw))
        fake.wait=waits.append
        with patch.object(series,'clock',side_effect=[1,46]*30):
            series.mixed(fake)
        self.assertEqual(len(calls),30)
        self.assertEqual(calls[0][1][1:],['45','1','default','4'])
        self.assertEqual(calls[-1][0],'work-30')
        self.assertEqual(waits,[15]*30)


class LinuxMeter(unittest.TestCase):
    def write(self,name,x):
        path=self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(str(x))
        return path

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.write('proc/device-tree/compatible','apple,j716c\0apple,t6050\0')
        self.write('sys/class/power_supply/ac/online',1)
        self.hw='sys/class/hwmon/hwmon3/'
        self.write(self.hw+'name','macsmc_hwmon')
        for name,label,x in [('power1','Total System Power',16500000),('power2','SMC PDBR',2800000),
                             ('temp1','SoC TCMb',55750),('fan1','Fan 1',0),('fan2','Fan 2',1200)]:
            self.write(self.hw+name+'_label',label)
            self.write(self.hw+name+'_input',x)
        self.write('run/ilinux-cpu/thermal.json',json.dumps(dict(t=123,die_c=54,cap_khz=1992000)))
        for i,x in enumerate([1992000,1992000,1980000]):
            base=f'sys/devices/system/cpu/cpufreq/policy{6*i}/'
            self.write(base+'scaling_governor','schedutil')
            self.write(base+'scaling_cur_freq',x-100000)
            self.write(base+'scaling_max_freq',x)
        self.write('sys/class/backlight/apple-panel-bl/brightness',240)
        self.write('sys/class/backlight/apple-panel-bl/max_brightness',600)
        self.write('proc/stat','cpu 10 3 2 12 6 1 2 3\nintr 21 2 1\nctxt 42\n')
        self.write('proc/vmstat','pgfault 12345\npswpin 11\npgmajfault 3\n')
        self.gpu=self.write('stats','pstate_status valid\nbusy_ns 12000000\nachieved_frequency_hz 994000000\n')

    def test_qualify_and_snapshot(self):
        before=linux.environment(self.root)
        self.assertEqual(before['limits_mhz'],[1992,1992,1980])
        with patch.object(lm.time,'time',return_value=124):
            r=lm.snapshot(self.root,lm.sensor_map(self.root),lm.policy_dirs(self.root),self.gpu)
        for k,val in dict(ac=1,PSTR=16.5,PDBR=2.8,TCMb=55.75,F0Ac=0,F1Ac=1200,
                          linux_cpu2_mhz=1880,linux_gpu_mhz=994,brightness=.4,
                          ticks=[10,8,18,3],faults=12345,context_switches=42).items():
            self.assertEqual(r[k],val)
        measure.check(dict(r,t=measure.clock(),dt=1),85)

    def test_reject_wrong_chassis(self):
        self.write('proc/device-tree/compatible','apple,j716c-extra\0')
        with self.assertRaises(RuntimeError):
            linux.environment(self.root)

    def test_reject_unhealthy_or_ambiguous(self):
        for t in (121,127):
            with self.assertRaises(ValueError):
                lm.thermald(self.root,t)
        self.write('sys/class/power_supply/ac/online',0)
        with self.assertRaises(RuntimeError):
            linux.environment(self.root)
        self.write(self.hw+'power7_label','SMC PSTR')
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            lm.sensor_map(self.root)

    def test_unlabelled_fans(self):
        self.write(self.hw+'fan1_label','Left')
        self.write(self.hw+'fan2_label','Right')
        self.assertEqual(lm.sensor_map(self.root)['F1Ac'].name,'fan2_input')
        self.write(self.hw+'name','unknown')
        with self.assertRaises(ValueError):
            lm.sensor_map(self.root)

    def test_unknown_gpu(self):
        self.assertIsNone(lm.gpu_read('pstate_status idle\nachieved_frequency_hz 2000000000\n')['linux_gpu_mhz'])


class Workloads(unittest.TestCase):
    def test_fork_boundaries_and_isolation(self):
        model=SimpleNamespace(history=[],budget=32,cache={})
        saved=SimpleNamespace(owner=model,tokens=(1,2),state=[])
        self.assertEqual(branches.fork(model,saved,[[1,2,3],[1,2,4]],None),[[3],[4]])
        model.history[0].append(8)
        self.assertEqual(model.history[1],[1,2])
        self.assertEqual(saved.tokens,(1,2))
        for rows in ([[1,3,4]],[[1,2]],[[1,2,3]]*5,[[1,2,3],[1,2,3,4]],[[1,2]+[3]*25]):
            with self.assertRaises(ValueError):
                branches.fork(model,saved,rows,None)
        with self.assertRaises(ValueError):
            branches.fork(object(),saved,[[1,2,3]],None)

    def test_balanced_stride(self):
        orders=[stride.order(i) for i in range(6)]
        for period in zip(*orders):
            self.assertEqual(sorted(period),list(stride.STEPS))
        self.assertEqual(sorted(pair for r in orders for pair in zip(r,r[1:])),
                         sorted(itertools.permutations(stride.STEPS,2)))

    def test_groups(self):
        for start in (0,4):
            orders=[branches.schedule(i,True) for i in range(start,start+4)]
            for slot in zip(*orders):
                self.assertEqual(set(slot),set(branches.POLICIES))
            self.assertEqual({pair for o in orders for pair in zip(o,o[1:])},
                             set(itertools.permutations(branches.POLICIES,2)))
        for mode in branches.POLICIES:
            self.assertEqual(sum(branches.batches(mode)),4)
        self.assertEqual(branches.batches('first'),(1,3))

    def test_layout(self):
        rows=[('one',0,8),('one',4093,8),('two',0,8)]
        self.assertEqual(locality.page_set(rows,4096),{('one',0),('one',1),('two',0)})
        snap={'f':[(10,b'\x01\x04\x05')]}
        self.assertEqual([locality.hit(snap,('f',i)) for i in (10,11,12)],[1,0,1])
        with self.assertRaises(ValueError):
            locality.hit(snap,('f',9))

    def test_pace_accounting(self):
        h=dict(type='pace',version=1,seconds=1,workers=1,policy='default',chains=0,backend='cpu',
               bytes=0,hz=120,begin_ns=1,cpu_checks=[2494026416,2328116563,2176839755,516670331,
               4113660931,493763133,3109234379,3328982043],gpu_checks=[0,0])
        row=dict(type='rate',s=1,t_ns=1000000001,dt_ns=1000000000,blocks=10,ticks=119,miss=3,skipped=1)
        end=dict(type='complete',serviced=119,skipped=1,miss=3,chains=0,elapsed_ns=1000000000,
                 blocks=10,wakeup_us=[10,20,30,40],response_us=[100,500,9000,12000])
        pace_report.validate([h,row,end])
        for bad in (dict(end,serviced=120),dict(end,miss=0),dict(end,response_us=[10,1,2,3])):
            with self.assertRaises(ValueError):
                pace_report.validate([h,row,bad])
        with self.assertRaises(ValueError):
            pace_report.validate([dict(h,cpu_checks=[]),row,end])

    def test_transactions_check_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            log=io.StringIO()
            with contextlib.redirect_stdout(log):
                transactions.experiment(Path(tmp),True)
            rows=[json.loads(x) for x in log.getvalue().splitlines()]
            self.assertEqual(rows[-1],dict(type='complete',verified=96))
            self.assertEqual(len({x['digest'] for x in rows[:-1]}),1)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_wrong_fixture_runtime(self):
        rows=[dict(n_prompt=x,n_gen=y,n_gpu_layers=99,n_threads=6,n_batch=2048,n_ubatch=512,
                   build_number=10280,build_commit='61881b1f7',gpu_info='Apple M5 Max',
                   backends='Vulkan',samples_ts=[2]*5) for x,y in [(512,0),(2048,0),(0,128)]]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'stats'
            dump(p,rows)
            linux.check_fixture_job(p)
            rows[0]['backends']='CPU'
            dump(p,rows)
            with self.assertRaises(RuntimeError):
                linux.check_fixture_job(p)


if __name__=='__main__':
    unittest.main()
