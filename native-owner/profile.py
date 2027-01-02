# SPDX-License-Identifier: GPL-2.0-only
"""Separate saturation and offered-rate diagnostics on the same allocation."""
import gzip
import json
import math
import os
from pathlib import Path
import re
import resource
from statistics import median
import sys
import time

from compare import capacity, require, raw_samples, validate_window

F, D, E = 'base', 'direct', 'E'
DURATION = 15
ORDERS = ((F, D, E), (E, D, F), (D, E, F), (F, E, D), (E, F, D), (D, F, E))


def layout(replica, stage):
    require(replica in (1, 2) and stage in ('sat', 'rate'), 'bad layout')
    order = ORDERS if replica == 1 else ORDERS[::-1]
    for i, tags in enumerate(order):
        for j, tag in enumerate(tags):
            yield f'{stage}-{3*i+j:02d}-{tag}', tag


def offered(rows):
    require(len(rows) == 18, 'calibration incomplete')
    capacity = min(median(row['tps'] for row in rows if row['tag'] == tag) for tag in (F, E))
    target = math.floor(.75 * capacity / 1000) * 1000
    require(target >= 1000, 'no useful rate')
    return target


def args(rate):
    return ['-S', '-c', '16', '-j', '4', '-s', '10', '--exit-on-abort'] + (
        ['-R', str(rate)] if rate else [])


def process_ticks(pid):
    # After comm the first field is state (3). Times include waited-for children.
    fields = Path(f'/proc/{pid}/stat').read_text().rsplit(') ', 1)[1].split()
    return [int(fields[19]), int(fields[11]) + int(fields[13]),
            int(fields[12]) + int(fields[14])]


def postgres_tree(pid):
    listing = Path(f'/proc/{pid}/task/{pid}/children')
    for _ in range(25):
        try:
            children = listing.read_text().split()
            ticks = {p: process_ticks(p) for p in [pid, *children]}
            if children == listing.read_text().split() and children:
                return ticks
        except ProcessLookupError:
            pass
        except FileNotFoundError:
            pass
        time.sleep(.002)
    raise RuntimeError('unstable server accounting')


def child_times():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return [r.ru_utime, r.ru_stime]


def parts(row, obs):
    pid = obs['server']
    a, b = obs['pg0'], obs['pg1']
    require(pid in a and pid in b and a[pid][0] == b[pid][0] and
            all(a[k][0] == b[k][0] for k in a.keys() & b.keys()), 'server identity')
    require(len(row['a']) == len(row['b']) == 8 and row['hz'] > 0, 'CPU fields')
    scale = 1e6 / row['tx']
    delta = [(y-x) * scale / row['hz'] for x,y in zip(row['a'], row['b'], strict=True)]
    out = {}
    for i, key in enumerate(('user', 'system')):
        pg = (sum(v[i+1] for v in b.values()) - sum(v[i+1] for v in a.values())) * scale / row['hz']
        client = (obs['cl1'][i] - obs['cl0'][i]) * scale
        total = delta[0] + delta[1] if not i else delta[2] + delta[5] + delta[6]
        require(pg > 0 and client > 0 and total > 0, 'missing process CPU')
        out[key] = dict(pg=pg, client=client, total=total, residual=total-pg-client)
    return out


def capture(replica):
    from run import get, measure, out, postgres, save, sha

    host = capacity()
    complete = json.loads((out/'complete.json').read_text())
    start = int(get('enable_seq'))
    require(complete['host'] == host and start == complete['sequence']+24 and
            complete['replica'] == replica, 'changed allocation')
    accounting = Path('/proc/sys/kernel/bpf_stats_enabled')
    require(accounting.read_text().strip() == '0' and get('state') == 'disabled', 'busy')
    rate = 0
    with postgres('0-3', major=18) as (bench, root, common):
        pid = (root/'data/postmaster.pid').read_text().split()[0]
        require(common == args(0)[:-1], 'workload changed')
        for stage in ('sat', 'rate'):
            rows = []
            for label, tag in layout(replica, stage):
                obs = dict(server=pid, target=rate)

                def client(*opts):
                    if '-l' not in opts:
                        warm = bench(*opts)
                        require('number of failed transactions: 0 (' in warm, 'warmup failed')
                        time.sleep(.05)
                        return warm
                    obs['command'] = opts
                    obs['pg0'] = postgres_tree(pid)
                    obs['cl0'] = child_times()
                    data = bench(*opts)
                    obs['cl1'] = child_times()
                    obs['pg1'] = postgres_tree(pid)
                    return data

                measure(tag, label, DURATION, (client, root, args(rate)))
                raw_samples(root, label, out)
                save('cpu-' + label, obs)
                rows.append(json.loads((out/(label+'.json')).read_text())['row'])
            if stage == 'sat':
                rate = offered(rows)
                print('OFFERED', rate)
    require(get('state') == 'disabled' and int(get('enable_seq')) == start+24 and
            accounting.read_text().strip() == '0' and capacity() == host, 'cleanup')
    require(all(sha(f'bin/{tag}/scx_lertick') == complete['binaries'][tag] for tag in (F,D)),
            'binary changed')
    save('diagnostic', dict(replica=replica, start=start, target=rate, host=host))


def lag(samples, pg):
    lags, clients = [], set()
    for line in samples:
        fields = line.split()
        require(len(fields) == 7 and all(x.isdigit() for x in fields), 'rate sample layout')
        c, _, elapsed, kind, _, us, late = map(int, fields)
        require(kind == 0 and us < 1000000 and late <= elapsed, 'bad lag')
        clients.add(c)
        lags.append(late)
    require(clients == set(range(16)), 'missing client')
    lags.sort()
    match = re.findall(r'^rate limit schedule lag: avg ([\d.]+) \(max ([\d.]+)\) ms$', pg, re.M)
    require(len(match) == 1 and 'transactions skipped:' not in pg, 'bad rate summary')
    avg, maximum = map(float, match[0])
    require(avg <= maximum and lags[-1] <= maximum*1000+1, 'wrong lag maximum')
    return {key: lags[len(lags)-len(lags)//divisor-1]
            for key, divisor in [('lag99',100), ('lag999',1000)]}


def read(replica, path):
    manifest = json.loads((path/'diagnostic.json').read_text())
    complete = json.loads((path/'complete.json').read_text())
    seq = complete['sequence']+24
    require(manifest['start'] == seq and complete['host'] == manifest['host'] and
            complete['replica'] == manifest['replica'] == replica, 'wrong runner')
    rate, result = 0, {}
    for stage in ('sat','rate'):
        rows = []
        schedule = list(layout(replica,stage))
        require({f.stem for f in path.glob(stage+'-*.json')} == {k for k,_ in schedule}, 'window list')
        for label, tag in schedule:
            seq += int(tag != E)
            row = validate_window(path,label,tag,seq,complete['binaries'].get(tag),DURATION)
            obs = json.loads((path/('cpu-'+label+'.json')).read_text())
            require(obs['target'] == rate and obs['command'] == args(rate)+[
                '-n','-T',str(DURATION),'-l','--sampling-rate=0.10','--log-prefix='+label], 'wrong rate/command')
            pg = json.loads((path/(label+'.json')).read_text())['pg']
            row['us_per_tx'] = parts(row,obs)
            if rate:
                with gzip.open(path/(label+'.samples.gz'), 'rb') as samples:
                    row.update(lag(samples, pg))
                row['kept_up'] = abs(row['tps']/rate-1) <= .02 and abs(row['tx']/(rate*DURATION)-1) <= .02
            else:
                require('rate limit schedule lag:' not in pg, 'unexpected throttle')
            rows.append(row)
        result[stage] = rows
        if not rate:
            rate = offered(rows)
            require(rate == manifest['target'], 'target changed')
    return dict(target=rate, **result)


def selftest():
    for replica in (1,2):
        tags = [t for _,t in layout(replica,'sat')]
        require(len(set(tuple(tags[i:i+3]) for i in range(0,18,3))) == 6, 'order balance')
        rows = [dict(tag=t,tps={F:40000,D:5000,E:50000}[t]) for t in tags]
        require(offered(rows) == 30000, 'trial set the rate')
    lines = [f'{c} 1 50 0 0 0 {c}' for c in range(16)]
    pg = 'rate limit schedule lag: avg 0.007 (max 0.015) ms'
    require(lag(lines,pg) == dict(lag99=15,lag999=15), 'lag quantile')
    obs = dict(server='2',pg0={'2':[1,100,45], '3':[2,10,5]},pg1={'2':[1,160,60]},
               cl0=[1,0],cl1=[1.25,.125])
    row = dict(a=[0]*8,b=[90,10,20,0,0,5,0,0],hz=100,tx=1000000)
    cpu = parts(row,obs)
    require(cpu['user'] == dict(pg=.5, client=.25,total=1,residual=.25) and
            cpu['system']['pg'] == .1, 'server CPU accounting')
    for func, why in ((lambda: lag(lines[:-1],pg), 'missing client'),
                      (lambda: lag(lines+['1 3 4 0 0 0 5'],pg),'bad lag'),
                      (lambda: parts(row,dict(obs,server='3')), 'server identity')):
        try:
            func()
        except ValueError as error:
            require(str(error) == why, 'unexpected rejection')
        else:
            raise ValueError('control accepted')


if __name__ == '__main__':
    mode, number = sys.argv[1:]
    if mode == 'run':
        capture(int(number))
    elif mode == 'read':
        print(json.dumps(read(int(number), Path('result')), indent=2))
    elif mode == 'selftest':
        selftest()
    else:
        raise ValueError(mode)
