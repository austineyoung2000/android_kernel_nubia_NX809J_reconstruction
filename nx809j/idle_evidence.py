"""Additional NX809J checks. Keep raw differences in the main report."""
from elftools.elf.elffile import ELFFile

FREEZER = {
    "cgroup_freezing", "cgroup_is_cgroup2_freezing", "send_unfreeze_event",
    "send_unfreeze_event_withpid", "sendevent_handler", "signal_catch_for_freeze",
    "binder_catch_for_freeze_notify", "binder_trans_for_freeze_notify",
    "send", "unfreeze_show_state", "unfreeze_set_state",
}


def resolve(path, functions):
    """Resolve exact BSS object starts and interior text references by symbol."""
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        text = elf.get_section_by_name(".text").data()
        symbols = list(elf.get_section_by_name(".symtab").iter_symbols())
        bss, spans, tags = {}, [], {}
        for sym in symbols:
            size, pos = sym["st_size"], sym["st_value"]
            if not size or not isinstance(sym["st_shndx"], int):
                continue
            section = elf.get_section(sym["st_shndx"]).name
            if section == ".bss" and sym["st_info"]["type"] == "STT_OBJECT":
                if pos in bss:
                    raise ValueError("Ambiguous BSS symbol")
                bss[pos] = sym.name, size
            if section == ".text" and sym["st_info"]["type"] == "STT_FUNC":
                spans.append((pos, pos + size, sym.name))
                if sym.name in FREEZER:
                    if pos < 4:
                        raise ValueError("Missing KCFI prefix")
                    tags[sym.name] = text[pos-4:pos]

    def named(ref):
        if ref and ref[1] == ".bss":
            if ref[2] not in bss:
                raise ValueError("Unresolved BSS reference")
            return ref[:2] + bss[ref[2]]
        if ref and ref[1] == ".text" and isinstance(ref[2], int):
            for lo, hi, name in spans:
                if lo <= ref[2] < hi:
                    return ref[:2] + (name, ref[2] - lo)
            raise ValueError("Unresolved interior code reference")
        return ref

    return tags, {k: [(w, named(r)) for w, r in ops] for k, ops in functions.items()}


def allocation_tags(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        return {s.name: (s["st_value"], s["st_size"])
                for s in elf.get_section_by_name(".symtab").iter_symbols()
                if s.name.endswith("._alloc_tag")}


def check_resume(stock, trial, x, y):
    tags = allocation_tags(stock)
    sites = {"send_unfreeze_event._alloc_tag", "send_unfreeze_event_withpid._alloc_tag"}
    if tags.keys() != sites or tags != allocation_tags(trial):
        raise ValueError("Freezer allocation sites differ")
    print("Matching freezer allocation tag names, offsets and sizes", len(tags))
    a, left = resolve(stock, x)
    b, right = resolve(trial, y)
    if a.keys() != FREEZER or a != b:
        raise ValueError("Freezer KCFI type mismatch")
    print("Matching freezer KCFI prefixes", len(a))
    only_layout = sorted(k for k in left if x[k] != y[k] and left[k] == right[k])
    if only_layout != ["gic_s2idle_enter", "gic_s2idle_exit", "msm_show_resume_irqs",
                       "readl_relaxed", "sendevent_handler"]:
        raise ValueError("Resume relocation differences changed")
    print("Only symbol placement differs", only_layout)
    # The state load and stack-local env stores are scheduled in reverse order.
    ops = right["send"][:]
    ops[24], ops[25] = ops[25], ops[24]
    if ops != left["send"]:
        raise ValueError("Unexpected test attribute change")
    print("send matches after resolving dev and checking one instruction swap")
    print("Other freezer differences", sorted(k for k in FREEZER - {"send"}
                                               if left[k] != right[k]))


def check_widths(module, x, y):
    # Compare every operation including relocation targets outside these pairs.
    if module == "memlat":
        name = "memlat_update_work"
        # AND X0,X8,#0xffffffff versus MOV W0,W8 (zero-extends).
        expected = {356: (0x92407d00, 0x2a0803e0)}
    elif module == "bwmon":
        name = "bwmon_update_cur_freq"
        # Shift by 16, then mask bits 20..31 into argument 1 before BLR.
        # The scratch register X8 may have different high bits.
        expected = {264: (0x53103d08, 0xd370bd08), 265: (0x120c2d01, 0x926c2d01),
                    394: (0x92407d29, 0x2a0903e9)}
    else:
        return
    changes = {i: (a, b) for i, (a, b) in enumerate(zip(x[name], y[name])) if a != b}
    if len(x[name]) != len(y[name]) or changes != {
            i: ((a, None), (b, None)) for i, (a, b) in expected.items()}:
        raise ValueError("Unexpected register-width differences in " + name)
    print(name, "verified register-width differences at instruction indices", sorted(changes))
