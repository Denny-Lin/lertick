# Empty queue branch hint result

Clang 20 generated the same BPF instructions after adding
`__builtin_expect(!p, 1)` around F's Linux 7.0 queue peek. Keep F.

[GitHub Actions run 52972740136](https://github.com/Denny-Lin/lertick/actions/runs/52972740136)
built `90e7c08b6bc1a2c8853b8c08fb42bf466ad7d937` on Ubuntu 26.04
x86-64 and AArch64. In each job the program was rebuilt separately
with and without the hint. Both Cargo records showed `fresh: false`
and each object was checked against its built loader.

The disassembly and symbol relocations of `earliest_allowed()`
were identical. A byte comparison found all 15 executable sections
and all ELF relocation sections unchanged on both builders.
The only changed section contents were in `.BTF` and `.BTF.ext`.
Function info and decoded CO-RE relocations matched, and one
source line record changed in `.text` to show the new spelling.
No program was loaded and no timings were collected.
