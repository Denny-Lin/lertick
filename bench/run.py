# SPDX-License-Identifier: GPL-2.0
import contextlib, hashlib, json, math, os, pwd, re, signal, subprocess as sp
import sys, tempfile, time
from pathlib import Path

out = Path('result')
out.mkdir(exist_ok=True)
scx = Path('/sys/kernel/sched_ext')
def check(test, *reason):
    if not test:
        raise RuntimeError(reason)

def save(key, data):
    with (out/(key+'.json')).open('x') as f:
        json.dump(data, f, sort_keys=True, indent=1)

def run(cmd, **kw):
    p = sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT, text=True, timeout=kw.pop('timeout',60), **kw)
    if p.returncode:
        print(p.stdout[-2000:])
        p.check_returncode()
    return p.stdout

def get(k):
    return (scx/k).read_text().strip()

def sha(exe):
    return hashlib.sha256(Path(exe).read_bytes()).hexdigest()

def args(exe):
    return [str(exe)]+(['--verbose'] if exe.parent.name in ('diag','deep') else [])

def identity(task, seq, exe, argv=None):
    check(int(get("enable_seq")) == seq, "enable_seq", seq)
    if not task:
        check(get("state") == 'disabled', "unexpected scheduler")
        return
    check(task.poll() is None and get("state") == 'enabled', "loader", task.poll())
    check(os.path.samefile('/proc/%d/exe'%task.pid, exe), "loader file")
    expected = args(exe) if argv is None else argv
    check(Path('/proc/%d/cmdline'%task.pid).read_bytes() == b''.join(os.fsencode(x)+b'\0' for x in expected), 'argv')
    events = get("root/events")
    for suffix in ('EXITING','MIGRATION_DISABLED'):
        check(re.findall(r'^SCX_EV_ENQ_SKIP_'+suffix+r'\s+(\d+)$',events,re.M)==['0'],events)
    return events

@contextlib.contextmanager
def loaded(tag, label, extra=()):
    check(get('state') == 'disabled','not idle')
    seq = int(get('enable_seq'))
    if tag == 'E':
        with contextlib.nullcontext():
            yield lambda: identity(None, seq, None), {'seq':seq}
        identity(None, seq, None)
        return
    exe = (Path('bin')/tag/'scx_lertick').resolve()
    argv = [*args(exe), *extra]
    log = out/(label+'.loader')
    digest = sha(exe)
    with log.open('xb') as f:
        task = sp.Popen(argv,stdout=f,stderr=sp.STDOUT)
        try:
            for _ in range(200):
                if task.poll() is not None or (
                        get("state") == 'enabled' and int(get("enable_seq")) == seq + 1):
                    break
                time.sleep(.05)
            time.sleep(.25)
            test = lambda: identity(task,seq+1,exe,argv)
            before = test()
            info = {'seq':seq+1,'sha':digest,'before':before}
            if extra:
                info['argv'] = argv
            yield test, info
            test()
        finally:
            if task.poll() is None:
                task.send_signal(signal.SIGINT)
            rc = task.wait(timeout=15)
            text = log.read_text(errors='replace')
            if rc or 'EXIT: unregistered from user space' not in text:
                print(text[-4000:])
                raise RuntimeError(('exit',rc))
            check(get('state')=='disabled' and int(get('enable_seq'))==seq+1, 'cleanup')

def snap(tag):
    if tag=='E':
        return {}
    return json.loads(run(['./snap','diag' if tag in ('deep','diag') else 'base']))

def delta(a,b):
    result={}
    check(a.keys()==b.keys(),'maps changed')
    for key in a:
        check(a[key]['id']==b[key]['id'],'map id')
        rows=[[v-u for u,v in zip(x,y,strict=True)] for x,y in zip(a[key]['data'],b[key]['data'],strict=True)]
        check(all(min(r)>=0 for r in rows),'decreased')
        cpus=len(os.sched_getaffinity(0))
        if key=='stats':
            check(len(rows)==9*cpus,'stats')
            result['stats']=[sum(r[0] for r in rows[i:i+cpus]) for i in range(0,len(rows),cpus)]
        else:
            check(len(rows)==cpus,'cost')
            for row in rows:
                check(abs(row[5]+row[6]-row[9])<=1,'scan timer')
            agg=[sum(r) for r in zip(*rows,strict=True)]
            result.update(n=agg[:16],ns=agg[16:32])
    if 'n' in result:
        n=result['n']
        check(n[9]>0 and sum(n[:5])>0 and n[7]>0,'empty timers')
        check(abs(sum(n[:5])-result['stats'][6]) < 500+sum(n[:5])*.02, "read mismatch")
    return result

def cpu():
    return [int(v) for v in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]

def clocked(f):
    a=cpu()
    start=time.monotonic()
    data=f()
    dt=time.monotonic()-start
    b=cpu()
    return data, dict(wall=dt,hz=os.sysconf('SC_CLK_TCK'),a=a,b=b)

@contextlib.contextmanager
def postgres(cores, *, major=None):
    root=Path(tempfile.mkdtemp(prefix='lab-pg-'))
    acct=pwd.getpwnam("postgres")
    os.chown(root,acct.pw_uid,acct.pw_gid)
    pg = (Path('/usr/lib/postgresql') / str(major) / 'bin' if major is not None else
          sorted(Path('/usr/lib/postgresql').glob('*/bin/pgbench'))[-1].parent)
    def pgcmd(cmd,*args,**kw):
        return run(['taskset','-c',cores,str(pg/cmd),*args],cwd=root,user=acct.pw_uid,
                   group=acct.pw_gid,extra_groups=[],env={'LC_ALL':'C','PATH':'/usr/bin:/bin','HOME':str(root)},**kw)
    pgcmd('initdb','-D','data','--no-locale','--auth-local=trust','--auth-host=reject')
    pgcmd('pg_ctl','-D','data','-l','server.log','-o','-p 55332 -k '+str(root)+' -c listen_addresses=','-w','start')
    try:
        check(os.sched_getaffinity(int((root/'data/postmaster.pid').read_text().split()[0]))==
              set(range(int(cores.split('-')[1])+1)), 'server cpus')
        def bench(*args):
            if args == ('--version',):
                return pgcmd('pgbench', '--version')
            return pgcmd('pgbench','-h',str(root),'-p','55332',*args,'postgres',timeout=100)
        print(bench('--version').strip(),cores)
        bench('-i','-s','10','-q')
        common=['-S','-c','16','-j','4','-s','10']
        bench(*common,'-T','3')
        yield bench,root,common
    finally:
        pgcmd('pg_ctl','-D','data','-m','fast','-w','stop')

def measure(tag, label, seconds, client):
    bench,root,common=client
    with loaded(tag,label) as (verify,info):
        bench(*common,'-n','-T','2')
        verify()
        begin=snap(tag)
        data,clocks=clocked(lambda: bench(*common,'-n','-T',str(seconds),'-l','--sampling-rate=0.10','--log-prefix='+label))
        end=snap(tag)
        info['after']=verify()
    check('number of failed transactions: 0 (' in data,data)
    tx=int(re.search(r'number of transactions actually processed:\s*(\d+)',data)[1])
    tps=float(re.search(r'^tps = ([0-9.]+)',data,re.M)[1])
    values=[]
    for log in root.glob(label+'.*'):
        values.extend(int(l.split()[2]) for l in log.read_text().splitlines())
    values.sort()
    check(.08*tx < len(values) < .12*tx,'sample',len(values),tx)
    p99,p999=(values[math.ceil(q*len(values))-1] for q in (.99,.999))
    row=dict(tag=tag,label=label,tx=tx,tps=tps,p99=p99,p999=p999,samples=len(values),**clocks,**delta(begin,end))
    save(label,dict(row=row,pg=data,begin=begin,end=end,loader=info))
    print('ROW',json.dumps(row,separators=(',',':')))

def main():
    check(os.sched_getaffinity(0)==set(range(4)), '4 vCPU required')
    print(os.uname().machine,os.uname().release)
    for cores in ['0-1','0-3']:
        with postgres(cores) as client:
            for i,tag in enumerate('E base diag deep deep diag base E'.split()):
                measure(tag,'pg'+cores[-1]+'-'+str(i)+'-'+tag,6,client)
    print('FINISHED',get('state'))

if __name__=='__main__':
    main()
