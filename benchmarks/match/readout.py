#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare checked native workloads to the Mac. Only fixed labels and aggregates leave this tool."""
import argparse
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from windows import need, quantile, read, report, window
import dispatch
from prefix import report as prefix
from submit import report as submit
from experts import report as expert_report
import gap_report
import pace_report
import tiles_report
import series_report
import transactions
import layout_report
import linux
import series

REFERENCE=HERE.parent/'results/macos-2026-12-12-match'
PLANS=('idle','calibrate','priorities','cpu','gpu','mixed','tiles','prefix','fixture','submit','tools','experts','fixed',
       'gaps','peak','memory','transactions','layout','storage','graphics','decode','uhd','encoding','forks')
STEADY=('cpu','gpu','mixed')


def value(unit, observations, direction='context'):
    need(direction in ('context','higher','lower'), 'unknown direction')
    v=list(observations)
    need(v and all(type(n) in (int,float) and math.isfinite(n) and n>=0 for n in v),
         'invalid or missing metric')
    return dict(unit=unit,n=len(v),low=round(min(v),6),median=round(median(v),6),
                high=round(max(v),6),prefer=direction)


def fixed_horizon(events,samples):
    """Equal observation time, including the idle time after an early finish."""
    launches=[e for e in events if e['event']=='launch']
    jobs=[e for e in events if e['event']=='done']
    need(jobs and [e['name'] for e in launches]==[e['name'] for e in jobs],'unpaired fixed jobs')
    values={}
    for i,e in enumerate(jobs):
        stop=e['start']+15
        # Require at least three seconds after every job and no setup from
        # the next job. Omit the entire comparison if any bracket fails.
        if (e['end']>stop-3 or samples[-1]['t']<stop or
                (i+1<len(jobs) and launches[i+1]['t']<stop)):
            return {}
        w=window(samples,e['start'],stop)
        if 'system_J' not in w:
            return {}
        values[e['name']]=w['system_J']
    return values


def details(m, plan, folder, jobs, mac):
    def put(label, unit, data, direction='context'):
        need(label not in m,'duplicate label')
        m[label]=value(unit,data,direction)

    def one(label,unit,n,direction='context'):
        put(label,unit,[n],direction)

    def out(job):
        return folder/(job+'.out')

    if plan in STEADY:
        v=series_report.aggregate(folder)
        need(v['plan']==plan,'wrong series')
        for k,unit,direction in [
            ('response_us_p99','µs','lower'),('wakeup_us_p99','µs','lower'),
            ('late_or_skipped_pct','%','lower'),('work_system_W','W','context'),
            ('end_recovery_W','W','context'),('cycle_system_J','J','context'),
            ('high_C','°C','context'),('F0Ac_max','RPM','context'),('F1Ac_max','RPM','context')]:
            if k in v['stats']:
                put(k,unit,[r[k] for r in v['periods']],direction)
        t=v['totals']
        for k in ('on_time','skipped','late'):
            one(k,'ticks',t[k],'higher' if k=='on_time' else 'lower')
        one('on_time_per_kJ','ticks/kJ',t['on_time_per_kJ'])
        if v['workers']:
            put('worker','blocks/s',[r['blocks_s'] for r in v['periods']],'higher')
            one('worker_efficiency','blocks/J',t['blocks_per_J'])
        if v['chains_per_tick']:
            put('gpu_host_us_p99','µs',[r['gpu_host_us_p99'] for r in v['periods']],'lower')
        for k in ('p_active_mhz','m0_active_mhz','m1_active_mhz','gpu_active_mhz',
                  'linux_cpu0_mhz_median','linux_cpu1_mhz_median','linux_cpu2_mhz_median',
                  'linux_gpu_mhz_median','cap_mhz_median'):
            if k in v['stats']:
                put(k,'MHz',[r[k] for r in v['periods']])
    elif plan in ('calibrate','priorities'):
        if plan=='calibrate':
            pairs=((0,0),(1,0),(2,0),(0,1),(0,4),(2,4))
            order={f'cal-{n}-{g}':(n,g,'default') for n,g in pairs}
        else:
            policies=['default','background']+(['interactive'] if mac else [])
            order={f'priority-{policy}-{i+1}':(1,0,policy) for i in range(4)
                   for policy in (policies if i%2==0 else policies[::-1])}
        need(list(jobs)==list(order),'incomplete or reordered schedule')
        for name,(workers,chains,policy) in order.items():
            h=read(out(name))[0]
            need((h['workers'],h['chains'],h['policy'])==(workers,chains,policy)
                 and jobs[name]['tail_s']==6,'wrong worker, priority, chains or recovery')
        cases=pace_report.summarize(folder)
        need(len(cases)==len(set(order.values())),'missing or mixed controls')
        for case in cases:
            workers,chains=case['workers'],case['chains']
            tag=f'{workers}cpu {chains}chains '+case['policy']
            need(case['seconds']==8 and case['windows']==(1 if plan=='calibrate' else 4),
                 'wrong job duration or repetitions')
            if chains:
                need(case['backend']==('metal' if mac else 'vulkan'),'graphics backend')
            one(tag+' missed or skipped','ticks',case['miss']+case['skipped'],'lower')
            one(tag+' p99 response','µs',case['medians']['response_us_p99'],'lower')
            if workers:
                one(tag+' worker','blocks/s',case['medians']['blocks_s'],'higher')
    elif plan=='fixed':
        order=list(series.fixed_order(mac))
        need(list(jobs)==[name for name,_ in order],'fixed CPU schedule')
        same=fixed_horizon(read(folder/'events.jsonl'),read(folder/'samples.jsonl'))
        levels=[8,64,512,4096,32768,131072]
        cases={}
        for name,mode in order:
            head,start,end,*rows,done=read(out(name))
            need(head==dict(event='ready',mode=mode,version=1) and start==dict(event='start')
                 and end==dict(event='end') and done==dict(event='complete',checksum=17465344)
                 and [x['blocks'] for x in rows]==levels,'fixed work or digest changed')
            need(all(0<x['elapsed_ns']<y['elapsed_ns'] and 0<=x['thread_ns']<=y['thread_ns']
                     for x,y in zip(rows,rows[1:])) and rows[-1]['thread_ns']>0 and
                 jobs[name]['tail_s']==6 and abs(jobs[name]['seconds']-rows[-1]['elapsed_ns']/1e9)<.05,
                 'invalid fixed work timings')
            cases.setdefault(mode,[]).append((rows,jobs[name]))
        for k,values in cases.items():
            for i,n in enumerate(levels):
                put(f'{k} {n} blocks','ms',[x[i]['elapsed_ns']/1e6 for x,t in values],'lower')
            put(k+' thread time','ms',[x[-1]['thread_ns']/1e6 for x,t in values])
            put(k+' system with 6s tail','J',[t['system_J'] for x,t in values])
            if same:
                put(k+' system over 15s','J',[same[name] for name,mode in order if mode==k])
    elif plan=='tiles':
        d=tiles_report.summarize(folder)
        need(d['backend']==('metal' if mac else 'vulkan'),'graphics backend')
        for mode,case in d['modes'].items():
            one(mode+' on time','%',case['good_pct'],'higher')
            for k in ('late','skipped','long_service','late_with_short_service'):
                one(mode+' '+k,'ticks',case[k],'lower')
            for k in ('response_us_p99','wake_us_p99','service_us_p99','thread_us_median','stage_us_median','gpu_host_us_p99',
                      'encode_us_median','submit_us_median','wait_us_median'):
                put(mode+' '+k,'µs',[r[k] for r in case['periods']],'lower')
            put(mode+' system +6s','J',[r['system_J_6s'] for r in case['periods']])
    elif plan=='idle':
        need(list(jobs)==['idle'] and abs(jobs['idle']['seconds']-120)<1,'idle duration')
        v=jobs['idle']
        for key,unit in [('PSTR_median','W'),('system_W','W'),('PDBR_median','W'),
                         ('PHPC_median','W'),('peak_C','°C'),('cpu_busy_pct','%')]:
            if key in v:
                one(key,unit,v[key])
    elif plan=='prefix':
        runs=[]
        names=[f'{mode}-{i+1}' for i,order in enumerate((
            ('whole','split','reuse'),('reuse','split','whole'),
            ('split','reuse','whole'),('whole','reuse','split'))) for mode in order]
        need(list(jobs)==([] if mac else ['verify'])+names,'incomplete or reordered prefix set')
        for name in sorted(names):
            with out(name).open() as stream:
                h,trial=prefix.read_run(stream)
            need(name.startswith(h['mode']+'-') and h['groups']==8 and jobs[name]['tail_s']==6
                 and len(trial)==1 and abs(trial[0]['duration_ns']/1e9-jobs[name]['seconds'])<.05,
                 'prefix schedule, gate or timing')
            runs.append((h,trial))
        groups=prefix.summarize(runs)['strata']
        need(len(groups)==1 and groups[0]['backend']==('Metal' if mac else 'Vulkan'),'mixed runtimes')
        for mode in prefix.MODES:
            v=groups[0]['modes'][mode]
            need(v['checked_ids']==640,'output count')
            put(mode+' per group','ms',v['job_group_medians_ms'],'lower')
            for k in ('initial_first_token_median_ms','followup_first_token_median_ms',
                      'after_first_per_token_median_ms'):
                one(mode+' '+k,'ms',v[k],'lower')
            put(mode+' J per group with shared tail','J',
                [jobs[f'{mode}-{i+1}']['system_J']/8 for i in range(4)])
    elif plan=='forks':
        from prefix.fork_report import results
        for mode,runs in results(folder,jobs,'Metal' if mac else 'Vulkan').items():
            for k in ('first_token','first_answer','mean_answer','complete'):
                put(mode+' '+k,'ms',[r[k] for r in runs],'lower')
            put(mode+' J per group with shared tail','J',[r['per_group_J'] for r in runs])
    elif plan=='fixture':
        need(list(jobs)==[f'fixture-{i+1}' for i in range(3)],'fixture repetitions')
        trials=[]
        for name in jobs:
            if not mac:
                linux.check_fixture_job(out(name))
            rows=read(out(name))
            need([(r['n_prompt'],r['n_gen']) for r in rows]==[(512,0),(2048,0),(0,128)],
                 'fixture cases')
            for r in rows:
                need(r['build_number']==10280 and r['build_commit'].startswith('61881b1f7') and
                     r['n_batch']==2048 and r['n_ubatch']==512 and r['n_threads']==6 and
                     r['n_gpu_layers']==99 and r['model_type']=='llama 1B Q4_0' and
                     len(r['samples_ts'])==5 and min(r['samples_ts'])>0 and
                     (not mac or 'MTL' in r['backends']), 'b10280 shape')
            trials.append(rows)
        for i,k in enumerate(('prompt 512','prompt 2048','generation 128')):
            put(k,'tok/s',[t[i]['avg_ts'] for t in trials],'higher')
    elif plan=='submit':
        names=['submit-1','submit-2','submit-3']
        need(list(jobs)==([] if mac else ['verify'])+names,'query-free host runs only')
        reports=[submit.summarize(*submit.validate(submit.read_rows(out(n)))) for n in names]
        v=submit.repeats(reports)
        need(v['verified_samples']==16200 and v['meta']['backend']==('metal' if mac else 'vulkan'),
             'wrong submission backend or count')
        for size,trial in v['sizes_bytes'].items():
            for mode in submit.MODES:
                for q in ('p50','p95','p99'):
                    put(f'{int(size)//1024} KiB {mode} {q}','µs',trial[mode][q]['host_us'],'lower')
    elif plan=='gaps':
        need(list(jobs)==['gap-1','gap-2','gap-3'],'wrong gap runs')
        paths=[out(n) for n in jobs]
        for p in paths:
            need(read(p)[0]['backend']==('metal' if mac else 'vulkan'),'wrong backend')
        for trial in gap_report.report(paths)['groups']:
            need(trial['bursts']==108,'gap count')
            label=f"{trial['mode']} {trial['request_us']} µs"
            one(label+' actual','µs',trial['gap_us'][0])
            for n in (0,2):
                one(label+' call '+str(n+1),'µs',trial['host_us'][n],'lower')
    elif plan=='peak':
        ops={'freq':'GHz(est)','sort':'Melem/s','sme_f32':'GFLOP/s','intmix':'Gop/s',
             'sgemm':'GFLOP/s','fma':'GFLOP/s','pingpong':'us','syscall':'ns'}
        aliases={'syscall':'syscall_getppid','pingpong':'pipe_pingpong_roundtrip'}
        sets={(op,n) for op in ops for n in ((1,6,12,18) if op in ('fma','intmix','sgemm') else (1,))}
        need(set(jobs)=={f'{op}-{n}-{i+1}' for op,n in sets for i in range(5)}, 'wrong CPU set')
        for op,n in sorted(sets):
            vals=[]
            for i in range(5):
                row,=read(out(f'{op}-{n}-{i+1}'))
                need(row['bench']=='cpu' and row['kernel']==aliases.get(op,op),'CPU kernel')
                if op=='sme_f32' and row.get('status')=='unsupported':
                    continue
                need(row['unit']==ops[op] and row['reps']==1 and row.get('threads',1)==n
                     and row.get('qos','none')=='none','CPU arguments')
                vals.append(row['median'] if op in aliases else row['aggregate_median'])
            if vals:
                need(len(vals)==5 and min(vals)>0,'incomplete kernel')
                put(f'{op} {n}T',ops[op],vals,'lower' if op in aliases else 'higher')
    elif plan=='memory':
        need(list(jobs)==['stream-1','stream-6','stream-18','fault','latency'],'memory jobs')
        for n in (1,6,18):
            rows=read(out(f'stream-{n}'))
            for k in ('copy','scale','add','triad'):
                v,=[x for x in rows if x['test']=='stream_'+k]
                need(v['array_MiB']==1024 and v['threads']==n and v['reps']==9,'STREAM shape')
                one(f'{n}T {k}','GB/s',v['median'],'higher')
        v,=read(out('fault'))
        need(v['test']=='anon_first_touch' and v['MiB']==1024 and v['reps']==7,'fault shape')
        one('first touch','GB/s',v['median'],'higher')
        lat=read(out('latency'))
        need(lat[-1]['size_KiB']==524288 and all(v['dit']==0 for v in lat), 'latency shape')
        for v in lat:
            size=v['size_KiB']
            need(type(size) is int and 0<size<=524288 and v['test']=='latency_random_chase','size')
            one(f'pointer chase {size} KiB best','ns',v['best'],'lower')
    elif plan=='graphics':
        cases={'alu':('alu','GFLOPS'),'fill':('fill_blend','Gpix/s'),'draws':('draw_calls','Mdraws/s'),
               'upload':('tex_upload','GB/s'),'readback':('readback','GB/s')}
        need(set(jobs)=={f'gl-{k}-{i+1}' for k in cases for i in range(3)}, 'GL cases')
        identity=None
        for case,(label,unit) in cases.items():
            results=[]
            for i in range(3):
                path=out(f'gl-{case}-{i+1}')
                head,row=read(path)
                need(head['bench']=='glbench-info' and 'Apple' in head['renderer']
                     and not any(s in head['renderer'].lower() for s in ('softpipe','llvmpipe','software'))
                     and (identity is None or head==identity) and
                     'glbench: GL error' not in path.with_suffix('.err').read_text(),'renderer or GL error')
                identity=head
                need(row['test']==label and row['size']=='2592x1458' and row['unit']==unit and
                     row['iterations']>0 and row['seconds']>=2,'graphics test shape')
                results.append(row['value'])
            put(label,unit,results,'higher')
    elif plan=='layout':
        need(list(jobs)==['layout'],'expected layout replay')
        head,cases=layout_report.validate(read(out('layout')))
        need(head['direct']==('F_NOCACHE' if mac else 'O_DIRECT'),'different cache hints')
        for label,rows in cases.items():
            for k in ('split_first_us','packed_first_us','split_warm_us','packed_warm_us',
                      'split_blocks','packed_blocks','packed_first_ratio'):
                if k in rows[0]:
                    unit='blocks' if k.endswith('blocks') else '×' if k.endswith('ratio') else 'µs'
                    # Distinct filesystems and cache controls. Interpret within each OS.
                    put(label+' '+k,unit,[r[k] for r in rows])
    elif plan=='storage':
        cases=[('seqwrite',1,8192),('seqread',1,8192),('seqread',4,8192),
               ('randread',1,4),('randread',8,4),('randread',1,16),('fullsyncwrite',1,4)]
        need(len(jobs)==21,'storage run count')
        for mode,n,bs in cases:
            rows=[]
            for i in range(3):
                name=f'{mode}-{n}-{bs}-{i+1}'
                need(name in jobs,'omitted storage test')
                row,=read(out(name))
                need((row['test'],row['threads'],row['block_KiB'],row['file_MiB'])==
                     (mode,n,bs,1024) and row['IOPS']>0,'storage arguments')
                rows.append(row)
            label=f'{mode} {n}T {bs} KiB'
            put(label,'MB/s',[r['MB_per_s'] for r in rows],'higher')
            if not mode.startswith('seq'):
                for key in ('lat_us_p50','lat_us_p99'):
                    put(label+' '+key,'µs',[r[key] for r in rows],'lower')
    elif plan=='experts':
        data=expert_report.summarize(folder)
        need(data['backend']==('metal' if mac else 'vulkan'),'graphics backend')
        for name,case in data['cases'].items():
            for k,v in case.items():
                put(name+' '+k,'µs',v['job_medians'],'lower' if k=='wall' else 'context')
            one(name+' pooled p95','µs',case['wall']['p95'],'lower')
    elif plan=='tools':
        need(list(jobs)==[f'{mode}-{i+1}' for i,order in enumerate(dispatch.ORDERS) for mode in order],
             'incomplete or unbalanced tool test')
        for mode in dispatch.MODES:
            rows=[]
            for i in range(len(dispatch.ORDERS)):
                name=f'{mode}-{i+1}'
                result,=read(out(name))
                dispatch.validate(result,mode)
                replies=[x['reply_ns']/1e6 for x in result['requests']]
                cost=sum(x['total_ns'] for x in result['requests'])/1e6
                rows.append([cost,median(replies[::dispatch.WIDTH]),median(replies),
                             quantile(replies,.95),result['cpu_s']*1000,jobs[name]['system_J']])
            for j,k in enumerate(('serial cost','first of burst','reply p50','reply p95','worker CPU',
                                  'system with gaps and 6s tail')):
                put(mode+' '+k,'J' if j==5 else 'ms',[r[j] for r in rows])
    elif plan=='transactions':
        need(list(jobs)==['transactions'],'transaction plan')
        head,*runs,tail=read(out('transactions'))
        expected=transactions.fingerprint(list(transactions.fixture()))
        need(head['digest']==expected and head['synchronous']=='FULL' and head['page_bytes']==4096
             and head['fullfsync']==mac and head['wal'] and not head['smoke'] and
             tail==dict(type='complete',verified=13824),'wrong durability or data')
        need([(r['rep'],r['width']) for r in runs]==[(i,w) for i,o in enumerate(transactions.PLANS)
             for w in o], 'unbalanced groups')
        for width in (1,8,32):
            cases=[r for r in runs if r['width']==width]
            need(all(x['digest']==expected and x['records']==x['commits']*width==768 and
                     x['bytes_each']==2048 for x in cases),'changed rows')
            for k,unit in [('total_ms','ms'),('commit_us_p99','µs'),('wal_bytes','bytes')]:
                put(f'group {width} {k}',unit,[r[k] for r in cases],'lower')
    elif plan=='encoding':
        hw='videotoolbox' if mac else 'v4l2m2m'
        names=[f'encode-{api}-{i+1}' for i,api in enumerate(('cpu',hw,hw,'cpu',hw,'cpu','cpu',hw))]
        need(list(jobs)==names+['score-'+k for k in names],'incomplete encode order')
        marks=read(folder/'events.jsonl')
        quality=[e for e in marks if e['event']=='quality']
        need([q['name'] for q in quality]==names and all(q['frames']==1440 and q['b_frames']==0
             and 1<q['max_gop']<=30 and 0<q['ssim']<=1 and 0<q['mbps'] and
             jobs[q['name']]['tail_s']==4 for q in quality),'wrong encoder control')
        for api,label in (('cpu','CPU'),(hw,'hardware')):
            subset=[q for q in quality if q['name'].startswith('encode-'+api+'-')]
            if api=='cpu':
                need(len({q['sha256'] for q in subset})==1,'inconsistent local CPU digest')
            for k,unit in [('ssim','SSIM'),('worst_frame_ssim','SSIM'),('mbps','Mb/s'),('max_gop','frames')]:
                put(label+' '+k,unit,[q[k] for q in subset])
            local=[jobs[q['name']] for q in subset]
            put(label+' elapsed','s',[j['seconds'] for j in local])
            if all('system_J' in j for j in local):
                put(label+' system with 4s tail','J',[j['system_J'] for j in local])
    elif plan in ('decode','uhd'):
        marks=read(folder/'events.jsonl')
        checks=[e for e in marks if e['event']=='checked']
        movie,=[e for e in marks if e['event']=='movie']
        hw='videotoolbox' if mac else 'vaapi'
        names=[f'decode-{api}-{i+1}' for i,api in enumerate(('cpu',hw,hw,'cpu',hw,'cpu','cpu',hw))]
        need(movie['size']==('1920x1080' if plan=='decode' else '3840x2160') and movie['frames']==360 and
             [c['decoder'] for c in checks]==['cpu',hw] and checks[0]['sha256']==checks[1]['sha256'] and
             all(c['matched']==c['frames']==360 for c in checks),'different video output')
        frames=[e for e in marks if e['event']=='frames']
        need(list(jobs)==['encode-'+('1080' if plan=='decode' else '2160'),
                          'validate-cpu','validate-'+hw]+names and
             [x['name'] for x in frames]==names and all(x['frames']==360 and not x['presentation'] and x['paced']
                                   for x in frames),'incomplete frame sequence')
        for api,label in [('cpu','CPU'),(hw,'hardware')]:
            cases=[jobs[x['name']] for x in frames if x['name'].startswith('decode-'+api+'-')]
            need(len(cases)==4 and all(v['tail_s']==3 and 11<v['seconds']<16 for v in cases),
                 'incomplete paced job')
            put(label+' local movie and 3 s tail','J',[x['system_J'] for x in cases])
    else:
        raise ValueError('unknown plan')
    need(m,'no validated results')


def extract(plan,folder):
    jobs=report(folder)
    events=read(folder/'events.jsonl')
    env=next(x for x in events if x['event']=='env')
    mac=env.get('os')!='linux'
    need(mac and env.get('chip')=='Apple M5 Max' or not mac and len(env.get('clusters',[]))==3,
         'unrecognized environment')
    plans=[x['name'] for x in events if x['event']=='plan']
    need(plans==[plan] or (mac and not plans), 'controller plan differs')
    m={}
    details(m,plan,folder,jobs,mac)
    s=read(folder/'samples.jsonl')
    diagnostics=dict(jobs=len(jobs),samples=len(s),interval_ms=events[0]['interval']*1000,
                     peak_C=round(max(r['TCMb'] for r in s),2),page_bytes=env['page_size'])
    for k in ('brightness','actual_brightness','screen_asleep','cap_mhz','requested_mhz','PDBR'):
        data=[r[k] for r in s if r.get(k) is not None]
        if data:
            diagnostics[k]=[round(x,5) for x in (min(data),median(data),max(data))]
    return dict(protocol=1,plan=plan,system='macos' if mac else 'linux',
                diagnostics=diagnostics,metrics=m)


def load_reference(plan,directory=REFERENCE):
    """Reject incomplete or mixed references before spending time on a native run."""
    need(plan in (*PLANS,'fingerprint'),'unknown reference')
    data=json.loads((directory/(plan+'.json')).read_bytes())
    if plan=='fingerprint':
        from fingerprint import validate
        return validate(data)
    need(data.get('system')=='macos' and data.get('protocol')==1 and data.get('plan')==plan,
         'wrong Mac reference')
    m=data['metrics']
    need(isinstance(m,dict) and m,'empty reference')
    for name,row in m.items():
        need(type(name) is str and name and isinstance(row['unit'],str) and row['unit']
             and row['prefer'] in ('context','higher','lower') and type(row['n']) is int and row['n']>0,
             'invalid reference definition')
        v=[row[k] for k in ('low','median','high')]
        need(all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in v)
             and v==sorted(v) and (row['n']>1 or v[0]==v[2]),'invalid reference range')
    return data


def show(current,reference):
    plan=current['plan']
    need(reference['protocol']==current['protocol']==1 and reference['system']=='macos'
         and reference['plan']==plan,'different reference protocol')
    mac=reference['metrics']
    print(f'### {plan} · {current["system"]} and macOS')
    print()
    print('Values show the median of each named measurement. Power, panel and CPU policies can differ.')
    print('The ratio is local divided by Mac. For durations and miss rates, smaller is faster or more reliable.')
    print('Power and thermal context appear without ratios. Matching video is checked within each system.')
    print()
    print('| Measure | Unit | Local | Mac | Ratio |')
    print('| --- | --- | ---: | ---: | ---: |')
    for k in dict.fromkeys([*mac,*current['metrics']]):
        item=current['metrics'].get(k)
        baseline=mac.get(k)
        ref=item or baseline
        ratio='—'
        if item and baseline:
            need(item['unit']==baseline['unit'] and item['prefer']==baseline['prefer'],'metric changed')
            if item['prefer']!='context' and baseline['median']>0:
                ratio=f"{item['median']/baseline['median']:.3f}×"
        a=f"{item['median']:.5g}" if item else '—'
        b=f"{baseline['median']:.5g}" if baseline else '—'
        print(f"| {k} | {ref['unit']} | {a} | {b} | {ratio} |")
    print()
    diagnostics=current['diagnostics']
    print(f"Checked {diagnostics['jobs']} jobs and {diagnostics['samples']} sensor samples.")
    if diagnostics.get('screen_asleep',[0,0,0])[-1]:
        print('The panel reported sleep. Keep energy results separate.')
    if diagnostics.get('cap_mhz',[0])[0]!=diagnostics.get('cap_mhz',[0])[-1]:
        print('The Linux thermal ceiling moved. Inspect the control before interpreting this run.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',choices=PLANS)
    p.add_argument('folder',type=Path)
    p.add_argument('--json',action='store_true',help='aggregate-only JSON without loading reference')
    a=p.parse_args()
    data=extract(a.plan,a.folder)
    if a.json:
        print(json.dumps(data,indent=2,allow_nan=False))
    else:
        show(data,load_reference(a.plan))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,IndexError,TypeError,OSError) as exc:
        sys.exit('Comparison unavailable. Verify the plan, the reference and the full run. '+type(exc).__name__)
