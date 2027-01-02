# SPDX-License-Identifier: GPL-2.0-only
"""Per-role wake and switch windows on the native four-vCPU allocation."""
import json
import os
from pathlib import Path
import pwd
from statistics import median
import subprocess as sp
import sys
import time

from compare import capacity, raw_samples, require, validate_window
from profile import lag
from tracecheck import roles, parse_trace
from routes import split

ORDER = ('Fc Ec Et Ft', 'Ec Ft Fc Et', 'Ft Et Ec Fc', 'Et Fc Ft Ec')
DURATION = 14
PG = Path('/usr/lib/postgresql/18/bin')


def layout(replica, stage):
    require(replica in (1, 2) and stage in ('sat','rate'), 'layout')
    for i, group in enumerate(ORDER if replica == 1 else ORDER[::-1]):
        for j, mode in enumerate(group.split()):
            yield f'{stage}-{i}-{j}-{mode}', 'base' if mode[0] == 'F' else 'E', mode[1] == 't'


def target(rows):
    rates = {name: [r['tps'] for r in rows if r['tag'] == name and not r['trace']]
             for name in ('base','E')}
    require(all(len(group) == 4 for group in rates.values()), 'calibration count')
    rate = int(min(map(median, rates.values()))*.75/1000)*1000
    require(rate >= 1000, 'calibration')
    return rate


def workload(rate):
    return ['-S','-c','16','-j','4','-s','10','--exit-on-abort'] + (['-R',str(rate)] if rate else [])


def session_query(app):
    return ("SELECT pid FROM pg_stat_activity WHERE backend_type = 'client backend' "
            "AND pid <> pg_backend_pid() "
            f"AND application_name = '{app}' AND datname = 'postgres' ORDER BY pid")


def workers(root, task, app, kw):
    require(task.poll() is None, 'pgbench stopped')
    client = sorted(int(p.name) for p in Path(f'/proc/{task.pid}/task').iterdir())
    query = session_query(app)
    inspector = dict(kw,env=dict(kw['env'],PGAPPNAME='wake-inspector'))
    db = list(map(int, sp.check_output([PG/'psql','-XAt','-h',root,'-p','55332',
                                       '-d','postgres','-c',query], timeout=3, **inspector).split()))
    identities = {}
    for group, tids in [('postgres',db),('pgbench',client)]:
        entries = []
        for tid in tids:
            path = Path('/proc')/str(tid)
            require(os.path.samefile(path/'exe', PG/group), 'process executable')
            info = dict(line.split(':',1) for line in (path/'status').read_text().splitlines() if ':' in line)
            require(info['Cpus_allowed_list'].strip() == '0-3', 'task CPU restriction')
            born = int((path/'stat').read_text().rsplit(') ',1)[1].split()[19])
            entries.append([tid,int(info['Tgid']),born])
        identities[group] = entries
    require(task.poll() is None, 'pgbench ended during identification')
    roles(identities, task.pid)
    return identities


def capture(opts, root, label, trace, out):
    from run import save
    user = pwd.getpwnam('postgres')
    app = 'w'+label
    kw = dict(cwd=root,user=user.pw_uid,group=user.pw_gid,extra_groups=[],text=True,
              env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(root),'PGAPPNAME':app})
    cmd = ['taskset','-c','0-3',PG/'pgbench','-h',root,'-p','55332',*opts,'postgres']
    with sp.Popen(cmd, stdout=sp.PIPE,stderr=sp.STDOUT,**kw) as task:
        try:
            time.sleep(1.5)
            first = workers(root,task,app,kw)
            lo = time.monotonic_ns()
            if trace:
                ids = [f'{p}:{tg}' for group in ('pgbench','postgres') for p,tg,_ in first[group]]
                with (out/(label+'.trace')).open('xb') as record, (out/(label+'.err')).open('xb') as error:
                    sp.run(['./watch',*ids],check=True,stdout=record,stderr=error,timeout=11)
            else:
                time.sleep(8.05)
            hi = time.monotonic_ns()
            second = workers(root,task,app,kw)
            require(first == second, 'threads changed')
            pg, _ = task.communicate(timeout=16)
            require(task.returncode == 0, 'pgbench exit')
            save('ids-'+label, dict(pid=task.pid, before=first, after=second, args=opts, lo=lo,hi=hi))
            return pg
        finally:
            if task.poll() is None:
                task.terminate()
                try:
                    task.wait(timeout=3)
                except sp.TimeoutExpired:
                    task.kill()
                    task.wait()


def run(replica):
    from run import get, measure, out, postgres, save, sha
    host = capacity()
    accounting = Path('/proc/sys/kernel/bpf_stats_enabled')
    require(accounting.read_text().strip() == '0' and get('state') == 'disabled', 'busy')
    digest = sha('bin/base/scx_lertick')
    seq = int(get('enable_seq'))
    rate = 0
    with postgres('0-3',major=18) as (bench,root,common):
        require(common == workload(0)[:-1], 'wrong workload')
        for stage in ('sat',):
            rows = []
            for label, tag, trace in layout(replica,stage):
                def client(*opts):
                    if '-l' in opts:
                        return capture(opts,root,label,trace,out)
                    warm = bench(*opts)
                    require('number of failed transactions: 0 (' in warm, 'warmup')
                    return warm
                measure(tag,label,DURATION,(client,root,workload(rate)))
                raw_samples(root,label,out)
                row = json.loads((out/(label+'.json')).read_text())['row']
                rows.append(dict(row,trace=trace))
            if not rate:
                rate = target(rows)
                print('OFFERED',rate)
    require(capacity() == host and get('state') == 'disabled' and accounting.read_text().strip() == '0'
            and int(get('enable_seq')) == seq+8 and sha('bin/base/scx_lertick') == digest,'cleanup')
    save('complete',dict(replica=replica,host=host,binary=digest,sequence=seq,target=rate))


def read(replica,path):
    import gzip
    m = json.loads((path/'complete.json').read_text())
    digest = m['binary']
    require(m['replica'] == replica and m['host']['cpus'] == list(range(4)) and
            (path/'hashes').read_text().splitlines().count(digest+'  bin/base/scx_lertick') == 1, 'receipt')
    rate, seq, result = 0, m['sequence'], {}
    expected = set()
    traced = set()
    for stage in ('sat',):
        rows = []
        for label,tag,trace in layout(replica,stage):
            expected.add(label)
            seq += tag != 'E'
            row = validate_window(path,label,tag,seq,digest,DURATION)
            pg = json.loads((path/(label+'.json')).read_text())['pg']
            rec = json.loads((path/('ids-'+label+'.json')).read_text())
            require(rec['args'] == workload(rate)+['-n','-T',str(DURATION),'-l','--sampling-rate=0.10',
                    '--log-prefix='+label], 'workload identity')
            require(rec['before'] == rec['after'] and 8 <= (rec['hi']-rec['lo'])/1e9 < 11, 'observer identity')
            membership = roles(rec['before'],rec['pid'])
            row.update(trace=trace)
            if trace:
                traced.add(label)
                receipt = json.loads((path/(label+'.trace')).read_text())
                row['roles'] = parse_trace(receipt, membership, rec['lo'], rec['hi'])
                row['routes'] = split(receipt, membership, rec['pid'])
            if rate:
                with gzip.open(path/(label+'.samples.gz'),'rb') as f:
                    row.update(lag(f,pg))
                row['kept_up'] = abs(row['tps']/rate-1) <= .02 and abs(row['tx']/(rate*DURATION)-1) <= .02
            else:
                require('rate limit schedule lag:' not in pg, 'unexpected target')
            rows.append(row)
        result[stage] = rows
        if not rate:
            rate = target(rows)
            require(rate == m['target'],'target receipt')
    require({p.stem for p in path.glob('*.trace')} == traced and
            {p.stem[4:] for p in path.glob('ids-*.json')} == expected and
            {p.stem for p in path.glob('[sr]*-*.json')} == expected,'inventory')
    return dict(target=rate,**result)


if __name__ == '__main__':
    mode, rep = sys.argv[1:]
    if mode == 'run':
        run(int(rep))
    elif mode == 'read':
        print(json.dumps(read(int(rep),Path('result')),indent=2))
    else:
        raise ValueError(mode)
