#!/usr/bin/env python3
"""Generate FXM6000 VID 01080281 local provisioning files; NEVER writes a device."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zlib

PARTS = "/soc/spi@10d0f000/flash@0/partitions"
LAYOUT = {
    0x0000000: ("boot", 0x200000), 0x0200000: ("kernel0", 0x2000000),
    0x2200000: ("kernel1", 0x2000000), 0x4200000: ("others", 0x600000),
    0x4800000: ("parameter tags", 0x400000), 0x4c00000: ("usercfg", 0x800000),
    0x5400000: ("middleware", 0x400000), 0x5800000: ("wlan", 0x400000),
    0x5c00000: ("phoneapp0", 0x200000), 0x5e00000: ("phoneapp1", 0x200000),
    0x6000000: ("osgi0", 0x2d00000), 0x8d00000: ("osgi1", 0x2d00000),
    0xba00000: ("plugin_data", 0x3b60000), 0xf560000: ("GN25L95_datas", 0xa0000),
    0xf600000: ("reserved-tail", 0xa00000),
}
VID = "conf@01080281"
PREFIX = 0x800000
HEADER = 480

def need(condition, message):
    if not condition:
        raise ValueError(message)

def run(*cmd):
    return subprocess.check_output([str(x) for x in cmd], text=True).strip()

def get(dtb, node, prop, fmt="s"):
    return run("fdtget", "-t", fmt, dtb, node, prop)

def check_base(dtb):
    need(get(dtb, "/", "compatible").split()[0] == "cmcc,fxm6000-spinand", "wrong board")
    nodes = set(run("fdtget", "-l", dtb, PARTS).splitlines())
    need(nodes == {f"partition@{offset:x}" for offset in LAYOUT}, "wrong partition set")
    for offset, (label, size) in LAYOUT.items():
        node = f"{PARTS}/partition@{offset:x}"
        need(get(dtb, node, "label") == label, f"wrong label: {label}")
        need([int(x, 16) for x in get(dtb, node, "reg", "x").split()] == [offset, size],
             f"wrong partition bounds: {label}")
        get(dtb, node, "read-only", "x")

def put(dtb, node, prop, fmt, *values):
    run("fdtput", "-t", fmt, dtb, node, prop, *values)

def dtb_for(base, target, prep):
    shutil.copyfile(base, target)
    put(target, PARTS + "/partition@200000", "reg", "x", "0x200000", "0x800000")
    node = PARTS + "/partition@a00000"
    run("fdtput", "-c", target, node)
    put(target, node, "reg", "x", "0xa00000", "0x1800000")
    put(target, node, "label", "s", "fxm-ubi-prep" if prep else "ubi")
    if not prep:
        put(target, node, "compatible", "s", "linux,ubi")
    put(target, "/", "model", "s", "CMCC FXM6000 SPI-NAND 01080281" + (" (persistence prep)" if prep else ""))

def check_stock(stock, tmp):
    raw = stock.read_bytes()
    need(len(raw) == 0x2000000, "supply the complete original ECC-corrected 32MiB kernel0 slot")
    h = bytearray(raw[:HEADER])
    word = lambda x: struct.unpack_from("<I", h, x)[0]
    need(h[:4] == b"\x99" * 4, "unknown OEM wrapper")
    size = word(0x58)
    need(0 < size <= len(raw) - HEADER and word(0x54) == word(0x68) and 0 <= word(0x54) - size - HEADER < 16,
         "invalid OEM wrapper sizes")
    need(zlib.crc32(h[0x14:0x110]) == word(0x110), "bad original header CRC")
    fit = raw[HEADER:HEADER + size]
    need(fit[:4] == b"\xd0\x0d\xfe\xed" and zlib.crc32(fit) == word(0x60), "bad OEM FIT CRC/magic")
    path = tmp / "stock.itb"
    path.write_bytes(fit)
    need(VID in run("fdtget", "-l", path, "/configurations").splitlines(), "OEM FIT lacks exact VID")
    return h

def wrap(header, fit):
    need(fit[:4] == b"\xd0\x0d\xfe\xed", "invalid candidate FIT")
    h = bytearray(header)
    for offset, value in [(0x54, len(fit)+HEADER), (0x58, len(fit)),
                          (0x60, zlib.crc32(fit)), (0x68, len(fit)+HEADER)]:
        struct.pack_into("<I", h, offset, value)
    struct.pack_into("<I", h, 0x110, zlib.crc32(h[0x14:0x110]))
    out = bytes(h) + fit
    out += b"\xff" * ((-len(out)) % 2048)
    need(len(out) <= PREFIX, "wrapped FIT exceeds 8MiB partition")
    return out

def make_fit(work, kind, kernel, dtb, mkimage):
    # Inputs in temporary directory have fixed safe names.
    its = work / (kind + ".its")
    its.write_text(f"""/dts-v1/;
/ {{
 description = "FXM6000 SPI-NAND 01080281 {kind}";
 #address-cells = <2>;
 images {{
  kernel-1 {{ description = "Linux {kind}"; data = /incbin/("{kernel.name}"); type = "kernel"; arch = "arm64"; os = "linux"; compression = "gzip"; load = <0 0x80200000>; entry = <0 0x80200000>; hash-1 {{ algo = "crc32"; }}; hash-2 {{ algo = "sha1"; }}; }};
  fdt-1 {{ description = "CMCC FXM6000 SPI NAND"; data = /incbin/("{dtb.name}"); type = "flat_dt"; arch = "arm64"; compression = "none"; hash-1 {{ algo = "crc32"; }}; hash-2 {{ algo = "sha1"; }}; }};
 }};
 configurations {{
  default = "{VID}";
  config-1 {{ description = "FXM6000 {kind}"; kernel = "kernel-1"; fdt = "fdt-1"; }};
  {VID} {{ description = "FXM6000 {kind}"; kernel = "kernel-1"; fdt = "fdt-1"; reg = <0 0 0>; }};
 }};
}};
""")
    fit = work / f"fxm6000-persist24-{kind}.itb"
    run(mkimage, "-f", its, fit)
    need(get(fit, "/configurations", "default") == VID, "bad generated FIT config")
    return fit

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ram-fit", "image", "rootfs", "stock-kernel0", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--mkimage", default="mkimage")
    parser.add_argument("--ubinize", default="ubinize")
    parser.add_argument("--dumpimage", default="dumpimage")
    args = parser.parse_args()
    need(not args.out.exists(), "output directory must not exist")
    with tempfile.TemporaryDirectory(prefix="fxm6000-pack-") as tmpdir:
        work = Path(tmpdir)
        header = check_stock(args.stock_kernel0, work)
        base = work / "base.dtb"
        ram = work / "kernel-initramfs.gz"
        run(args.dumpimage, "-T", "flat_dt", "-p", "0", "-o", ram, args.ram_fit)
        run(args.dumpimage, "-T", "flat_dt", "-p", "1", "-o", base, args.ram_fit)
        check_base(base)
        need(get(args.ram_fit, "/images/kernel-1", "compression") == "gzip", "RAM kernel is not gzip")
        normal = work / "kernel-normal.gz"
        with normal.open("wb") as f:
            subprocess.run(["gzip", "-n", "-9", "-c", str(args.image)], stdout=f, check=True)
        rootfs = work / "root.squashfs"
        shutil.copyfile(args.rootfs, rootfs)
        need(rootfs.stat().st_size < 8*1024*1024 and rootfs.open("rb").read(4) == b"hsqs",
             "rootfs must be squashfs smaller than 8MiB")
        cfg = work / "ubinize.cfg"
        cfg.write_text(f"""[rootfs]
mode=ubi
image={rootfs}
vol_id=0
vol_type=dynamic
vol_name=rootfs
vol_size=8MiB
[rootfs_data]
mode=ubi
vol_id=1
vol_type=dynamic
vol_name=rootfs_data
vol_size=1MiB
vol_flags=autoresize
""")
        ubi = work / "fxm6000-rootfs-24m.ubi"
        run(args.ubinize, "-o", ubi, "-m", "2048", "-p", "131072", "-s", "2048", "-O", "2048", cfg)
        need(ubi.stat().st_size <= 0x1800000, "UBI image too large")
        products = [ubi, rootfs]
        for kind, kernel in (("prep", ram), ("final", normal)):
            dtb = work / f"fxm6000-persist24-{kind}.dtb"
            dtb_for(base, dtb, kind == "prep")
            fit = make_fit(work, kind, kernel, dtb, args.mkimage)
            products.extend([dtb, fit])
            if kind == "final":
                wrapped = work / "fxm6000-persist24-final-kernel0-prefix.bin"
                wrapped.write_bytes(wrap(header, fit.read_bytes()))
                products.append(wrapped)
        args.out.mkdir()
        manifest = {}
        for src in products:
            shutil.copyfile(src, args.out / src.name)
            manifest[src.name] = {"bytes": src.stat().st_size, "sha256": hashlib.sha256(src.read_bytes()).hexdigest()}
        (args.out / "SHA256.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(json.dumps(manifest, indent=2))
        print("LOCAL ONLY: wrapped image preserves bytes from your original OEM header; do not distribute it.")

if __name__ == "__main__":
    main()