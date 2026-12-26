"""Offline checks for the pinned NX809J ARM64 modules and Clang 19 builds."""
import struct
from elftools.elf.elffile import ELFFile


def registration(path):
    with open(path, "rb") as f:
        elf = ELFFile(f)
        table = elf.get_section_by_name(".symtab")
        sym, = table.get_symbol_by_name("zlog_register_client")
        start = sym["st_value"]
        if (start, sym["st_size"]) != (0x264, 828):
            raise ValueError("Unrecognized registration layout")
        words = {i: v for i, (v,) in enumerate(struct.iter_unpack("<I",
                 elf.get_section_by_name(".text").data()[start:start+828]))}
        words = {start + 4*i: w for i, w in words.items()}
        refs = {}
        for r in elf.get_section_by_name(".rela.text").iter_relocations():
            pc = r["r_offset"]
            if pc not in words:
                continue
            sym = table.get_symbol(r["r_info_sym"])
            addend = r["r_addend"]
            name = sym.name or elf.get_section(sym["st_shndx"]).name
            if name == ".rodata.str1.1":
                data = elf.get_section_by_name(name).data()
                addend = data[addend:].split(b"\0", 1)[0]
            refs[pc] = (r["r_info_type"], name, addend)
        return words, refs


def branch(pc, w):
    # Compare branch operands and destinations, including backward branches.
    if w & 0xfc000000 == 0x14000000:
        bits, shift = 26, 0
    elif w & 0xff000010 == 0x54000000 or w & 0x7e000000 == 0x34000000:
        bits, shift = 19, 5
    elif w & 0x7e000000 == 0x36000000:
        bits, shift = 14, 5
    else:
        return w, None
    mask = (1 << bits) - 1
    offset = (w >> shift) & mask
    if offset >> (bits - 1):
        offset -= 1 << bits
    return w & ~(mask << shift), pc + offset * 4


def moved(pc):
    if pc is not None:
        if 0x38c <= pc < 0x3a8:
            return pc + 0xe4
        if 0x3a8 <= pc < 0x48c:
            return pc - 0x1c
    return pc


def check_registration(stock, trial):
    a, x = registration(stock)
    b, y = registration(trial)
    if a == b and x == y:
        return
    if {moved(pc): v for pc, v in x.items()} != y:
        raise ValueError("Registration relocation targets differ")
    for pc, w in a.items():
        other = b[moved(pc)]
        if pc in (0x384, 0x388, 0x404):
            continue
        op, target = branch(pc, w)
        if (op, moved(target)) != branch(moved(pc), other):
            raise ValueError(f"Unexpected registration instruction at {pc:#x}")
    # TST/B.NE vs CMP/B.LO, with the duplicate block moved past the failure path.
    # The second comparison uses w24 vs x24. Both loops start at 0 and stop at 32.
    if (a[0x384], a[0x388], a[0x404]) != (0xf27b6abf, 0x54000101, 0x71007f1f):
        raise ValueError("Unexpected stock slot checks")
    if (b[0x384], b[0x388], b[0x3e8]) != (0xf10082bf, 0x54000743, 0xf1007f1f):
        raise ValueError("Unexpected trial slot checks")
    for i in range(33):
        duplicate = 0x3a8 if i & 0xffffffe0 else 0x38c
        if moved(duplicate) != (0x470 if i < 32 else 0x38c):
            raise ValueError("Duplicate lookup mismatch")
        if ((i & 0xffffffff) <= 31) != (i <= 31):
            raise ValueError("Free slot lookup mismatch")


def callback_data(path):
    with open(path, "rb") as f:
        elf = ELFFile(f)
        text = elf.get_section_by_name(".text").data()
        symbols = elf.get_section_by_name(".symtab")
        result = []
        for name in ("get_ss_panic_buf_byte", "set_ss_panic_buf_byte",
                     "get_ss_symbol_from_rproc_name"):
            sym, = symbols.get_symbol_by_name(name)
            start = sym["st_value"]
            result.append(text[start-4:start+sym["st_size"]])
        result.append(elf.get_section_by_name(".data").data())
        for r in elf.get_section_by_name(".rela.data").iter_relocations():
            sym = symbols.get_symbol(r["r_info_sym"])
            data = elf.get_section(sym["st_shndx"]).data()
            result.append((r["r_offset"], r["r_info_type"],
                           data[sym["st_value"]+r["r_addend"]:].split(b"\0", 1)[0]))
        return result


def diagnostic_targets(path):
    """Resolve calls, storage and log strings relative to each changed function."""
    with open(path, "rb") as f:
        elf = ELFFile(f)
        table = elf.get_section_by_name(".symtab")
        refs = list(elf.get_section_by_name(".rela.text").iter_relocations())
        result = {}
        for name in ("get_ss_panic_buf_byte", "set_ss_panic_buf_byte",
                     "get_ss_symbol_from_rproc_name", "qcom_q6v5_wait_for_start",
                     "q6v5_wdog_interrupt", "q6v5_fatal_interrupt", "qcom_q6v5_init"):
            sym, = table.get_symbol_by_name(name)
            for r in refs:
                offset = r["r_offset"] - sym["st_value"]
                if not 0 <= offset < sym["st_size"]:
                    continue
                target = table.get_symbol(r["r_info_sym"])
                label = target.name or elf.get_section(target["st_shndx"]).name
                value = r["r_addend"]
                if label == ".rodata.str1.1":
                    data = elf.get_section_by_name(label).data()
                    value = data[value:].split(b"\0", 1)[0]
                elif label == ".text":
                    value = next(s.name for s in table.iter_symbols()
                                 if s["st_info"]["type"] == "STT_FUNC"
                                 and s["st_shndx"] == target["st_shndx"]
                                 and s["st_value"] == value)
                result[name, offset] = (r["r_info_type"], label, value)
        return result
