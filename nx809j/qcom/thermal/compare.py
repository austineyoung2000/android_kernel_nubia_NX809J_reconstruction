# SPDX-License-Identifier: GPL-2.0-only
"""Compare host-compiled thermal callbacks with pinned ARM64 stock modules."""
import csv
import ctypes as ct
import hashlib
from itertools import product
from pathlib import Path
import runpy
import sys

from unicorn.arm64_const import UC_ARM64_REG_X0

here = Path(__file__).resolve().parent
emu = runpy.run_path(str(here.parent / "idle/compare-events.py"))
require = emu["require"]
A, B, C, D = range(0x300000, 0x304000, 4096)
MASK = 0xffffffff
NAMES = [
    ("qti_cpufreq_cdev", "cpufreq_cdev_set_state"),
    ("qti_devfreq_cdev", "devfreq_cdev_set_state"),
    ("ddr_cdev", "ddr_set_cur_state"),
    ("cpu_hotplug", "cpu_hot_set_cur_state"),
    ("qti_userspace_cdev", "userspace_set_cur_state"),
    ("qti_qmi_cdev", "qmi_set_cur_state"),
    ("bcl_soc", "bcl_soc_get_trend"),
    ("bcl_pmic5", "bcl_get_trend"),
    ("bcl_soc", "bcl_read_soc"),
    ("qti_thermal_vendor_hooks", "qti_thermal_pm_notify"),
    ("thermal_config", "buffer_overflow_check"),
    ("qti_qmi_cdev", "thermal_qmi_new_server"),
    ("qti_qmi_sensor_v2", "thermal_qmi_new_server"),
]


class Thermal(emu["Module"]):
    def __init__(self, path, target):
        self.targets = [target]
        if target == "qmi_set_cur_state":
            self.targets.append("qmi_tmd_send_state_request")
        super().__init__(path)

    def call(self, u, pc, size, data):
        name = self.stub[pc]
        a, b, c, d = [u.reg_read(UC_ARM64_REG_X0+i) for i in range(4)]
        result = 0
        if name in ("freq_qos_update_request", "dev_pm_qos_update_request", "icc_set_bw"):
            self.calls += 1
            self.vote = (c if name == "icc_set_bw" else b) & MASK
            result = self.error
        elif name == "mutex_lock":
            require(self.depth == 0, name)
            self.depth = 1
        elif name == "mutex_unlock":
            require(self.depth == 1, name)
            self.depth = 0
        elif name == "queue_work_on":
            require(not self.depth and a == 32, name)
            self.calls += 1
            result = 1
        elif name == "power_supply_get_by_name":
            require(self.string(a) == b"battery", name)
            result = D
        elif name == "power_supply_get_property":
            require(a == D and b == 47, name)
            self.put(c, self.cap, 4)
            result = self.error
        elif name == "strnlen":
            result = min(len(self.string(a)), b)
        elif name == "sized_strscpy":
            content = self.string(b)[:c-1]
            u.mem_write(a, content+b"\0")
            result = len(content)
        elif name == "qmi_txn_init":
            require(self.depth == 1 and a == D+8, name)
            self.reply = d
            self.calls |= 1
            result = -12 if self.error == 1 else 0
        elif name == "qmi_send_request":
            req = u.reg_read(UC_ARM64_REG_X0+6)
            require(self.depth == 1 and self.string(req) == b"modem" and d == 33, name)
            self.calls |= 2
            self.vote = self.get(req+33, 1)
            result = -5 if self.error == 2 else 0
        elif name == "qmi_txn_cancel":
            self.calls |= 4
        elif name == "qmi_txn_wait":
            self.calls |= 8
            self.put(self.reply, int(self.error == 4), 2)
            result = -110 if self.error == 3 else 0
        elif name == "strlen":
            result = len(self.string(a))
        elif name == "kernel_connect":
            require(self.depth and c == 12 and d == 0, name)
            self.connection = self.get(b, 4), self.get(b+4, 4), self.get(b+8, 4)
            result = self.error
        elif name not in ("_printk", "_dev_err"):
            raise ValueError(name)
        u.reg_write(UC_ARM64_REG_X0, result & emu["MASK"])

    def evaluate(self, i, a, b, c, err):
        self.u.mem_write(A, bytes(4*4096))
        self.cap, self.error = a, err
        self.calls = self.vote = 0
        self.connection = None
        arg = [A, b, C]
        field, width = C, 4
        if i < 6:
            self.put(A+0x3b0, B)
            offset, width = [(32, 8), (32, 4), (0, 4), (20, 1), (40, 4), (104, 4)][i]
            field = B+offset
            self.put(field, a, width)
            if i == 3:
                self.put(B+16, c, 4)
            else:
                self.put(field+width, 7 if i == 5 else 3, width)
            if i == 5:
                self.put(B+0x70, D)
                self.put(B+0x48, c, 1)
                self.u.mem_write(B+0x28, b"modem\0")
            if i < 3:
                self.put(B+[48, 24, 32][i], C)
                stride = 8 if i == 1 else 4
                for j, freq in enumerate((2400000, 1800000, 1100000, 500000)):
                    self.put(C+stride*j, freq, stride)
                if i == 0:
                    self.put(B+104, D if c else 0)
        elif i in (6, 7):
            self.put(A+0x440, a, 4)
            self.put(A+0x418, B)
            self.put(B+16, a, 4)
            self.put(B, b, 4)
            self.put(B+4, c, 4)
            arg = [A, B, C]
        elif i == 8:
            arg = [A, C]
        elif i == 9:
            self.put(C, a, 4)
        elif i == 10:
            self.u.mem_write(A, b"x"*a+b"\0")
            arg = [A, b, c]
        else:
            self.put(B+12, a, 4)
            self.put(B+16, b, 4)
            arg = [A, B]
        rc = self.run(self.targets[0], *arg) & MASK
        value, port = self.get(field, width), 0
        if i >= 11:
            value, self.vote, port = self.connection
        return (0 if i == 9 else rc, value, self.calls, self.vote, port)


def cases(i):
    if i <= 2:
        return product(range(4), range(6), range(2 if i == 0 else 1), (-5, 0, 1))
    if i == 3:
        return product(range(2), range(4), (-1, 0, 7), (0,))
    if i == 4:
        return product(range(4), range(10), (0,), (0,))
    if i == 5:
        return product(range(8), range(10), (0, 1), range(5))
    if i == 6:
        return product(range(101), (0, 1, 10, 25, 50, 99, 100), (0, 1, 5, 10, 100), (0,))
    if i in (7, 8, 9):
        return product(range(101) if i == 8 else (-1, 0, 1, 2, 100), (0,), (0,), (-5, 0) if i == 8 else (0,))
    if i == 10:
        return product((0, 1, 15, 16, 63, 64, 127), (0, 1, 16, 63, 64), (0, 1, 16, 64, 128), (0,))
    return product((0, 1, 255, 65536, -1), (0, 1, 65535, 65536, -1), (0,), (0, -5, -110))


def main(boot, lib):
    evaluate = ct.CDLL(str(lib.resolve())).evaluate
    evaluate.argtypes = [ct.c_int]*5 + [ct.POINTER(ct.c_uint)]
    evaluate.restype = None
    with (here.parents[1]/"vendor.tsv").open() as f:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
    total = 0
    for i, (module, target) in enumerate(NAMES):
        path = boot / (module + ".ko")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.name], path)
        stock = Thermal(path, target)
        count = 0
        for args in cases(i):
            out = (ct.c_uint * 5)()
            evaluate(i, *args, out)
            expected = stock.evaluate(i, *args)
            require(tuple(out) == expected, (target, args, tuple(out), expected))
            if i == 5:
                old, level, online, failure = args
                sent = online and level <= 7 and level != old
                # Stock caches every valid requested level, even on failure.
                rc = (-22 if level > 7 else
                      (0, -12, -5, -110, 1)[failure] if sent else 0)
                trace = (11, 1, 7, 11, 11)[failure] if sent else 0
                require(expected[:3] == (rc & MASK, old if level > 7 else level, trace),
                        ("QMI cache or transaction path", args, expected))
            count += 1
        print(module, target, count)
        total += count
    print("Matching stock and extracted-source cases", total)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
