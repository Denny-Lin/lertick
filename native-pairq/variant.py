# SPDX-License-Identifier: GPL-2.0-only
"""Build the isolated queue-pairing experiment from the pinned F source."""
from hashlib import sha256
from pathlib import Path

def one(s, before, after):
    if s.count(before) != 1:
        raise ValueError(before)
    return s.replace(before, after)

b=Path('src/bpf/main.bpf.c').read_bytes()
if sha256(b).hexdigest()!='de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
    raise ValueError('F mismatch')
s=b.decode()
s=one(s,"on the preferred DSQ of the CPU\n * they are queued on,",
        "on a preferred DSQ shared\n * by adjacent CPU IDs,")
s=one(s,"dsq = PREFERRED_DSQ(cpu);","dsq = PREFERRED_DSQ((u32)cpu & ~1U);")
s=one(s,"the CPU they are queued on, which every CPU reads.",
        "their CPU pair, which every CPU reads.")
s=one(s,"which waits in every CPU's preferred DSQ, all",
        "which waits in the pairs' preferred DSQs,")
s=one(s,""" * to that CPU, which only it reads. The other prefers that CPU for movable
 * work, which must still be visible to every CPU that can run it. A list""",
        """ * to that CPU, which only it reads. Of the other queues the even IDs
 * serve pairs for movable work. Odd IDs remain unused. A list""")
start=s.index(" * head found first: this CPU's preferred DSQ, read first")
end=s.index(" */",start)
s=s[:start]+""" * head found first. This experiment pairs adjacent CPU IDs and
 * tries the dispatching CPU's pair first. Within a pair, vtime ties
 * follow insertion order. Every CPU still checks every pair on a
 * complete scan, including an unpaired last CPU. The even number
 * names a queue, not a destination CPU. Keep all allocated DSQ IDs.
"""+s[end:]
s=one(s,"u64 best = PREFERRED_DSQ(cpu), raw = 0, at = 0;",
        "u32 local = (u32)cpu / 2, groups = cpus - cpus / 2;\n"
        "\tu64 best = PREFERRED_DSQ(2 * local), raw = 0, at = 0;")
s=one(s,'if (fold_head(PREFERRED_DSQ(cpu), cpu,','if (fold_head(PREFERRED_DSQ(2 * local), cpu,')
s=one(s,"""bpf_for(i, 0, cpus) {
		if (i != (u32)cpu &&
		    fold_head(PREFERRED_DSQ(i), cpu,""","""bpf_for(i, 0, groups) {
		if (i != local &&
		    fold_head(PREFERRED_DSQ(2 * i), cpu,""")
s=one(s,"then within the all-CPU list this CPU's preferred DSQ",
        "then within the all-CPU list this CPU's")
s=one(s," * (see weigh_all()), the other preferred DSQs, then the DSQs of this CPU's",
        " * pair (see weigh_all()), the other pairs, then the DSQs of this CPU's")
Path('result/pairq.bpf.c').write_text(s)
for tag,x,y in [
    ('route','dsq = PREFERRED_DSQ((u32)cpu & ~1U);','dsq = PREFERRED_DSQ(cpu);'),
    ('odd','groups = cpus - cpus / 2;', 'groups = cpus / 2;'),
    ('order','local = (u32)cpu / 2,','local = 0,'),
    ('skip','if (i != local &&','if (i != local && i != 1 &&')]:
    Path('result',tag+'.bpf.c').write_text(one(s,x,y))
