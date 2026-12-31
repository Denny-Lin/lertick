"""Prepare a profiling copy of the existing pinned guest driver."""
import hashlib
import shutil
import sys
from pathlib import Path

from schedule import rows

INIT_SHA = "418622568d7ad0ee44894387753d83912f3987a1a86a4b79eeac8ceaa7eee0de"

PREFLIGHT = r'''test "$(cat /cases)" = 'base E'
test "$seconds" -eq 30
/bin/guest-perf version
# These settings are only touched inside this disposable guest.
test -f /proc/sys/net/core/bpf_jit_kallsyms
printf '%s' 1 > /proc/sys/net/core/bpf_jit_kallsyms
for setting in bpf_jit_enable bpf_jit_harden bpf_jit_kallsyms; do
    if test -r "/proc/sys/net/core/$setting"; then
        echo "PROFILE-JIT $setting $(cat "/proc/sys/net/core/$setting")"
    fi
done
awk '$1 !~ /^0+$/ && $3 == "schedule" {found=1} END {exit !found}' /proc/kallsyms
echo "PROFILE-RATE-CEILING $(cat /proc/sys/kernel/perf_event_max_sample_rate)"
set -o pipefail
profile() {
    /bin/guest-perf record -a -C 0-7 -e cpu-clock:I -c 20000000 -P -m 256 \
        --clockid mono --call-graph fp,32 -o "$1" -- taskset 0xf /usr/bin/setpriv \
        --reuid=1000 --regid=1000 --clear-groups /usr/lib/postgresql/18/bin/pgbench \
        -h /tmp/pg -n -S -s 10 -c 16 -j 4 -T "$2" -l --sampling-rate=0.10 \
        --log-prefix="$3" postgres
}
stacks() {
    /bin/guest-perf script -i "$1" --ns --show-lost-events --no-inline \
        -F comm,pid,tid,cpu,misc,time,event,period,ip,sym,dso
}
profile perf-preflight.data 1 preflight-lat > perf-preflight.pgbench
/bin/guest-perf evlist -v -i perf-preflight.data > perf-preflight.events
cat perf-preflight.events
grep -Eq 'exclude_idle:[[:space:]]*1(,|[[:space:]]|$)' perf-preflight.events
echo 'PROFILE-EXCLUDE-IDLE 1'
stacks perf-preflight.data > perf-preflight.stacks
grep -Eq 'cpu-clock(:I)?:' perf-preflight.stacks
awk '$1 ~ /^[0-9a-f]+$/ && $1 !~ /^0+$/ && $2 ~ /^[A-Za-z_]/ &&
    $2 !~ /^(0x)?[a-fA-F0-9]+$/ && $NF == "([kernel.kallsyms])" {found=1}
    END {exit !found}' perf-preflight.stacks
echo "PROFILE-PREFLIGHT $(wc -l < perf-preflight.stacks) lines"
for row in $order; do
    tag=${row%:*}
    phase=${row#*:}'''

START = r'''    echo "MEASURE $i $tag"
    echo "PROFILE-PHASE $i $phase"
    if test "$tag" != E; then
        test "$(readlink /proc/"$pid"/exe)" = "/arms/$tag/scx_lertick"
        echo "PROFILE-LOADER $i $(sha256sum /proc/"$pid"/exe | cut -d ' ' -f 1)"
        awk -v row="$i" '$1 !~ /^0+$/ && $3 ~ /^bpf_prog_/ {n++}
            END {print "PROFILE-JIT-SYMBOLS", row, n+0}' /proc/kallsyms
    fi'''

ORIGINAL_WINDOW = '''    head -1 /proc/stat > stat0
    pg -n -S -s 10 -c 16 -j 4 -T "$seconds" -l --sampling-rate=0.10 --log-prefix="lat-$i" > summary
    head -1 /proc/stat > stat1'''

WINDOW = r'''    grep -E '^cpu[0-7] ' /proc/stat | sed "s/^/PROFILE-CPU-BEFORE $i /"
    head -1 /proc/stat > stat0
    /bin/profile-clock "$i" START
    if test "$phase" = profile; then
        profile "perf-$i.data" "$seconds" "lat-$i" > summary
    else
        pg -n -S -s 10 -c 16 -j 4 -T "$seconds" -l --sampling-rate=0.10 --log-prefix="lat-$i" > summary
    fi
    /bin/profile-clock "$i" END
    head -1 /proc/stat > stat1
    grep -E '^cpu[0-7] ' /proc/stat | sed "s/^/PROFILE-CPU-AFTER $i /"
    if test "$phase" = profile; then
        if /bin/guest-perf report --stdio -D -i "perf-$i.data" |
            awk '/PERF_RECORD_(LOST|THROTTLE|UNTHROTTLE)/{print; bad=1} END{exit bad+0}'; then
            echo "PROFILE-LOSS-CHECK $i 0"
        else
            echo "PROFILE-LOSS-CHECK $i 1"
        fi
        stacks "perf-$i.data" > "stacks-$i"
        test -s "stacks-$i"
        gzip -c "stacks-$i" > "stacks-$i.gz"
        echo "PROFILE-START $i $(sha256sum "stacks-$i.gz" | cut -d ' ' -f 1)"
        base64 "stacks-$i.gz"
        echo "PROFILE-END $i"
        rm "perf-$i.data" "stacks-$i" "stacks-$i.gz"
    fi'''


def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one init anchor: {old!r}")
    return text.replace(old, new, 1)


def prepare(source, target, replica):
    original = (source / "pin8/init").read_bytes()
    if hashlib.sha256(original).hexdigest() != INIT_SHA:
        raise ValueError("unexpected original pinned init")
    text = original.decode()
    start = text.index('case "$(cat /cases)" in\n')
    end = text.index("for tag in $order; do", start)
    order = " ".join(f"{arm}:{phase}" for arm, phase in rows(replica))
    text = text[:start] + f"order='{order}'\nexpected=24\n" + text[end:]
    text = replace_one(text, "for tag in $order; do", PREFLIGHT)
    text = replace_one(
        text,
        '            if grep -qx enabled "$s/state"; then break; fi',
        '''            if grep -qx enabled "$s/state" &&
                test "$(cat "$s/enable_seq")" -eq $((seq0+1)); then break; fi''',
    )
    text = replace_one(text, '    echo "MEASURE $i $tag"', START)
    text = replace_one(text, ORIGINAL_WINDOW, WINDOW)
    (target / "pin8").mkdir(parents=True, exist_ok=False)
    (target / "pin8/init").write_text(text)
    shutil.copy2(source / "pin8/kvm.sh", target / "pin8/kvm.sh")


if __name__ == "__main__":
    prepare(Path.cwd(), Path(sys.argv[1]), int(sys.argv[2]))
