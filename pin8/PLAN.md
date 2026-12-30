# Stable-head confirmation

The hypothesis is that avoiding iterator advancement on a stable head reduces
the rate of exhausted dispatches per enqueue and improves read-only throughput.
Use the same F source, Linux guest on GitHub and CPU mask 0–3 of eight as in
[the first comparison](https://github.com/Denny-Lin/lertick/actions/runs/52768298619).
Keep all rows. EEVDF opens and closes the run.

Each of three blocks starts with two unchanged F runs. Four adjacent pairs
follow, two in each order. Report the median log ratio in each block, the
median over the twelve pairs and the three F repeat ratios. Read p99, p99.9
and busy CPU per transaction alongside throughput. The other trials are absent.

Look for higher TPS in at least ten pairs and all three block medians,
with the overall median larger than every absolute repeat change. Require
no increase in the median CPU or either tail, no missing service in the
separate worker check and no scheduler error. Keep the result exploratory
even if it passes. This comparison alone cannot settle concurrent semantics.
