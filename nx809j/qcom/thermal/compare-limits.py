# SPDX-License-Identifier: GPL-2.0-only
"""Pinned ARM64 battery limits and thermal CPU hotplug comparisons."""
import csv
import ctypes as ct
import hashlib
from itertools import product
from pathlib import Path
import runpy
import sys

from unicorn.arm64_const import UC_ARM64_REG_X0

here = Path(__file__).resolve().parent
base = runpy.run_path(str(here/"compare.py"))
emu, require = base["emu"], base["require"]
A, B, C, D = range(0x300000, 0x304000, 4096)
MASK = 0xffffffff
names = ["bcl_read_vbat_tz", "bcl_set_adc_value", "bcl_config_vph_cb",
         "bcl_write_vbat_tz", "bcl_set_lbat", "bcl_read_lbat", "bcl_handle_irq",
         "cpu_hot_execute_cdev", "cpu_hot_hp_online", "cpufreq_cdev_hp_online"]


class Limits(base["Thermal"]):
    def __init__(self, path, i):
        self.i = i
        self.targets = [names[i]]
        if i in (2, 3):
            self.targets.append(names[1])
        emu["Module"].__init__(self, path)

    def call(self, u, pc, size, data):
        name = self.stub[pc]
        a, b, c, d = [u.reg_read(UC_ARM64_REG_X0+j) for j in range(4)]
        rc = 0
        if name in ("regmap_read", "regmap_bulk_read"):
            require(a == D and not self.depth, name)
            self.x = b
            self.y = d if name == "regmap_bulk_read" else 1
            if not self.error:
                self.put(c, self.sample, 4 if self.y == 1 else 2)
            rc = self.error
        elif name == "regmap_write":
            require(a == D and self.depth == int(self.i == 3), name)
            self.x, self.y = b, c
            rc = self.error
        elif name == "blocking_notifier_call_chain":
            require(self.depth and self.get(c, 4) == self.sample, name)
            self.extra = b+1
        elif name == "thermal_zone_device_update":
            require(a == A and b == 2 and not self.depth, name)
            self.extra += 1
        elif name in ("enable_irq", "disable_irq_nosync", "irq_set_irq_wake"):
            require(self.depth and a == self.cpu, name)
            code = {"enable_irq": 1, "disable_irq_nosync": 2, "irq_set_irq_wake": 4-b}[name]
            self.x, self.y = self.x*10+code, a
        elif name in ("remove_cpu", "add_cpu"):
            require(not self.depth, name)
            self.x, self.y = (1 if name == "remove_cpu" else 2), a
            rc = self.error
        elif name == "queue_work_on":
            require(self.depth and a == 32, name)
            self.x += 1
            self.y |= 1 << self.work.index(c)
            rc = 1
        else:
            return super().call(u, pc, size, data)
        u.reg_write(UC_ARM64_REG_X0, rc & emu["MASK"])

    def evaluate(self, a, b, c, err):
        i = self.i
        self.u.mem_write(A, bytes(16384))
        self.extra = self.x = self.y = 0
        self.cpu, self.sample, self.error = a, b, err
        if i < 7:
            self.put(A+0x418, B)
            self.put(B+0xb0, C)
            self.put(B+0x10, 3750, 4)
            self.put(C+8, D)
            self.put(C+16, 256, 2)
            self.put(C+18, a, 1)
            self.put(C+39, bool(c & 2), 1)
            self.put(C+0x760, self.sym["pmh0101_data" if c & 1 else "pmih010x_data"])
            self.put(B+20, 3000 if c & 4 else 0, 4)
            self.put(B, a, 4)
            self.put(B+4, a, 4)
            self.put(B+72, c & 1, 1)
            self.put(B+76, a, 4)
            self.put(B+168, A if c & 1 else 0)
            if i == 2:
                self.put(D, b, 4)
            args = ((A, D), (C, a, b, D), (C+0x768, a, D),
                    (A, A+0x5a0+232*a, b), (A, 0, b), (A, D), (7, B))[i]
        elif i == 7:
            self.put(B, a, 4)
            self.put(B+4, b, 1)
            self.put(B+5, c, 1)
            args = (B+80,)
        else:
            head = self.sym["cpu_hot_cdev_list" if i == 8 else "qti_cpufreq_cdev_list"]
            self.put(head, B)
            self.work = []
            for j, cpu in enumerate((2, 7, 2)):
                node = B+256*j
                self.put(node, node+256 if j < 2 else head)
                self.put(node+(16 if i == 8 else 24), cpu, 4)
                self.put(node+(24 if i == 8 else 16), D if b & (1 << j) else 0)
                if i == 8:
                    self.put(node+20, (c >> j) & 1, 1)
                self.work.append(node+(64 if i == 8 else 152))
            args = (a,)
        rc = self.run(names[i], *args) & MASK
        value = self.get(D, 4) if i in (0, 1, 5) else 0
        if i in (0, 5):
            self.extra = self.get(B+16, 4)
        if i == 4:
            value = self.get(B+72, 1)
        if i == 7:
            rc, value = 0, self.get(B+5, 1)
        return rc, value, self.extra, self.x, self.y


def cases(i):
    errors = (0, -5)
    if i == 0:
        return ((rev, raw, 0, error) for rev in (4, 5)
                for raw in (range(256) if rev == 4 else range(32768))
                for error in errors)
    if i <= 3:
        volts = sorted({-1, 0, 1, *(v+j for v in range(1500, 4001, 25) for j in (-1, 0, 1))})
        return product(range(3), volts, range(8 if i == 3 else 4), errors)
    if i == 4:
        return product((0, 1, 255), (-1, 0, 1, 2147483647), range(2), (0,))
    if i == 5:
        return product(range(4, 9), range(256), (0,), errors)
    if i == 6:
        return product((1, 2, 4), range(256), range(2), errors)
    if i == 7:
        return product(range(8), range(2), range(2), (0, -5, 1))
    return product((0, 2, 7), range(8), range(8 if i == 8 else 1), (0,))


def main(boot, lib):
    evaluate = ct.CDLL(str(lib.resolve())).evaluate
    evaluate.argtypes = [ct.c_int]*5 + [ct.POINTER(ct.c_uint)]
    evaluate.restype = None
    with (here.parents[1]/"vendor.tsv").open() as f:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
    total = 0
    for i, target in enumerate(names):
        module = "bcl_pmic5" if i < 7 else "cpu_hotplug" if i < 9 else "qti_cpufreq_cdev"
        path = boot/(module+".ko")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.name], path)
        stock = Limits(path, i)
        count = 0
        for args in cases(i):
            out = (ct.c_uint*5)()
            evaluate(i, *args, out)
            expected = stock.evaluate(*args)
            require(tuple(out) == expected, (target, args, tuple(out), expected))
            a, b, c, err = args
            if i == 0:
                missing = b == (127 if a == 4 else 32767)
                mv = b*49827//1000 if a == 4 else ((b*194637) & MASK)//1000000
                cached = 3750 if err or missing else mv
                check = (err & MASK, 0 if err else cached, cached, 0x176, a-3)
            elif i <= 3:
                low, high = (1500, 4000) if c & 1 else (2250, 3600)
                if not low <= b <= high or (i == 3 and c & 4 and b < 3000):
                    check = (-22 & MASK, 0, 0, 0, 0)
                else:
                    code = (b-low)//25
                    if not c & 1 and not a:
                        code = b*(1000 if c & 2 else 2000)//49827
                    notify = i == 3 and not c & 1 and not err
                    addr = 0x147 if not a and c & 1 else 0x148+a
                    check = (err & MASK, code if i == 1 else 0, a+1 if notify else 0, addr, code)
            elif i == 4:
                on = int(b != 2147483647) if a else c
                change = on != c
                check = (0, on, 0, (13 if on else 24) if change else 0, a if change else 0)
            elif i == 5:
                rc = err or (0 if 5 <= a <= 7 else -19)
                val = 0 if rc else b & (1 << (a-5))
                check = (rc & MASK, val, 3750 if rc else val, 0x108, 1)
            elif i == 6:
                check = (1, 0, int(bool(c and not err and a & b)), 0x108*c, c)
            elif i == 7:
                change = b == c
                success = err >= 0 if b else err == 0
                check = (0, 1-c if change and success else c, 0,
                         (1 if b else 2) if change else 0, a if change else 0)
            else:
                matches = {0: 0, 2: 1 if i == 8 else 5, 7: 2}[a]
                queued = matches & ~b
                veto = i == 8 and matches & b & c
                check = (0x8002 if veto else 0, 0, 0, queued.bit_count(), queued)
            require(expected == check, (target, args, expected, check))
            count += 1
        print(module, target, count)
        total += count
    print("Matching stock and extracted-source cases", total)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
