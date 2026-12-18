#!/usr/bin/env python3
"""扫描 vivo vendor_boot.img 第一阶段 ramdisk 中的反 Root 模块 (vr.ko / vklp.ko) 及依赖关系。"""

import struct
import subprocess
import sys


def align(x: int, p: int) -> int:
    return ((x + p - 1) // p) * p


def main() -> None:
    if len(sys.argv) != 2:
        print(f"用法: python3 {sys.argv[0]} <vendor_boot.img>")
        sys.exit(1)

    vboot = sys.argv[1]
    with open(vboot, "rb") as f:
        hdr = f.read(4096)
    if hdr[:8] != b"VNDRBOOT":
        print("错误: 不是合法的 vendor_boot.img (缺少 VNDRBOOT 魔数)")
        sys.exit(1)

    ver, page, _, _, vramdisk_sz = struct.unpack_from("<5I", hdr, 8)
    hdr_sz, dtb_sz, _, _, tbl_num, tbl_ent_sz = struct.unpack_from(
        "<IIQIII", hdr, 28 + 2048 + 20
    )
    off_rd = align(hdr_sz, page)
    off_tbl = align(align(off_rd + vramdisk_sz, page) + dtb_sz, page)

    with open(vboot, "rb") as f:
        if ver >= 4 and tbl_num > 0:
            f.seek(off_tbl)
            r_sz, r_off, _ = struct.unpack_from("<3I", f.read(tbl_ent_sz), 0)
            f.seek(off_rd + r_off)
            rd_raw = f.read(r_sz)
        else:
            f.seek(off_rd)
            rd_raw = f.read(vramdisk_sz)

    cpio = subprocess.check_output(["lz4", "-d", "-c"], input=rd_raw)
    i = 0
    while i + 110 <= len(cpio) and cpio[i : i + 6] == b"070701":
        fsize = int(cpio[i + 54 : i + 62], 16)
        nsize = int(cpio[i + 94 : i + 102], 16)
        name = cpio[i + 110 : i + 110 + nsize - 1].decode("utf-8", "replace")
        pos = (i + 110 + nsize + 3) & ~3
        if name == "TRAILER!!!":
            break
        data = cpio[pos : pos + fsize].decode("utf-8", "replace")
        if name.endswith("modules.load"):
            hits = [
                ln.strip()
                for ln in data.splitlines()
                if any(k in ln for k in ("vr.ko", "vklp.ko", "mkp.ko", "vsec"))
            ]
            print(f"[{name}] 命中模块: {hits}")
        if name.endswith("modules.dep"):
            for ln in data.splitlines():
                if any(
                    f"/{k}.ko" in ln or ln.startswith(f"{k}.ko")
                    for k in ("vr", "vklp")
                ):
                    print(f"[{name}] 依赖关系: {ln}")
        i = (pos + fsize + 3) & ~3


if __name__ == "__main__":
    main()
