# SPDX-License-Identifier: GPL-2.0-only
"""Run selected vendor and rebuilt ARM64 callbacks on the same synthetic inputs."""
import csv
import hashlib
from itertools import product
from pathlib import Path
import runpy
import sys

from unicorn.arm64_const import UC_ARM64_REG_X0

base = runpy.run_path(str(Path(__file__).with_name("compare-events.py")))
require = base["require"]
A, B, C, D, E, F = range(0x300000, 0x306000, 4096)
NOW = 100_000_000


class Policy(base["Module"]):
    def __init__(self, path, target, reference):
        self.reference = reference
        self.targets = [target]
        if target == "btl_set_temp_thresholds":
            self.targets.append("btl_reset_temp_counts")
        if target == "sdam_full_irq_handler":
            self.targets.append("amoled_ecm_disable")
        super().__init__(path)
        self.target = target
        self.reset()

    def reset(self):
        self.u.mem_write(A, bytes(6*4096))
        self.unmatched = False
        self.io_count = 0
        self.actions = []
        self.depth = 0

    def invoke(self, *args):
        try:
            return self.run(self.target, *args) & 0xffffffff
        except Exception:
            print(self.target, self.actions[-4:])
            raise

    def call(self, u, pc, size, data):
        name = self.stub[pc]
        a, b, c, d = [u.reg_read(UC_ARM64_REG_X0+i) for i in range(4)]
        result = 0
        if name == "ktime_get":
            result = NOW
        elif name == "cpuidle_governor_latency_req":
            result = self.qos
        elif name == "tick_nohz_get_sleep_length":
            self.put(a, self.duration)
            result = self.duration
        elif name == "sched_lpm_disallowed_time":
            self.put(b, 77000 if self.veto else 0)
            result = int(not self.veto)
        elif name == "hrtimer_start_range_ns":
            self.actions.append((name, b, c, d))
        elif name in ("_raw_spin_lock_irqsave", "_raw_spin_lock"):
            self.depth += 1
        elif name in ("_raw_spin_unlock_irqrestore", "_raw_spin_unlock"):
            self.depth -= 1
            require(self.depth >= 0, name)
        elif name == "queue_work_on":
            self.actions.append((name, a, b, c))
            result = 1
        elif name == "memcpy":
            require(c <= 4096, c)
            u.mem_write(a, bytes(u.mem_read(b, c)))
            result = a
        elif name == "should_boost_bus_dcvs":
            result = self.boost
        elif name == "cpufreq_cpu_get_raw":
            result = D if self.freq else 0
        elif name == "argv_split":
            if self.values is not None:
                result = D
                self.put(c, len(self.values), 4)
                for i in range(len(self.values)):
                    self.put(D+i*8, E+i)
        elif name == "argv_free":
            self.actions.append(name)
        elif name == "__sw_hweight64":
            result = a.bit_count()
        elif name == "kstrtouint":
            value = self.values[a-E]
            if value < 0:
                result = -22
            else:
                self.put(c, value, 4)
        elif name == "_dev_err":
            self.actions.append(self.string(b))
        elif name == "_printk":
            pass
        elif name == "monitor":
            self.actions.append((name, a, b, c))
            result = self.result
        elif name == "thermal_zone_device_priv":
            result = A
        elif name == "temp_write":
            self.actions.append((name, b, c, d, u.reg_read(UC_ARM64_REG_X0+4)))
            result = self.result
        elif name == "qptm_get_node_id":
            result = self.ident
        elif name == "qptm_get_node_name":
            result = self.node
        elif name == "strlen":
            result = len(self.string(a))
        elif name == "ipc_log_string":
            self.actions.append(self.string(b))
        elif name in ("nvmem_device_read", "nvmem_device_write"):
            require(c <= 32, c)
            reading = name.endswith("read")
            self.actions.append((name, b, c, None if reading else bytes(u.mem_read(d, c))))
            self.io_count += 1
            if self.io_count == self.fail:
                result = -5
            else:
                if reading:
                    val = {0x50: self.status, 0x52: self.index}.get(b, 1)
                    self.put(d, val, c)
                result = c
        elif name == "mutex_lock":
            self.depth += 1
        elif name == "mutex_unlock":
            if self.depth:
                self.depth -= 1
            else:
                require(self.reference and not self.unmatched and
                        self.actions[-1] == b"Failed to read SDAM index, rc=%d\n", "unowned unlock")
                self.unmatched = True
        elif name in ("___ratelimit", "cancel_delayed_work", "queue_delayed_work_on", "regmap_write", "_dev_warn"):
            self.actions.append((name, b, c) if name == "regmap_write" else name)
        else:
            raise ValueError((name, a, b, c))
        u.reg_write(UC_ARM64_REG_X0, result & ((1 << 64)-1))


def select(m):
    cpu = m.sym["lpm_cpu_data"]
    m.put(m.sym["cpu_bit_bitmap"]+8, 1)
    rows = []
    for flags, qos, duration, disabled in product(
            range(32), (9999, 10000, 49999, 50000), (-1, 0, 99999, 100000, 499999, 500000), range(4)):
        m.reset()
        m.u.mem_write(cpu, bytes(0x148))
        m.put(cpu+0x28, A)
        m.put(cpu+0x30, B)
        m.put(cpu+8, -1, 4)
        m.put(m.sym["prediction_disabled"], flags & 1, 1)
        m.put(m.sym["sleep_disabled"], (flags >> 1) & 1, 1)
        m.put(m.sym["suspend_in_progress"], (flags >> 2) & 1, 1)
        m.put(m.sym["__cpu_active_mask"], 1)
        m.put(cpu+0x144, (flags >> 3) & 1, 1)
        m.qos, m.duration, m.veto = qos, duration, bool(flags & 16)
        m.put(A+0x428, 3, 4)
        expected = 0
        for i, latency in enumerate((0, 10, 50)):
            m.put(A+104*i+0x5c, latency, 4)
            m.put(A+104*i+0x50, latency*10000)
            m.put(A+104*i+0x64, latency*10, 4)
            off = (disabled >> (i-1)) & 1 if i else 0
            m.put(B+64*i+0x30, off)
            if not off and qos >= latency*1000 and duration >= latency*10000 and not flags & 30:
                expected = i
        idx = m.invoke(A, B, C)
        require(idx == expected, (idx, expected, flags, qos, duration, disabled))
        rows.append((idx, m.get(cpu+8, 4), m.get(cpu+0x38), m.get(cpu+0x128), m.actions))
    return rows


def memory(m):
    rows = []
    per = m.bases[".data..percpu"]
    m.put(m.sym["memlat_data"], A)
    for enabled, mask, counters, delta in product((0, 1), (1, 2, 3, 0x81), range(16), (0, 1000, 1000000)):
        m.reset()
        m.put(A+0x132, enabled, 1)
        m.put(A+0xe8, NOW-delta)
        m.put(A+0x98, F)
        m.put(m.sym["__cpu_possible_mask"], mask)
        for i in range(4):
            m.put(A+0x68+4*i, (counters >> i) & 1, 4)
        for cpu in range(8):
            m.put(m.sym["__per_cpu_offset"]+cpu*8, cpu*8)
            data = B + cpu*0x300
            m.put(per+cpu*8, data)
            m.put(data+0x230, cpu & 1, 1)
            m.put(data+0x238, delta)
            for i in range(4):
                m.put(data+0x98+8*i, 10000*(i+1)+cpu)
        require(m.invoke(0) == 0 and m.actions == [("queue_work_on", 32, F, A+0x78)], "work")
        require(m.get(A+0xe8) == (NOW if enabled else NOW-delta), "sample clock")
        rows.append(bytes(m.u.mem_read(B, 0x1800)))
    return rows


def bandwidth(m):
    head = m.sym["hwmon_list"]
    m.put(m.sym["bwmon_wq"], F)
    node = A+0x200
    rows = []
    for flags, freq, delta in product(range(64), (0, 999, 1000, 1001), (1999999, 2000000, 2000001)):
        m.reset()
        m.put(head, node)
        m.put(node, head)
        m.put(node+16, B)
        m.put(B+0xe0, flags & 1, 1)
        m.put(B+0xb0, C)
        m.put(C+0x28, 4, 4)
        m.put(B+0xb8, NOW-delta)
        m.put(node-0x110, (flags >> 1) & 1, 4)
        m.put(node-0x10c, (flags >> 2) & 1, 1)
        m.put(node-0x104, (flags >> 3) & 1, 1)
        m.put(node-0x103, (flags >> 4) & 1, 1)
        m.put(node-0xfc, 1000, 4)
        m.put(B+0xa8, 1, 4)
        m.put(D+0x3c, freq, 4)
        m.freq, m.boost = freq, flags >> 5
        m.invoke(0, 0)
        require(not m.actions or m.actions == [("queue_work_on", 32, F, B+0xc0)], m.actions)
        rows.append((m.actions, m.get(B+0xb8), bytes(m.u.mem_read(node-0x110, 16))))
    require(any(row[0] for row in rows), "no bandwidth work")
    return rows


def limits(m):
    rows = []
    obj = A+0x200
    for count, values in product((1, 2, 4, 8), (None, [], [0], [1000], [1, 2], [1, 0],
                                              [1, -1], [1]*4, [1]*8, [1]*7+[-1])):
        m.reset()
        m.values = values
        m.put(obj-8, B)
        m.put(B+0xa8, (1 << count)-1, 4)
        ret = m.invoke(obj, 0, C, 16)
        rows.append((ret, bytes(m.u.mem_read(obj-0x11c, 40)), m.actions))
    return rows


def callback(m, kind, tag):
    # Synthetic provider with the expected type. The module checks its own KCFI.
    addr = base["STUB"]+0xe000
    m.put(addr-4, tag, 4)
    m.put(addr, 0xd65f03c0, 4)
    m.stub[addr] = kind
    return addr


def partitions(m):
    head = m.bases[".data"]
    write = callback(m, "monitor", 0xc1767825)
    rows = []
    for flags, kind, rc in product(range(32), (1, 2, 3), (0, -5)):
        m.reset()
        m.result = rc
        m.put(head, A+0x48 if flags & 1 else head)
        m.put(A+0x48, head)
        m.put(A, 1, 4)
        m.put(A+14, kind, 2)
        m.put(A+0x58, flags & 2, 1)
        m.put(A+0x18, D)
        m.put(D+0x28, write if flags & 4 else 0)
        m.put(A+0x38, F)
        m.put(B+2, 2, 2)
        m.put(C, 0xffffffff, 4)
        ret = m.invoke(1, B if flags & 8 else 0, C if flags & 16 else 0)
        require(bool(m.actions) == (flags == 31 and kind == 2), "MPAM dispatch")
        rows.append((ret, m.get(C, 4), m.actions))
    return rows


def trips(m):
    write = callback(m, "temp_write", 0xc2c51cef)
    rows = []
    for flags, low, high, rc in product(range(16), (-40000, 0), (80000, 125000), (0, -95, -5)):
        m.reset()
        m.result = rc
        m.put(A+16, B)
        m.put(B+0x390, C)
        m.put(C, D)
        m.put(C+8, E)
        m.put(D+24, write if flags & 1 else 0)
        m.put(E, F)
        m.put(F, (flags >> 1) & 1, 4)
        m.put(F+8, F+32)
        m.put(F+32, (32 if flags & 4 else 0) | (128 if flags & 8 else 0), 4)
        ret = m.invoke(A, low, high)
        require(ret == (0xfffffffb if flags & 3 == 3 and flags & 12 and rc == -5 else 0), ret)
        rows.append((ret, m.actions))
    return rows


def thresholds(m):
    rows = []
    for table, mode, fail, bad in product(("10k", "100k"), (0, 1), range(24), (0, 1, 2, 3)):
        m.reset()
        m.fail = fail
        m.put(A+8, C)
        m.put(A+0x50, mode, 1)
        m.put(A+0x58, m.sym["adc_gen4_batt_therm_"+table+"_map"])
        m.put(A+0x60, 70, 4)
        points = [-40000, -21123, 0, 20120, 40100, 60100, 80100, 95000]
        if bad:
            points[bad-1] = (0, -40000, 1000000)[bad-1]
        for i, value in enumerate(points):
            m.put(B+4*i, value, 4)
        ret = m.invoke(A, B)
        writes = [v for v in m.actions if isinstance(v, tuple)]
        require(not writes if bad else bool(writes), "threshold validation")
        rows.append((ret, bytes(m.u.mem_read(A+0x14, 32)), m.get(A+0x64, 1), writes))
    return rows


def nodes(m):
    rows = []
    for ident, text, log, valid in product((-22, 0, 1, 65535), (None, b"", b"cpu", b"panel-rail"), (0, 1), range(4)):
        m.reset()
        m.ident = ident
        m.node = C if text is not None else 0
        if text:
            m.u.mem_write(C, text)
        m.put(B+16, log)
        cursor = m.bases[".bss"]
        m.put(cursor, D)
        m.u.mem_write(D, bytes([255])*32)
        ret = m.invoke(A if valid & 1 else 0, B if valid & 2 else 0)
        rows.append((ret, m.get(cursor)-D, bytes(m.u.mem_read(D, 32)), m.actions))
    return rows


def amoled(m):
    rows = []
    unmatched = 0
    for irq, mode, status, subtype, index, fail in product(
            (9, 10), (0, 1, 2), (0, 4), (6, 7), (107, 111, 192), (0, 1, 2, 3, 4)):
        m.reset()
        m.fail = fail
        m.status, m.index = status, index
        m.put(A+0xd8, 1, 4)
        m.put(A+0x28, B)
        m.put(A+0x24, mode, 4)
        m.put(A+0xe1, subtype, 1)
        m.put(B, C)
        m.put(B+8, 108, 4)
        m.put(B+24, 10, 4)
        ret = m.invoke(irq, A)
        require(ret == 1, "IRQ_HANDLED")
        unmatched += m.unmatched
        rows.append((ret, bytes(m.u.mem_read(A+16, 24)), m.actions))
    require(unmatched == (24 if m.reference else 0), "unexpected SDAM lock balance")
    print("Stock" if m.reference else "Trial", "unowned unlocks", unmatched)
    return rows


def main():
    stock, idle, mpam, telemetry = map(Path, sys.argv[1:])
    with (Path(__file__).resolve().parents[2]/"vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    for stage, module, target, test in [
        (idle, "qcom_lpm", "lpm_select", select),
        (idle, "memlat", "memlat_hrtimer_handler", memory),
        (idle, "bwmon", "bwmon_jiffies_update_cb", bandwidth),
        (idle, "bwmon", "store_max_low_power_cluster_freqs", limits),
        (mpam, "mpam_msc", "msc_system_mon_alloc_info", partitions),
        (telemetry, "hwmon", "hwmon_thermal_set_trips", trips),
        (telemetry, "qti_btl", "btl_set_temp_thresholds", thresholds),
        (telemetry, "qti_ptd_share", "qptm_share_node_info_cb", nodes),
        (telemetry, "qti_amoled_ecm", "sdam_full_irq_handler", amoled),
    ]:
        name = module + ".ko"
        require(hashlib.sha256((stock/name).read_bytes()).hexdigest() == hashes[name], name)
        x = test(Policy(stock/name, target, True))
        y = test(Policy(stage/name, target, False))
        require(x and x == y, (target, [(i, a, b) for i, (a, b) in enumerate(zip(x, y)) if a != b][:1]))
        print(name, target, "matched", len(x), "cases")


if __name__ == "__main__":
    main()
