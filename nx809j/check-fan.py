"""Compare the isolated fan build with the pinned NX809J fan ELF."""
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from module_versions import inspect, module_metadata

sys.path.insert(0, str(Path(__file__).resolve().parent / "qcom" / "fan"))
from fan_profile import select


def controls(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        attrs, = table.get_symbol_by_name("chip_attrs")
        if attrs["st_size"] != 40:
            raise ValueError("Expected four controls plus terminator")
        relocs = {}

        def target(section, offset):
            if section not in relocs:
                data = elf.get_section_by_name(".rela" + elf.get_section(section).name)
                relocs[section] = {r["r_offset"]: r for r in data.iter_relocations()}
            r = relocs[section].get(offset)
            if r is None:
                return None
            sym = table.get_symbol(r["r_info_sym"])
            return sym["st_shndx"], sym["st_value"] + r["r_addend"]

        result = []
        for i in range(4):
            section, pos = target(attrs["st_shndx"], attrs["st_value"] + i * 8)
            strings, offset = target(section, pos)
            name = elf.get_section(strings).data()[offset:].split(b"\0", 1)[0].decode()
            mode = int.from_bytes(elf.get_section(section).data()[pos+8:pos+10], "little")
            types = []
            for slot in (16, 24):
                callback = target(section, pos + slot)
                if callback is None:
                    types.append(None)
                else:
                    text, entry = callback
                    if entry < 4:
                        raise ValueError(name)
                    types.append(elf.get_section(text).data()[entry-4:entry])
            result.append((name, mode, types))
        return result


if len(sys.argv) != 3:
    sys.exit("check-fan.py BOOT_MODULES FAN_STAGE")
ref, trial = [Path(d) / "soc_fan.ko" for d in sys.argv[1:]]
step = select(ref)
with ref.open("rb") as stream:
    elf = ELFFile(stream)
    text = elf.get_section_by_name(".text").data()
    if int.from_bytes(text[0xe38:0xe3c], "little") != 0x52800009 | (step << 5):
        raise ValueError("Reference level step instruction changed")
with trial.open("rb") as stream:
    fields = ELFFile(stream).get_section_by_name(".modinfo").data().split(b"\0")
    if f"nx_fan_step_ns={step}U".encode() not in fields:
        raise ValueError("Wrong fan profile")
print("Reference and trial level step", step, "ns")
a = inspect(ref)
b = inspect(trial)
for label, x, y in zip(("imports", "exports"), a, b):
    print(label, "matching", len(x.items() & y.items()), "stock", len(x), "trial", len(y))
    print("missing", sorted(x.keys() - y.keys()), "extra", sorted(y.keys() - x.keys()),
          "changed", sorted(k for k in x.keys() & y.keys() if x[k] != y[k]))
same = module_metadata(ref) == module_metadata(trial)
print("Selected metadata matches", same)
left, right = controls(ref), controls(trial)
for original, built in zip(left, right):
    print(built[0], oct(built[1]), "mode and callback types match", original == built)
sys.exit(int(not same or left != right or a[:2] != b[:2]))
