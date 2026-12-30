# SPDX-License-Identifier: GPL-2.0
"""Identify the object used by the exact Cargo bin, regardless of layout."""
import json
import sys
from pathlib import Path

messages = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
binary = Path(sys.argv[2]).resolve(strict=True)
targets = [
    m for m in messages
    if m.get("reason") == "compiler-artifact"
    and m.get("executable")
    and Path(m["executable"]).resolve() == binary
    and m["target"]["name"] == "scx_lertick"
    and m["target"]["kind"] == ["bin"]
]
if len(targets) != 1:
    raise ValueError(f"expected one scx_lertick compiler artifact, got {len(targets)}")
scripts = [
    m for m in messages
    if m.get("reason") == "build-script-executed"
    and m["package_id"] == targets[0]["package_id"]
]
if len(scripts) != 1:
    raise ValueError(f"expected one matching build-script result, got {len(scripts)}")
obj = (Path(scripts[0]["out_dir"]) / "bpf.bpf.o").resolve(strict=True)
if not obj.is_relative_to(Path("scx").resolve()):
    raise ValueError("BPF object is outside the build checkout")
data = obj.read_bytes()
if not data or data not in binary.read_bytes():
    raise ValueError("BPF object bytes are absent from the built loader")
print(obj)
