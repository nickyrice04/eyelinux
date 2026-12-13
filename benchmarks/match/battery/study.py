#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify a complete discharge trace. Report aggregate signals and the work delivered."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from journey import PLAN, TOTAL, LIMIT, CLIP
import compile as cycle
import inference
import stride
from desktop import inspect_power
from pace_report import validate
from series_report import cut
from windows import describe, intervals, need, read, verify, window


def rounded(item):
    if isinstance(item, list):
        return [rounded(v) for v in item]
    if isinstance(item, dict):
        return {k: rounded(v) for k, v in item.items()}
    return round(item, 6) if isinstance(item, float) else item


def gauge(rows):
    """Second reading of system cost, not an independent precision wattmeter."""
    joules = 0.0
    updates = 0
    for a, b, low, high in rows:
        powers = []
        for r in (a, b):
            v, current = r.get('pack_V'), r.get('pack_A')
            if not (type(v) in (int, float) and type(current) in (int, float)
                    and 5 <= v < 30 and -30 < current <= 0):
                return None
            powers.append(-v*current)
        updates += a['pack_A'] != b['pack_A']
        f = ((low+high)/2-a['t'])/(b['t']-a['t'])
        joules += (high-low)*(powers[0]+f*(powers[1]-powers[0]))
    return joules/3600 if updates >= 3 and joules > 0 else None


def section(samples, start, end):
    points = [r for r in samples if start <= r['t'] < end]
    result = window(samples, start, end)
    need('system_W' in result and points, 'missing or fixed power signal')
    current_changes = sum(a.get('pack_A') != b.get('pack_A') for a,b in zip(points,points[1:]))
    result.update(system_Wh=result['system_J']/3600, current_changes=current_changes,
                  pack_Wh=gauge(intervals(samples, start, end)),
                  start_pct=points[0]['capacity_pct'], end_pct=points[-1]['capacity_pct'],
                  thermal_max=max(x['thermal'] for x in points if 'thermal' in x)
                  if 'thermal' in points[0] else None,
                  max_gap_s=max(b['t']-a['t'] for a, b in zip(points, points[1:])))
    return result


def profile(samples, times, start, count):
    result = []
    for i in range(count):
        a = start+60*i
        r = section(cut(times, samples, a, a+60), a, a+60)
        result.append(dict(minute=i+1, **{k: r[k] for k in (
            'system_W', 'end_pct', 'peak_C', 'F0Ac_max', 'F1Ac_max', 'cpu_W',
            'gpu_W', 'gpu_busy', 'dram_W', 'PDBR_median') if k in r}))
    return result


def browser(data, kind, seconds=895):
    need(kind in ('web', 'video') and len(data) >= 2, 'no browser observations')
    last = data[-1]
    need(all(r['kind'] == kind and r['ok'] is True and r['hidden'] == 0
             and r['final'] == (i == len(data)-1)
             and (r['width'], r['height'], r['dpr']) == (1440, 810, 2)
             for i, r in enumerate(data)), 'hidden, resized or incomplete browser')
    need(0 <= data[0]['elapsed'] < 1 and seconds <= last['elapsed'] < seconds+1
         and all(0 < b['elapsed']-a['elapsed'] <= 16 for a, b in zip(data, data[1:])),
         'browser timeline')
    for key in ('frames', 'stalls', 'distance', 'callbacks', 'loops', 'maxGap'):
        values = [r[key] for r in data]
        need(values == sorted(values) and all(0 <= v < 1e8 for v in values), 'bad '+key)
    result = dict(visible_s=last['elapsed'], animation_callbacks=last['frames'],
                  callbacks_s=last['frames']/last['elapsed'], gaps_over_50ms=last['stalls'],
                  max_gap_ms=last['maxGap'])
    if kind == 'web':
        cycles, offset = divmod(last['elapsed'], 30)
        at = 4000*(1-math.cos(offset*math.pi/15))
        expected = cycles*16000+(at if offset <= 15 else 16000-at)
        need(abs(last['distance']-expected) <= max(30, expected*.002), 'scroll path changed')
        result['scroll_css_px'] = last['distance']
    else:
        need((last['videoWidth'], last['videoHeight']) == (3840, 2160)
             and last['callbacks'] > 0 and 0 <= last['mediaTime'] <= 12.05, '4K playback unverified')
        result.update(loop_seeks=last['loops'], playhead_s=last['mediaTime'],
                      frame_callbacks=last['callbacks'], frame_callbacks_s=last['callbacks']/last['elapsed'])
        # A browser may reset its decoder counters at loop boundaries.
        for r in data:
            need(0 <= r['drops'] <= r['total'], 'invalid media counters')
        result['quality_last_total'] = last['total']
        result['quality_cumulative'] = (
            all(b[k] >= a[k] for a, b in zip(data, data[1:]) for k in ('total', 'drops'))
            and last['total'] >= last['callbacks'])
        if result['quality_cumulative']:
            result.update(quality_total=last['total'], quality_dropped=last['drops'])
    return result


def build(data, job, mac=True):
    r, = data
    need(r['type'] == 'build' and r['checks'] == cycle.TESTS and
         r['sources'] == {src.name: hashlib.sha256(src.read_bytes()).hexdigest() for src in cycle.SOURCES}
         and (r['compiler'], r['cpu']) == (('clang', '-mcpu=apple-m4') if mac else ('cc', '-mcpu=native')),
         'wrong build or test')
    a, b, c = [r[k]/1e9 for k in ('begin_ns', 'test_ns', 'end_ns')]
    need(job['start'] <= a < b < c <= job['end'] and len(r['lap_ns']) == 4
         and all(x > 0 for x in r['lap_ns']) and 0 <= b-a-sum(r['lap_ns'])/1e9+.00001 < .1,
         'build timing mismatch')
    return dict(compile_s=b-a, test_s=c-b, total_s=c-a)


def mixed(data, job, samples, mac=True):
    h, _, f = validate(data)
    need((h['backend'], h['workers'], h['chains'], h['policy'], h['seconds']) ==
         ('metal' if mac else 'vulkan', 1, 4, 'default', 45), 'wrong pace load')
    a, duration = h['begin_ns']/1e9, f['elapsed_ns']/1e9
    need(job['start'] <= a < a+duration <= job['end'], 'pace clock outside slot')
    active = window(samples, a, a+duration)
    return dict(serviced=f['serviced'], skipped=f['skipped'], late=f['miss'], blocks=f['blocks'],
                wakeup_us_p50=f['wakeup_us'][0], wakeup_us_p99=f['wakeup_us'][2],
                gpu_host_us_p50=f['gpu_host_us'][0], gpu_host_us_p99=f['gpu_host_us'][2],
                blocks_s=f['blocks']/duration, response_us_p99=f['response_us'][2],
                work_system_W=active['system_W'], late_or_skipped_pct=(f['skipped']+f['miss'])/54,
                work_peak_C=active['peak_C'])


def model(data, job, start, samples, times):
    setup, *cases, done = data
    need(setup['type'] == 'setup' and setup['revision'] == stride.MANIFEST['revision']
         and setup['pad_decode'] is True and setup['lexical'] == 'mmap' and setup['layers'] == 40
         and done == dict(type='complete', cases=len(inference.ORDER), tokens=len(inference.ORDER)*64),
         'model setup or count changed')
    need(tuple(r['stride'] for r in cases) == (4, *inference.ORDER), 'model submission order')
    records = []
    for i, r in enumerate(cases):
        k = r['stride']
        need(r['type'] == 'case' and r['rep'] == i-1 and r['input_sha256'] == stride.IN and
             r['output_sha256'] == stride.OUT and r['async_calls_per_step'] == 39//k and
             (r['batch'], r['prompt_tokens'], r['cached_tokens'], r['tokens_per_lane']) == (1,128,0,64),
             'model work or output changed')
        due = start+inference.WARM+i*inference.PERIOD
        a, b = r['begin_ns']/1e9, r['end_ns']/1e9
        need(job['start'] <= due <= a < due+2 and a < b <= job['end'] and
             b+6 <= due+inference.PERIOD and abs(b-a-r['end_to_end_s']) < .05 and
             0 < r['first_token_ms'] < 1000*(b-a) and 0 < r['decode_aggregate_tps'] < 500,
             'invalid model timing')
        if i:
            # Entire slot includes recovery. Never assign individual 1 Hz points to short decodes.
            slot = window(cut(times, samples, due, due+inference.PERIOD), due, due+inference.PERIOD)
            record = dict(stride=k, decode_tps=r['decode_aggregate_tps'],
                          first_ms=r['first_token_ms'], total_s=b-a,
                          slot_J=slot['system_J'], peak_C=slot['peak_C'])
            for rail in ('cpu', 'gpu', 'dram'):
                if rail+'_W' in slot:
                    record[rail+'_slot_J'] = slot[rail+'_W']*inference.PERIOD
            records.append(record)
    result = dict(verified_requests=len(cases), measured_requests=len(records),
                  measured_tokens=64*len(records), load_s=setup['load_ns']/1e9)
    keys = sorted(set.intersection(*(set(r) for r in records))-{'stride'})
    for k in (1, 4):
        result[f'every_{k}'] = {key: describe([r[key] for r in records if r['stride'] == k])
                                for key in keys}
    pairs = [sorted(records[i:i+2], key=lambda r:r['stride']) for i in range(0,len(records),2)]
    need(all(a['stride'] == 1 and b['stride'] == 4 for a,b in pairs), 'unmatched pair')
    result['paired_1_minus_4'] = {}
    for key in keys:
        differences = [a[key]-b[key] for a,b in pairs]
        result['paired_1_minus_4'][key] = dict(**describe(differences),
                                               positive=sum(x > 0 for x in differences),
                                               one_first=median(d for i,d in enumerate(differences)
                                                                if records[2*i]['stride'] == 1),
                                               four_first=median(d for i,d in enumerate(differences)
                                                                 if records[2*i]['stride'] == 4))
    return result


def validate_trace(events, samples):
    begin, = [r for r in events if r['event'] == 'begin']
    finish, = [r for r in events if r['event'] == 'finish']
    a, b = begin['t'], finish['end']
    need(events[0]['event'] == 'open' and events[0]['interval'] == 1 and
         events[0]['ceiling'] == LIMIT and events[-1]['event'] == 'close' and
         not any(r['event'] in ('failed', 'skipped', 'abort') for r in events)
         and all(x['t'] <= y['t'] for x,y in zip(events,events[1:])), 'incomplete or failed run')
    spec, = [r for r in events if r['event'] == 'plan']
    need(spec['name'] == 'battery90' and spec['source'] == 'battery' and spec['clip'] == CLIP
         and spec['duration'] == TOTAL == 5400 and abs(b-a-TOTAL)<.001
         and finish['start'] == a and 0 <= finish['t']-b < 1, 'incorrect duration or input')
    first,last = [r for r in events if r['event'] == 'env']
    need(first['mode'] is not None and first['chip'] == 'Apple M5 Max' and first['percent'] >= 80
         and first['ac'] is False and last['ac'] is False and
         all(first[k] == last[k] for k in ('os','mode','build','chip','page_size','clang','python')),
         'environment changed')
    verify(samples, 1, LIMIT, expected_ac=0)
    for r in samples:
        inspect_power(r, 0)
        need(0 < r['dt'] < 3 and 'guard' not in r, 'invalid sampler')
    need(samples[0]['t'] < a and samples[-1]['t'] > b, 'unbracketed trace')
    need(max(x['brightness'] for x in samples)-min(x['brightness'] for x in samples) < .01,
         'brightness changed')
    phases = [r for r in events if r['event'] == 'phase']
    need([(r['name'], r['budget']) for r in phases] == list(PLAN), 'wrong phase sequence')
    t = a
    expected = {}
    for r in phases:
        name = r['name']
        need(abs(r['start']-t) < .001 and 0 <= r['t']-t < 1, 'clock drift')
        if name in ('build', 'mixed'):
            interval = 30 if name == 'build' else 60
            for i in range(r['budget']//interval):
                expected[f'{name}-{i+1:02d}'] = (t+i*interval,t+(i+1)*interval)
        elif name not in ('quiet','recovery'):
            expected[name] = (t,t+r['budget'])
        t += r['budget']
    jobs = [r for r in events if r['event'] == 'done']
    launched = [r for r in events if r['event'] == 'launch']
    need([r['name'] for r in launched] == list(expected) == [r['name'] for r in jobs], 'job sequence')
    for (low,high), launch, job in zip(expected.values(), launched, jobs):
        need(low <= launch['t'] == job['start'] < low+1 and job['start'] < job['end'] <= high
             and job['code'] == 0, 'work crossed its allotted period')
    return first, a, b, phases, {r['name']: r for r in jobs}


def report(root, minutes=False):
    samples = read(root/'samples.jsonl')
    times = [r['t'] for r in samples]
    events = read(root/'events.jsonl')
    env,a,b,phases,jobs = validate_trace(events, samples)
    blocks = {}
    for r in phases:
        start, end = r['start'], r['start']+r['budget']
        blocks[r['name']] = section(cut(times, samples, start, end), start, end)
    total = section(samples, a, b)
    need(abs(sum(v['system_J'] for v in blocks.values())-total['system_J']) < .001, 'energy sum')
    work = {}
    for name in ('web','video'):
        work[name] = browser(read(root/(name+'.out')), name)
    builds = [build(read(root/(name+'.out')),job) for name,job in jobs.items() if name.startswith('build-')]
    work['build'] = {k:describe([v[k] for v in builds]) for k in builds[0]}
    seymour = next(r['start'] for r in phases if r['name']=='seymour')
    work['seymour'] = model(read(root/'seymour.out'), jobs['seymour'], seymour, samples, times)
    loads = [mixed(read(root/(name+'.out')),job,samples) for name,job in jobs.items() if name.startswith('mixed-')]
    work['mixed'] = {k:describe([v[k] for v in loads]) for k in loads[0]}
    work['mixed']['totals'] = {k:sum(v[k] for v in loads) for k in ('serviced','skipped','late','blocks')}
    work['mixed']['periods'] = [dict(period=i, **row) for i,row in enumerate(loads,1)]
    result = dict(protocol=1, source='battery', mode=env['mode'], seconds=TOTAL, samples=len(samples),
                  total=total, phases=blocks, work=work)
    result['reference60'] = {}
    for phase in phases:
        name = phase['name']
        if name == 'seymour':
            continue
        rows = []
        for i in range(phase['budget']//60):
            t = phase['start']+i*60
            trace = cut(times, samples, t, t+60)
            full = window(trace, t, t+60)
            row = dict(whole_J=full['system_J'], peak_C=full['peak_C'])
            if name in ('quiet','web','video','recovery'):
                row['middle_W'] = window(trace, t+8, t+48)['system_W']
            elif name == 'mixed':
                row.update({k:loads[i][k] for k in ('work_system_W','blocks_s','response_us_p99',
                                                      'late_or_skipped_pct','wakeup_us_p99','gpu_host_us_p99')})
            elif name == 'build':
                row['build_test_s'] = median(r['total_s'] for r in builds[i*2:i*2+2])
            rows.append(row)
        result['reference60'][name] = {k:describe([r[k] for r in rows]) for k in rows[0]}
    if minutes:
        result['minutes'] = profile(samples, times, a, 90)
    return rounded(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--minutes', action='store_true', help='include one-minute intervals for local plots')
    args = parser.parse_args()
    print(json.dumps(report(args.directory, args.minutes), indent=2, allow_nan=False))
