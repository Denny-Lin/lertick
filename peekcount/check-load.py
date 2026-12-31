# SPDX-License-Identifier: GPL-2.0-only
"""Bind guest live executable and kfunc records to the cloud-built binaries."""
from pathlib import Path
import re
import sys

HASH = r"[a-f0-9]{64}"
LINK = r"^LAB-KFUNC peekcount libbpf: extern \(func ksym\) 'scx_bpf_lab_peek_count': resolved to vmlinux \[[0-9]+\]$"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(mode, serial, hashes):
    names = ["base", "peekcount"]
    binary = {}
    for tag in names:
        digests = re.findall(rf"^({HASH})  bin/{tag}/scx_lertick$", hashes, re.M)
        require(len(digests) == 1, f"missing or duplicate build SHA for {tag}")
        binary[tag] = digests[0]
    require(binary["base"] != binary["peekcount"], "unexpected identical binary")
    require(serial.count("SHARE-FINISHED\nGUEST-EXIT 0\n") == 1, "guest did not finish")
    if mode == "service":
        require(re.findall(r"^SERVICE-BINARY (.+)$", serial, re.M) ==
                [f"{k} {binary[k]}" for k in names], "wrong service binary")
        require(len(re.findall(r"^LAB-KFUNC ", serial, re.M)) ==
                len(re.findall(LINK, serial, re.M)) == 1, "wrong service kfunc link")
        return
    require(mode == "pg", "unsupported evidence mode")
    _, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    require(len(blocks) == 32, "wrong PostgreSQL window count")
    observed = {"E": 0, "base": 0, "peekcount": 0}
    for i, block in enumerate(blocks, 1):
        header = block.splitlines()[0]
        match = re.fullmatch(rf"{i} (E|base|peekcount)", header)
        require(match, "wrong measure identity")
        tag = match[1]
        actual = re.findall(r"^LIVE-BINARY (.+)$", block, re.M)
        need = [] if tag == "E" else [f"{tag} {binary[tag]}"]
        require(actual == need, "wrong PostgreSQL binary")
        require(len(re.findall(r"^LAB-KFUNC ", block, re.M)) ==
                len(re.findall(LINK, block, re.M)) == (tag == "peekcount"), "wrong PostgreSQL kfunc link")
        observed[tag] += 1
    require(observed == {"E": 2, "base": 18, "peekcount": 12}, "wrong PostgreSQL test counts")


if __name__ == "__main__":
    _, mode, serial, hashes = sys.argv
    verify(mode, Path(serial).read_text(), Path(hashes).read_text())
