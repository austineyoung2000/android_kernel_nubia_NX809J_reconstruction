#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline differential tests for AArch64 freezer events, SLC counters and cluster idle."""
import csv
import hashlib
from itertools import product
import re
import sys
from pathlib import Path
from struct import pack

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_PROT_READ, UC_PROT_WRITE
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_LR, UC_ARM64_REG_SP, UC_ARM64_REG_SP_EL0, UC_ARM64_REG_PC

TEXT, STUB, STOP = 0x100000, 0x200000, 0x210000
TASK, CSS, LEGACY, CG, CRED, PROC, TR = range(0x300000, 0x307000, 4096)
ITEM, BUF, DEV, QUEUE, THREAD, STACK = range(0x310000, 0x316000, 4096)
MASK = (1 << 64) - 1


def require(test, detail):
    if not test:
        raise ValueError(detail)


class Module:
    def __init__(self, path):
        u = self.u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        u.mem_map(TEXT, 0x120000)
        u.mem_map(TASK, 0x16000, UC_PROT_READ | UC_PROT_WRITE)
        self.stub = {}
        with path.open("rb") as stream:
            self.load(ELFFile(stream))
        u.hook_add(UC_HOOK_CODE, self.call, begin=STUB, end=STOP-1)
        u.reg_write(UC_ARM64_REG_SP_EL0, THREAD)
        self.depth = 0
        if "dev" not in self.sym or "unfreeze_eventqueue" not in self.sym:
            return
        self.put(self.sym["dev"], DEV)
        self.put(self.sym["unfreeze_eventqueue"], QUEUE)
        for addr, value in [(TASK+0xb38, CSS), (CSS+0x28, LEGACY),
                            (TASK+0x8f8, CRED), (PROC+0x48, TASK)]:
            self.put(addr, value)
        self.logs = []
        self.events = []
        self.oom = False
        self.queued = False

    def load(self, elf):
        require(elf["e_machine"] == "EM_AARCH64", "expected ARM64")
        bases = {}
        table = elf.get_section_by_name(".symtab")
        for i, section in enumerate(elf.iter_sections()):
            if section.name in (".text", ".data", ".bss", ".rodata", ".rodata.str1.1", ".rodata.cst32",
                                ".codetag.alloc_tags", "__tracepoints", ".data..percpu"):
                addr = TEXT + len(bases)*0x10000
                require(section.data_size < 0x10000, section.name)
                bases[i] = addr
                self.u.mem_write(addr, section.data())
        self.bases = {elf.get_section(i).name: addr for i, addr in bases.items()}
        self.sym = {s.name: bases[s["st_shndx"]] + s["st_value"] for s in table.iter_symbols()
                    if s["st_shndx"] in bases and s.name}
        code = self.sym
        code.pop("get_cpus_qos", None)  # inject synthetic QoS at the call boundary
        ranges = []
        for label in getattr(self, "targets", ("perfmon_counter_dump_show", "cluster_power_down", "clusttimer_cancel")):
            for target in table.get_symbol_by_name(label) or []:
                lo = target["st_value"]
                ranges.append((lo, lo + target["st_size"]))
        relocations = elf.get_section_by_name(".rela.text")
        if relocations is None:
            return
        for rel in relocations.iter_relocations():
            s = table.get_symbol(rel["r_info_sym"])
            off, kind = rel["r_offset"], rel["r_info_type"]
            if ranges and not any(lo <= off < hi for lo, hi in ranges):
                continue
            if s["st_shndx"] == "SHN_UNDEF" or s.name == "get_cpus_qos":
                if s.name not in code:
                    slot = STUB + 256*len(self.stub)
                    self.stub[slot] = s.name
                    code[s.name] = slot
                    if kind == 283:
                        self.u.mem_write(slot, pack("<I", 0xd65f03c0))  # RET
                addr = code[s.name]
            else:
                require(s["st_shndx"] in bases, (s.name, off, s["st_shndx"]))
                addr = bases[s["st_shndx"]] + s["st_value"]
            addr += rel["r_addend"]
            pc = bases[elf.get_section_index(".text")] + off
            insn = self.get(pc, 4)
            if kind == 283:  # CALL26
                insn |= ((addr-pc) >> 2) & 0x3ffffff
            elif kind == 275:  # ADR_PREL_PG_HI21
                pages = ((addr >> 12) - (pc >> 12)) & 0x1fffff
                insn |= ((pages & 3) << 29) | ((pages >> 2) << 5)
            elif kind in (277, 278, 284, 285, 286):  # ADD or scaled 32/64-bit access
                scale = {277: 0, 278: 0, 284: 1, 285: 2, 286: 3}[kind]
                insn |= ((addr & 4095) >> scale) << 10
            else:
                raise ValueError(("unknown relocation", kind))
            self.put(pc, insn, 4)

    def get(self, addr, n=8):
        return int.from_bytes(self.u.mem_read(addr, n), "little")

    def put(self, addr, value, n=8):
        self.u.mem_write(addr, (value % (1 << (8*n))).to_bytes(n, "little"))

    def string(self, addr):
        return bytes(self.u.mem_read(addr, 128)).split(b"\0", 1)[0]

    def call(self, u, pc, size, data):
        name = self.stub[pc]
        result = 0
        if name == "__rcu_read_lock":
            self.depth += 1
        elif name == "__rcu_read_unlock":
            self.depth -= 1
            require(self.depth >= 0, name)
        elif name == "_printk":
            fmt = self.string(u.reg_read(UC_ARM64_REG_X0))
            args = []
            for i, spec in enumerate(re.findall(rb"%([dus])", fmt), 1):
                arg = u.reg_read(UC_ARM64_REG_X0+i)
                args.append(self.string(arg) if spec == b"s" else arg & 0xffffffff)
            self.logs.append((fmt, tuple(args)))
        else:
            a, b, c, d, e, f = [u.reg_read(UC_ARM64_REG_X0+i) for i in range(6)]
            if name == "get_cpus_qos":
                require(a == PROC+0x530, name)
                result = self.qos
            elif name == "__sw_hweight64":
                result = a.bit_count()
            elif name == "__hrtimer_get_remaining":
                require(a == TASK+0x108 and not b, name)
                result = self.remaining
            elif name == "hrtimer_try_to_cancel":
                require(a == TASK+0x108, name)
                self.timers.append("cancel")
            elif name == "hrtimer_start_range_ns":
                require(a == TASK+0x108 and self.get(a+40) == self.sym["clusttimer_fn"], name)
                self.timers.append((b, c, d))
            elif name == "__kmalloc_cache_noprof":
                require((b, c) == (0x920, 48), (b, c))
                u.mem_write(ITEM, bytes(48))
                result = 0 if self.oom else ITEM
            elif name == "queue_work_on":
                require((a, b, c) == (32, QUEUE, ITEM+16) and not self.queued, name)
                require(self.get(c+24) == self.sym["sendevent_handler"], "worker")
                self.queued = True
                result = 1
            elif name == "kfree":
                require(a == ITEM and self.queued, name)
                self.queued = False
            elif name == "kobject_uevent_env":
                require((a, b, self.get(c+8)) == (DEV, 2, 0), name)
                self.events.append(self.string(self.get(c)))
            elif name == "memcpy":
                require(a == ITEM and b == CG+16 and c <= 32, name)
                if c:
                    u.mem_write(a, bytes(u.mem_read(b, c)))
                if self.flip:
                    self.put(CG+8, self.flip)
                    self.flip = 0
                result = a
            elif name == "scnprintf":
                fmt = self.string(c).replace(b"%016llx", b"%016x")
                args = (d, e)[:fmt.count(b"%")]
                out = fmt % args
                require(0 < b <= 4096, b)
                u.mem_write(a, out[:b-1]+b"\0")
                result = min(len(out), b-1)
            elif name == "snprintf":
                fmt = self.string(c)
                if fmt == b"%d\n":
                    args = ((d & 0xffffffff) ^ 0x80000000) - 0x80000000
                else:
                    count = fmt.count(b"%u")
                    args = (self.string(d), e & 0xffffffff, f & 0xffffffff)[:1+count]
                out = fmt % args
                require(b in (10, 100), b)
                u.mem_write(a, out[:b-1]+b"\0")
                result = len(out)
            elif name == "kstrtoint":
                raw = self.string(a)
                require(b == 10, b)
                if not re.fullmatch(rb"[+-]?[0-9]+\n?", raw):
                    result = -22
                elif not -(1 << 31) <= int(raw) < (1 << 31):
                    result = -34
                else:
                    self.put(c, int(raw), 4)
            else:
                raise ValueError(name)
        u.reg_write(UC_ARM64_REG_X0, result & MASK)

    def run(self, name, *args):
        u = self.u
        for i, v in enumerate(args):
            u.reg_write(UC_ARM64_REG_X0+i, v)
        u.reg_write(UC_ARM64_REG_SP, STACK)
        u.reg_write(UC_ARM64_REG_LR, STOP)
        u.emu_start(self.sym[name], STOP, count=40000)
        require(u.reg_read(UC_ARM64_REG_PC) == STOP and
                u.reg_read(UC_ARM64_REG_SP) == STACK and self.depth == 0, name)
        return u.reg_read(UC_ARM64_REG_X0)

    def event(self, name, *args):
        self.events.clear()
        self.run(name, *args)
        if self.queued:
            self.run("sendevent_handler", ITEM+16)
        require(not self.queued, name)
        return tuple(self.events)


def exercise(m):
    require(m.get(m.sym["state"], 4) == 1, "initial state")
    m.put(TASK+0x708, 74, 4)
    # Apply the same independent oracle to the stock and trial code.
    for legacy in range(16):
        m.put(LEGACY+0xd8, legacy, 4)
        for unified in range(3):
            m.put(CSS+0x50, CG if unified else 0)
            m.put(CG+0x770, unified == 2, 1)
            m.put(CRED+8, 10001, 4)
            frozen = bool(legacy & 14 or unified == 2)
            for sig in range(65):
                out = m.event("signal_catch_for_freeze", 0, sig, 0, TASK)
                expected = ()
                if frozen and sig in (3, 6, 9, 11):
                    expected = (b"KILLUID=10001:74" if legacy & 14 else b"KILLUID=10001",)
                require(out == expected, (legacy, unified, sig, out))
            for uid in (10000, 10001, 0xffffffff):
                m.put(CRED+8, uid, 4)
                for flags in range(4):
                    m.put(TR+20, flags, 4)
                    hit = frozen and uid > 10000 and flags & 1
                    expected = (b"BINDERUID=%d" % uid,) if hit else ()
                    out = m.event("binder_catch_for_freeze_notify", 0, PROC, 0, 0, flags >> 1, flags & 1)
                    require(out == expected, ("sync", uid, flags, out))
                    for space in (0, 51199, 51200, 51201, 1 << 32):
                        m.put(PROC+0x228, space)
                        out = m.event("binder_trans_for_freeze_notify", 0, PROC, 0, 0, TR)
                        require(out == (expected if space <= 51200 else ()), ("async", uid, flags, space, out))
    print("matched expected events for 3120 signals, 576 sync-hook and 2880 transaction-hook inputs")
    for oom in (False, True):
        m.oom = oom
        for pid in (0, 74):
            m.put(TASK+0x708, pid, 4)
            out = m.event("signal_catch_for_freeze", 0, 9, 0, TASK)
            require(out == (() if oom else (b"KILLUID=4294967295:74" if pid else b"KILLUID=4294967295",)), out)
    m.oom = False
    reads = []
    for raw in (b"0", b"bad", b"1\n", b"-1", b"99999999", b"100000000", b"2147483647",
                b"2147483648", b"-2147483648", b"1"):
        m.u.mem_write(BUF, raw+b"\0")
        require(m.run("unfreeze_set_state", DEV, 0, BUF, len(raw)) == len(raw), raw)
        # Model the cleared regular sysfs page, including padding after NUL.
        m.u.mem_write(BUF, bytes(128))
        n = m.run("unfreeze_show_state", DEV, 0, BUF)
        require(n <= 12, n)
        reads.append((m.get(m.sym["state"], 4), bytes(m.u.mem_read(BUF, n)), n))
        for sender in ("send_unfreeze_event", "send_unfreeze_event_withpid"):
            for oom in (False, True):
                m.oom = oom
                m.u.mem_write(BUF, b"KILL\0")
                event = m.event(sender, BUF, 123, 9)
                payload = b"KILLUID=123:9" if sender.endswith("withpid") else b"KILLUID=123"
                require(event == ((payload,) if reads[-1][0] and not oom else ()), (sender, raw, oom))
        m.oom = False
        m.u.mem_write(BUF, b"13\n\0")
        out = m.event("send", DEV, 0, BUF, 3)
        require(out == ((b"UID=13\n", b"KILLUID=1000") if reads[-1][0] else ()), out)
    return reads


def counters(m):
    # Synthetic platform device, channel count, port map and shared memory.
    for address, value in [(DEV+0x98, PROC), (PROC+0xc0, CG), (PROC+0x38, ITEM),
                           (PROC+0x70, CSS), (PROC+0x48, TR)]:
        m.put(address, value)
    m.put(CSS+5, 4, 1)
    m.put(CSS+6, 2, 1)
    for i in range(4):
        m.put(TR+3*i, 255 if i == 0 else i, 1)
        m.put(TR+3*i+1, 100+i, 2)
        m.put(CG+16+8*i, 40+i)
    cases = []
    for count in range(5):
        m.put(PROC+0x85, count, 1)
        for timestamp in (0, 100):
            for seq, flip in [(0, 0), (1, 0), (2, 3), (2, 4), (0xfffffffe, 0)]:
                m.flip = flip
                m.put(CG, timestamp)
                m.put(CG+8, seq)
                m.u.mem_write(BUF, bytes(4096))
                m.u.mem_write(ITEM, bytes(32))
                n = m.run("perfmon_counter_dump_show", DEV, 0, BUF)
                busy = seq == 1 or (timestamp and flip == 3)
                require(n == MASK-21 if busy else 0 < n < 4096, (count, timestamp, seq, flip, n))
                cases.append((n, bytes(m.u.mem_read(BUF, 256)), m.get(CG)))
    return cases


def cluster(m):
    # Compare state transitions, timer requests and the signed 32-bit return.
    m.put(m.sym["__cpu_possible_mask"], 255, 4)
    m.put(PROC+0x4d0, CSS)
    m.put(PROC+0x5a0, CG)
    m.put(PROC+0x5b0, 2, 4)
    for i in range(2):
        m.put(CG+64*i+8, 100)
        m.put(CG+64*i+16, 5000*(1+i))
    cases = []
    for idx, qos, mask, flags, remaining in product(
            (-1, 0, 1), (99, 100), (15, 255), range(128), (999, 1000)):
        m.timers = []
        m.qos, m.remaining = qos, remaining
        m.u.mem_write(TASK, bytes(512))
        m.put(TASK+0xa0, PROC)
        m.put(PROC+0x530, mask, 4)
        m.put(PROC+0x5b4, idx, 4)
        m.put(TASK+0x14, -1 if flags & 32 else 0, 4)
        m.put(TASK+0x168, 12345)
        m.put(TASK+0x160, 1000)
        m.put(TASK+0x150, 999 if flags & 64 else 1001)
        for bit, offset in enumerate((0x194, 0x196, 0x197, 0x198, 0x199)):
            m.put(TASK+offset, (flags >> bit) & 1, 1)
        ret = m.run("cluster_power_down", TASK) & 0xffffffff
        require(ret in (0, 0xffffffff), ret)
        if idx == -1 or qos < 100:
            require(ret == (0 if idx == -1 else 0xffffffff) and not m.timers, "QoS")
        cases.append((ret, m.get(TASK+16, 4), m.get(TASK+0x148),
                      m.get(TASK+13, 1), m.get(TASK+0x196, 4), tuple(m.timers)))
    require(any(row[-1] for row in cases), "no timers exercised")
    return cases


if __name__ == "__main__":
    stock, trial = map(Path, sys.argv[1:])
    with (Path(__file__).resolve().parents[2]/"vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    for name, test in (("msm_show_resume_irq.ko", exercise), ("slc_perfmon.ko", counters),
                       ("qcom_lpm.ko", cluster)):
        require(hashlib.sha256((stock/name).read_bytes()).hexdigest() == hashes[name], "stock hash")
        print(name)
        modules = [Module(p/name) for p in (stock, trial)]
        results = []
        for label, module in zip(("Stock", "Trial"), modules):
            if test == exercise:
                print(label, end=" ")
            results.append(test(module))
        a, b = results
        require(a == b, [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y][:2])
        if test == exercise:
            x, y = [m.logs for m in modules]
            require(len(x) == len(y), ("log count", len(x), len(y)))
            for i, (left, right) in enumerate(zip(x, y)):
                require(left == right, ("log", i, left, right))
            print("Matching log formats and arguments", len(x))
            print("Matched 40 direct sender cases including allocation failures")
        print("Matched", len(a), {exercise: "state readbacks", counters: "counter snapshots",
                                  cluster: "cluster power-down decisions"}[test])
