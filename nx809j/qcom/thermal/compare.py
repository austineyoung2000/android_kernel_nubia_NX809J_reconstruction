# SPDX-License-Identifier: GPL-2.0-only
"""Compare host-compiled thermal callbacks with pinned ARM64 stock modules."""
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
    ("bcl_soc", "bcl_set_soc"),
    ("qcom-spmi-temp-alarm", "qpnp_tm_isr"),
    ("qti_qmi_sensor_v2", "qmi_sensor_read"),
    ("qti_qmi_sensor_v2", "qmi_sensor_set_trips"),
]
for index, prefix in enumerate(("cpufreq_cdev", "devfreq_cdev", "ddr",
                                "cpu_hot", "userspace", "qmi")):
    for suffix in ("get_state" if index < 2 else "get_cur_state", "get_max_state"):
        NAMES.append((NAMES[index][0], prefix + "_" + suffix))


class Thermal(emu["Module"]):
    def __init__(self, path, target):
        self.targets = [target]
        if target == "qmi_set_cur_state":
            self.targets.append("qmi_tmd_send_state_request")
        super().__init__(path)
        if target in ("qmi_sensor_read", "qmi_sensor_set_trips"):
            # Observe the internal request boundary without running transport.
            addr = self.sym["qmi_ts_request"]
            self.stub[addr] = "qmi_ts_request"
            self.u.hook_add(UC_HOOK_CODE, self.call, begin=addr, end=addr)


    def call(self, u, pc, size, data):
        name = self.stub[pc]
        a, b, c, d = [u.reg_read(UC_ARM64_REG_X0+i) for i in range(4)]
        result = 0
        if name == "qmi_ts_request":
            require(a == B and b in (0, 1), name)
            self.calls += 1 + b
            result = self.error
            u.reg_write(emu["UC_ARM64_REG_PC"], u.reg_read(emu["UC_ARM64_REG_LR"]))
        elif name == "thermal_zone_device_update":
            require(a == D and b == 0, name)
            self.calls += 1
        elif name in ("freq_qos_update_request", "dev_pm_qos_update_request", "icc_set_bw"):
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
            require(self.depth == int(self.targets[0] == "bcl_set_soc") and a == 32, name)
            if self.depth:
                require(c == B+32, name)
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
        if i >= 17:
            device = (i-17)//2
            self.put(A+0x3b0, 0 if c else B)
            offset, width = [(32, 8), (32, 4), (0, 4), (20, 1), (40, 4), (104, 4)][device]
            self.put(B+offset, a, width)
            self.put(B+offset+width, b, width)
            self.put(C, -1)
            arg = [A, C]
            width = 8
        elif i == 13:
            self.put(self.sym["bcl_perph"], B)
            self.put(B+64, a)
            self.put(B+128, c, 1)
            field, width = B+64, 8
            arg = [A, err, b]
        elif i == 14:
            self.put(B+16, D)
            arg = [a, B]
        elif i in (15, 16):
            self.put(A+0x418, B)
            if i == 15:
                self.put(B+48, b, 1)
                self.put(self.sym["in_suspend"], c, 4)
                self.put(B+80, a, 4)
                self.put(C, ~a, 4)
                arg = [A, C]
            else:
                self.put(B+48, c, 1)
                self.put(B+84, 70000, 4)
                self.put(B+88, 10000, 4)
                field = B+84
                arg = [A, a, b]
        elif i < 6:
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
        if i == 13:
            self.vote = self.get(B+128, 1)
        if i == 16:
            self.vote = self.get(B+88, 4)
        if i == 13 or i >= 17:
            port, value = value >> 32, value & MASK
        if i in (11, 12):
            value, self.vote, port = self.connection
        return (0 if i == 9 else rc, value, self.calls, self.vote, port)


def cases(i):
    if i >= 17:
        device = (i-17)//2
        levels = (0, 1, 3, 7, 255, 65536, 2147483647)
        return ((a, b, c, 0) for a in levels for b in levels if a <= b
                and (device != 3 or (a <= 1 and b == 1))
                for c in range(2 if device >= 4 else 1))
    if i == 13:
        trips = (-1, 0, 1, 25, 99, 100, 2147483647)
        return product(trips, trips, range(2), (-1, 0, 50))
    if i == 14:
        return product((0, 1, 255, 4096), (0,), (0,), (0,))
    if i == 15:
        return product((-40000, -1, 0, 25000, 125000), range(2), range(2), (0, -5, -110))
    if i == 16:
        return product((-2147483647, -40000, 0, 10000, 25000),
                       (50000, 70000, 125000, 2147483647), range(2), (0, -5, -110, 1))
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
            if i == 13:
                old, high, enabled, low = args
                active = enabled if high == old else int(high != 2147483647)
                require(expected == (0, high & MASK, int(high != old and active),
                                     active, MASK if high < 0 else 0), (target, args))
            if i == 14:
                require(expected == (1, 0, 1, 0, 0), (target, args))
            if i == 15:
                reading, online, suspended, error = args
                require(expected == (0, reading & MASK, 2 if online and not suspended else 0,
                                     0, 0), (target, args))
            if i == 16:
                low, high, online, error = args
                sent = online and (low, high) != (10000, 70000)
                require(expected == (error & MASK if sent else 0, high, int(sent),
                                     low & MASK, 0), (target, args))
            if i >= 17:
                current, maximum, missing, _ = args
                state = current if (i-17) % 2 == 0 else maximum
                result = ((-22 & MASK, MASK, 0, 0, MASK) if missing else
                          (0, state, 0, 0, 0))
                require(expected == result, (target, args, expected))
            count += 1
        print(module, target, count)
        total += count
    print("Matching stock and extracted-source cases", total)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
