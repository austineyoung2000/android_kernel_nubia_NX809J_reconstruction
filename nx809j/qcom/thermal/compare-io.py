# SPDX-License-Identifier: GPL-2.0-only
"""Exercise thermal paths through the register and QMI service boundaries."""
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
names = ["qpnp_tm_"+name for name in (
    "set_temp_dac_thresh", "set_temp_lite_thresh", "update_critical_trip_temp",
    "set_temp_dac_trip_temp", "set_temp_lite_trip_temp", "set_trip_temp")]
names += ["bcl_evaluate_soc", "qmi_ts_thresh_notify", "qmi_ts_request", "qmi_ts_send_request"]


class IO(base["Thermal"]):
    def __init__(self, path, i):
        self.i = i
        self.targets = [names[i]]
        if 3 <= i <= 5:
            self.targets.append(names[i-3])
        if i == 8:
            self.targets.append(names[9])
        # Execute both caller and helper without the earlier boundary hooks.
        emu["Module"].__init__(self, path)

    def call(self, u, pc, size, data):
        name = self.stub[pc]
        a, b, c, d, length, _, req = [u.reg_read(UC_ARM64_REG_X0+j) for j in range(7)]
        rc = 0
        if name == "thermal_zone_device_priv":
            require(a == A, name)
            rc = B
        elif name == "mutex_is_locked":
            require(a == B+64 and (self.i < 3 or self.depth == 1), name)
            rc = 1
        elif name in ("regmap_read", "regmap_write"):
            require(a == D and (self.i < 3 or self.depth == 1), name)
            require(not self.trace or self.x == b-0x100, name)
            self.x = b-0x100
            read = name == "regmap_read"
            self.trace = self.trace*10 + (1 if read else 2)
            if read:
                self.put(c, self.original, 4)
            else:
                self.y = c
            rc = -5 if self.error == (1 if read else 2) else 0
        elif name == "thermal_zone_device_update":
            require(a == C and b == 2 and not self.depth, name)
            self.x += 1
        elif name == "power_supply_get_property":
            self.trace += 1
            return super().call(u, pc, size, data)
        elif name == "qmi_txn_init":
            self.trace = 1
            return super().call(u, pc, size, data)
        elif name == "qmi_send_request":
            require(self.depth and a == D+8 and not b and d == 50 and length == 61, name)
            require(self.string(req) == b"modem" and not self.get(req+52, 4), name)
            self.value = sum(self.get(req+offset, 1) << j
                             for j, offset in enumerate((33, 34, 40, 48)))
            self.x, self.y = self.get(req+36, 4), self.get(req+44, 4)
            self.trace = self.trace*10+2
            rc = -5 if self.error == 2 else 0
        elif name in ("qmi_txn_cancel", "qmi_txn_wait"):
            require(self.depth, name)
            self.trace = self.trace*10 + (3 if name == "qmi_txn_cancel" else 4)
            return super().call(u, pc, size, data)
        elif name != "_dev_warn":
            return super().call(u, pc, size, data)
        u.reg_write(UC_ARM64_REG_X0, rc & emu["MASK"])

    def evaluate(self, a, b, c, err):
        i = self.i
        self.u.mem_write(A, bytes(16384))
        self.original, self.error, self.cap = c & 255, err, a
        self.value = self.trace = self.x = self.y = self.calls = 0
        if i < 6:
            self.put(B, D)
            self.put(B+48, 0x100, 4)
            if i in (2, 5):
                self.put(B+24, 8+(a & 1), 4)
                self.put(B+28, c, 4)
                self.put(B+40, 99, 4)
                self.put(B+120, int(bool(a & 2)))
                self.put(B+128, self.sym["temp_map_gen2_v1" if a & 1 else "temp_map_gen1"])
                self.put(C+8, a >> 2, 4)
                args = [B, b] if i == 2 else [A, C, b]
            else:
                if 0 <= a < 3:
                    self.put(B+144+8*a, c >> 8)
                self.put(C+16, a)
                args = [B, a, b] if i < 3 else [A, C, b]
        elif i == 6:
            self.put(self.sym["bcl_perph"], B)
            self.put(B+136, C if c & 1 else 0)
            self.put(B+128, bool(c & 2), 1)
            self.put(B+64, b)
            self.put(B+72, -1, 4)
            args = [B+32]
        elif i == 7:
            self.put(B, C)
            args = [B+40]
        elif i == 8:
            self.put(B+96, D)
            self.u.mem_write(B+8, b"modem")
            self.put(B+84, a, 4)
            self.put(B+88, b, 4)
            args = [B, c]
        else:
            self.u.mem_write(B, b"modem")
            self.put(B+36, a, 4)
            self.put(B+44, b, 4)
            args = [D, 50, 61, 0, 0, B, C, C]
        rc = self.run(names[i], *args) & MASK
        if i in (2, 5):
            self.value = self.get(B+40, 4)
        elif i < 6 and 0 <= a < 3:
            self.value = self.get(B+144+8*a)
        elif i == 6:
            self.value = self.get(B+72, 4)
        return (0 if i in (6, 7) else rc, self.value, self.trace, self.x, self.y)


def cases(i):
    if i in (0, 3):
        temps = [80000+625*k+j for k in range(129) for j in (-1, 0, 1)]
        return product(range(-1, 4), temps if i == 0 else temps[::16], (0,), (0, 2))
    if i in (1, 4):
        temps = [v+j for v in (115000, 125000, 135000, 145000, 160000, 175000)
                 for j in (-1, 0, 1)]
        return product(range(-1, 4), temps, (0, 255, 165, 135000 << 8), range(3))
    if i in (2, 5):
        temps = [-274000]+[v+j for v in range(110000, 140001, 5000) for j in (-1, 0, 1)]
        return product(range(4) if i == 2 else range(16), temps, (0, 1, 2, 256, 257, 258), (0, 2))
    if i == 6:
        return product(range(101), (0, 1, 25, 50, 99, 100), range(4), (0, -5))
    if i == 7:
        return [(0, 0, 0, 0)]
    return product((0, 70000, 2147483647), (-2147483647, -40000, 0), range(2 if i == 8 else 1), range(5))


def main(boot, lib):
    evaluate = ct.CDLL(str(lib.resolve())).evaluate
    evaluate.argtypes = [ct.c_int]*5 + [ct.POINTER(ct.c_uint)]
    evaluate.restype = None
    with (here.parents[1]/"vendor.tsv").open() as f:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
    total = 0
    for i, target in enumerate(names):
        module = "qcom-spmi-temp-alarm" if i < 6 else "bcl_soc" if i == 6 else "qti_qmi_sensor_v2"
        path = boot/(module+".ko")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.name], path)
        stock = IO(path, i)
        count = 0
        for args in cases(i):
            out = (ct.c_uint*5)()
            evaluate(i, *args, out)
            expected = stock.evaluate(*args)
            require(tuple(out) == expected, (target, args, tuple(out), expected))
            a, b, c, err = args
            rc, cached, trace, x, y = expected
            if i in (0, 3) and trace:
                require(x == 0x47+a and y == (b-80000)//625, (target, args))
                require(cached == (0 if rc else 80000+625*y), (target, args))
            if i in (1, 4):
                if a == 1:
                    require(not trace and not rc, (target, args))
                if trace == 12:
                    require(y & 0xf3 == c & 0xf3, (target, args))
                if rc:
                    require(cached == (c >> 8 if 0 <= a < 3 else 0), (target, args))
            if i in (2, 5):
                active = i == 2 or a >> 2 == 3
                require(trace == 2*active and x == 0x40*active, (target, args))
                if a & 1 and c in (1, 2, 256, 257):
                    require(not y & 0x40, (target, args))
            if i == 6:
                notify = c == 3 and not err and 100-a >= b
                require(expected == (0, 100-a if notify else MASK, c & 1, int(notify), 0),
                        (target, args))
            if i == 7:
                require(expected == (0, 0, 0, 1, 0), target)
            if i >= 8:
                flags = 9 if c else 2*(a != 2147483647)+4*(b != -2147483647)
                if i == 9 or err == 1:
                    flags = 0
                require(expected == ((0, -12, -5, -110, 1)[err] & MASK, flags,
                                     (124, 1, 123, 124, 124)[err],
                                     0 if c or err == 1 else a & MASK,
                                     0 if c or err == 1 else b & MASK), (target, args))
            count += 1
        print(module, target, count)
        total += count
    print("Matching stock and extracted-source cases", total)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
