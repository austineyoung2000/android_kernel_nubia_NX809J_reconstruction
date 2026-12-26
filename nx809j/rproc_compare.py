"""Compare the pinned ARM64 modules offline, resolving ELF references by name."""
from collections import Counter
import struct
from elftools.elf.elffile import ELFFile


def snapshot(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        tab = elf.get_section_by_name(".symtab")
        funcs = {(s["st_shndx"], s["st_value"]): s.name for s in tab.iter_symbols()
                 if s["st_info"]["type"] == "STT_FUNC" and s["st_size"]}
        refs = {}
        for section in (".data", ".rodata", ".text"):
            rel = elf.get_section_by_name(".rela" + section)
            if rel is None:
                continue
            for r in rel.iter_relocations():
                t = tab.get_symbol(r["r_info_sym"])
                idx = t["st_shndx"]
                label = t.name or elf.get_section(idx).name
                value = r["r_addend"]
                if label == ".rodata.str1.1":
                    value = elf.get_section(idx).data()[value:].split(b"\0", 1)[0]
                elif label in (".text", ".init.text", ".exit.text"):
                    value = funcs.get((idx, value), value)
                refs[section, r["r_offset"]] = r["r_info_type"], label, value
        data = {n: elf.get_section_by_name(n).data() for n in (".rodata", ".data")
                if elf.get_section_by_name(n) is not None}
        data_refs = {k: v for k, v in refs.items() if k[0] != ".text"}
        text = elf.get_section_by_name(".text").data()
        normalized, calls = {}, {}
        for (idx, start), name in funcs.items():
            if elf.get_section(idx).name != ".text":
                continue
            sym, = tab.get_symbol_by_name(name)
            ops = []
            calls[name] = []
            for pc in range(start, start + sym["st_size"], 4):
                word, = struct.unpack_from("<I", text, pc)
                target = refs.get((".text", pc))
                if word & 0xfc000000 == 0x94000000:
                    if target is None:
                        delta = ((word & 0x3ffffff) ^ 0x2000000) - 0x2000000
                        target = ("local", funcs[idx, pc+4*delta])
                    calls[name].append(target)
                    word = 0x94000000
                ops.append((word, target))
            normalized[name] = ops
        return data, data_refs, normalized, calls


def check_stop(stock, trial):
    a, b = [snapshot(p)[2]["qcom_q6v5_request_stop"] for p in (stock, trial)]
    if a == b:
        return
    # Stock saves the ack in w8, sets w0 to zero, then branches to the epilogue.
    # The trial branches on w0 directly to the shared zero-return instruction.
    if (len(a) != 40 or len(b) != 38 or a[:8] != b[:8] or a[11:] != b[9:]
            or a[8:11] != [(0x2a0003e8, None), (0x2a1f03e0, None), (0x37000348, None)]
            or b[8] != (0x37000320, None) or b[33] != (0x2a1f03e0, None)
            or a[7][1][1] != "qcom_sysmon_shutdown_acked"):
        raise ValueError("Unexpected Q6V5 stop path")


def compare_paths(stock, trial):
    a, b = snapshot(stock), snapshot(trial)
    if a[:2] != b[:2]:
        raise ValueError("Data or relocated targets differ in " + stock.name)
    print(stock.name, "matching data bytes", sum(map(len, a[0].values())),
          "matching data relocations", len(a[1]))
    if a[2].keys() != b[2].keys():
        raise ValueError("Different .text function names")
    changed = sorted(k for k in a[2] if a[2][k] != b[2][k])
    print("After resolving direct calls and relocations, differing .text functions", changed)
    print("Different direct call counts by target",
          sorted(k for k in a[3] if Counter(a[3][k]) != Counter(b[3][k])))


def by_object(path):
    data, refs, code, _ = snapshot(path)
    objects = {}
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        for sym in elf.get_section_by_name(".symtab").iter_symbols():
            if sym["st_info"]["type"] != "STT_OBJECT" or not sym["st_size"]:
                continue
            section = elf.get_section(sym["st_shndx"]).name
            if section not in data:
                continue
            start = sym["st_value"]
            key = section, sym.name
            if key in objects:
                raise ValueError(key)
            objects[key] = start, data[section][start:start+sym["st_size"]]

    def address(section, offset):
        for key, (start, raw) in objects.items():
            if key[0] == section and start <= offset < start + len(raw):
                return key, offset - start
        return section, offset

    def target(ref):
        if ref and ref[1] in data:
            return ref[0], *address(ref[1], ref[2])
        return ref

    named = {key: raw for key, (_, raw) in objects.items()}
    mapped = {address(*k): target(v) for k, v in refs.items()}
    text = {name: [(w, target(t)) for w, t in ops] for name, ops in code.items()}
    return named, mapped, text
