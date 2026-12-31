# Compiler configuration screen for F

This batch samples code generation without changing the scheduler source,
slice, task order, wake mode, or accounting rules. Use Clang 20 and the
original BPF build flags as the baseline. Draw three out of six option
sets with seed `20261231` before measuring any of them. The recorded draw
is `-Os`, `-O3 -fno-unroll-loops`, and `-O1`. Save rejected builds and
measure each changed object separately. An identical object needs no
timed comparison.

The compiler wrapper preserves the original arguments and only adds the
drawn options to compilation of Lertick's `main.bpf.c` for the BPF target.
Both arms compile from the exact same F source. Record the effective
compiler arguments, compiler version, raw compiler output, linked object,
disassembly and executable digest. Check that the arguments before the
override match, including digests for the libbpf headers unpacked into
temporary directories. Verify that libbpf-cargo's linked object is
embedded in the rebuilt loader.

Run each configuration on two hosted GitHub x86 allocations. The
eight-vCPU guest uses the stock Ubuntu Linux 7.0 image with scheduler,
kernel and machine held fixed within each comparison. Compare with
unchanged F and EEVDF. First check service on 1–8 CPUs and rebinds. Then
use six-second untraced PG18 read-only windows, scale 10, 16 clients,
four client threads and CPU mask 0–3. Use 12 adjacent counterbalanced
candidate pairs, three same-F pairs and EEVDF bookends per guest.

On both allocations, a candidate needs at least 10/12 better pairs and
a median improvement beyond same-F variation for each of TPS, p99 and
p99.9. Report system CPU, busy CPU and guest steal as secondary outcomes.
Only an arm passing all three metrics advances to new allocations and
30-second confirmation. If no arm passes, retain F and end this batch.
Screening cannot establish a sustained gain.
