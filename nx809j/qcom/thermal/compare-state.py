# SPDX-License-Identifier: GPL-2.0-only
"""Compare stock ARM64 thermal state transitions with extracted C."""
import csv
import ctypes as ct
import hashlib
from itertools import product
from pathlib import Path
import runpy
import sys

from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0

here = Path(__file__).resolve().parent
base = runpy.run_path(str(here/"compare.py"))
emu, require = base["emu"], base["require"]
A, B, C, D = range(0x300000, 0x304000, 4096)
MASK = 0xffffffff
targets = [
    ("bcl_pmic5", "bcl_read_ibat"), ("bcl_pmic5", "bcl_set_ibat"),
    ("bcl_soc", "qti_tz_change_mode"), ("bcl_pmic5", "qti_tz_change_mode"),
    ("qti_qmi_sensor_v2", "qti_tz_change_mode"), ("qti_qmi_sensor_v2", "qti_tz_get_trend"),
    ("qti_qmi_cdev", "thermal_qmi_net_reset"), ("qti_qmi_sensor_v2", "thermal_qmi_net_reset"),
    ("lmh_stats", "dcvsh_freq_limit_show"), ("lmh_stats", "dcvsh_freq_limit_residency_show"),
]


class State(base["Thermal"]):
    def __init__(self, path, i):
        self.i = i
        self.targets = [targets[i][1]]
        emu["Module"].__init__(self, path)
        if i in (6, 7):
            addr = self.sym["qmi_tmd_send_state_request" if i == 6 else "qmi_ts_request"]
            self.stub[addr] = "request"
            self.u.hook_add(UC_HOOK_CODE, self.call, begin=addr, end=addr)

    def call(self, u, pc, size, data):
        name = self.stub[pc]
        a, b, c, d, e, f = [u.reg_read(UC_ARM64_REG_X0+j) for j in range(6)]
        rc = 0
        out = self.out
        if name in ("regmap_read", "regmap_bulk_read"):
            require(a == D and not self.depth, name)
            out[3:5] = [b, d if name == "regmap_bulk_read" else 1]
            if not self.error:
                self.put(c, self.sample, 2 if out[4] == 2 else 4)
            rc = self.error
        elif name == "regmap_write":
            require(a == D and self.depth, name)
            out[3:5] = [b, c]
            rc = self.error
        elif name in ("enable_irq", "disable_irq_nosync"):
            require(self.depth and a == 7, name)
            out[5] = 10*out[5]+(1 if name == "enable_irq" else 2)
        elif name == "thermal_cdev_update":
            require(not self.get(a+0x3c8, 1), name)
            out[5] = 10*out[5]+self.devices.index(a)+1
        elif name == "request":
            out[0] += 1
            out[out[0]] = self.sensors.index(a)*16+b
            rc = self.error
            u.reg_write(emu["UC_ARM64_REG_PC"], u.reg_read(emu["UC_ARM64_REG_LR"]))
        elif name == "sched_clock":
            rc = 100000000+self.sample
        elif name == "nsec_to_clock_t":
            rc = a//10000000
        elif name == "scnprintf":
            fmt = self.string(c)
            require(b == 4096 and a == D+len(self.output), name)
            args = (d,) if self.i == 8 else (d, e, f)
            if b"%s" in fmt or b"8s" in fmt:
                args = tuple(self.string(x) for x in args)
            line = fmt.replace(b"llu", b"u") % args
            self.output += line
            rc = len(line)
        else:
            return super().call(u, pc, size, data)
        u.reg_write(UC_ARM64_REG_X0, rc & emu["MASK"])

    def evaluate(self, a, b, c, err):
        self.u.mem_write(A, bytes(16384))
        self.sample, self.error = b, err
        self.output = b""
        out = self.out = [0]*16
        i = self.i
        if i < 2:
            self.put(A+0x418, B)
            self.put(B+0xb0, C)
            self.put(B, 7, 4)
            self.put(B+8, 2000)
            self.put(B+16, -123, 4)
            self.put(B+72, bool(c & 32), 1)
            self.put(B+76, c >> 6, 4)
            self.put(C+8, D)
            self.put(C+16, 256, 2)
            self.put(C+18, a, 1)
            self.put(C+20, 4 if c & 16 else 0, 1)
            for j in range(4):
                self.put(C+36+j, (c >> j) & 1, 1)
            self.put(C+40, 10, 4)
            args = [A, 0, b] if i else [A, D]
        elif i <= 5:
            self.put(A+0x420, 1, 4)
            self.put(A+0x440, a, 4)
            self.put(A+0x44c, 1, 4)
            trip = A+0x5a0
            self.put(trip, 70000, 4)
            self.put(trip+4, b, 4)
            head = trip+208
            self.put(head, head)
            self.devices = [C+1024*j for j in range(3)]
            for j in reversed(range(3)):
                if not (c >> j) & 1:
                    continue
                node = B+256*j+160
                self.put(node, self.get(head))
                self.put(head, node)
                self.put(node-160, self.devices[j])
                self.put(self.devices[j]+0x3c8, 1, 1)
                self.put(node-152, trip+232*((c >> (6+j)) & 1))
                self.put(node-144, 1, 1)
                self.put(node-136, (c >> (3+j)) & 1)
                self.put(node-120, 7)
            self.put(D, 2, 4)
            args = [A, trip, D] if i == 5 else [A, b]
        elif i <= 7:
            head = A+0x168
            self.put(head, head)
            self.sensors = [B+j*256 for j in range(a)]
            for j in reversed(range(a)):
                node = self.sensors[j]+(80 if i == 6 else 56)
                self.put(node, self.get(head))
                self.put(head, node)
                self.put(node-8, (b >> j) & 1, 1)
                self.put(node+16, C)
                self.put(node+24, (j+c) % 8, 4)
            args = [A]
        else:
            for j in range(3):
                self.put(A+128+j*8, B+256*j)
            self.put(A+152, c, 4)
            self.put(A+156, a, 4)
            self.put(A+168, 100000000)
            for j in range(4):
                self.put(B+8*j, 30000000*j)
                self.put(B+256+4*j, 500000+700000*j, 4)
                self.put(B+512+4*j, 100+j, 4)
            args = [A, 0, D]
        rc = self.run(self.targets[0], *args) & MASK
        if i not in (6, 7):
            out[0] = rc
        if i < 2:
            out[1] = self.get(B+8 if i else D, 4)
            out[2] = self.get(B+72, 1) if i else self.get(B+16, 4)
        elif i < 5:
            out[1:5] = [self.get(A+x, 4) for x in (0x440, 0x44c, 0x450, 0x454)]
            for j in range(3):
                out[6+j] = self.get(B+256*j+16, 1)
                out[9+j] = self.get(self.devices[j]+0x3c8, 1)
                out[12+j] = self.get(B+256*j+40, 4)
        elif i == 5:
            out[1] = self.get(D, 4)
        return out, self.output


def cases(i):
    if i == 0:
        return ((rev, raw, mode, err) for rev in (3, 4, 5)
                for raw in (range(256) if rev < 5 else range(65536))
                for mode in ((0, 1, 2, 4, 5, 6) if rev < 5 else (0,)) for err in (0, -5))
    if i == 1:
        return ((rev, high, (kind << 6)+mode, err) for rev in (3, 4, 5)
                for kind in (0, 1, 8, 9) for mode in range(64) if mode & 3 != 3
                for high in (0, 800, 900, 1999, 2000, 2001, 3300, 5000, 2147483647)
                for err in (0, -5))
    if i < 5:
        return product((-1, 0, 70000), range(2), range(8), (0,))
    if i == 5:
        return product((64999, 65000, 65001, 69999, 70000, 70001), (0, 1, 5000), range(512), (0,))
    if i <= 7:
        return ((n, mask, seed, err) for n in range(6) for mask in range(1 << n)
                for seed in (range(8) if i == 6 else (0,)) for err in (0, -5, 1))
    return ((j, elapsed, n, 0) for n in range(1, 5) for j in range(n)
            for elapsed in ((0,) if i == 8 else (0, 9999999, 10000000, 123456789)))


def main(boot, lib):
    evaluate = ct.CDLL(str(lib.resolve())).evaluate
    evaluate.argtypes = [ct.c_int]*5 + [ct.POINTER(ct.c_uint), ct.c_char_p]
    evaluate.restype = None
    with (here.parents[1]/"vendor.tsv").open() as f:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
    total = 0
    for i, (module, target) in enumerate(targets):
        path = boot/(module+".ko")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.name], path)
        stock = State(path, i)
        count = 0
        for args in cases(i):
            out = (ct.c_uint*16)()
            buf = ct.create_string_buffer(4096)
            evaluate(i, *args, out, buf)
            expected = stock.evaluate(*args)
            require((list(out), buf.value) == expected, (target, args, list(out), buf.value, expected))
            a, b, c, err = args
            if i == 0 and a == 5:
                # Stock passes the sign-extended sample into an unsigned helper.
                signed = b if b < 32768 else b-65536
                value = ((signed*61037) & MASK)//1000000
                cached = (-123 & MASK) if err or not b else value
                require(list(out[:5]) == [err & MASK, 0 if err else cached, cached, 390, 2],
                        (target, args))
            elif i == 1:
                enabled = bool(c & 32)
                write = b not in (2000, 2147483647)
                failed = write and err
                irq = enabled if b == 2000 else write and not failed
                events = 2 if b != 2000 and enabled else 0
                if write and not failed:
                    events = 10*events+1
                require(out[0] == (failed & MASK) and out[1] == (2000 if failed else b)
                        and out[2] == irq and out[5] == events, (target, args))
            elif 2 <= i <= 4:
                require(list(out[1:5]) == [-274000 & MASK, 0, 2147483649, 2147483647],
                        (target, args))
                for j in range(3):
                    if c & (1 << j):
                        require((out[6+j], out[9+j], out[12+j]) == (0, b, 7 if b else MASK),
                                (target, args))
            elif i == 5:
                matching = c & 7 & ~(c >> 6)
                stable = matching and not (matching & (c >> 3)) and 70000-b < a < 70000
                require((out[0], out[1]) == ((0, 0) if stable else (-22 & MASK, 2)),
                        (target, args))
            elif i in (6, 7):
                trace = [16*j+arg for j in range(a) if b & (1 << j)
                         for arg in (((j+c) % 8,) if i == 6 else (1, 0))]
                require(out[0] == len(trace) and list(out[1:1+len(trace)]) == trace,
                        (target, args))
            elif i >= 8:
                require(out[0] == len(buf.value) and buf.value.endswith(bytes([10])),
                        (target, args))
            count += 1
        print(module, target, count)
        total += count
    print("Matching stock and extracted-source cases", total)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
