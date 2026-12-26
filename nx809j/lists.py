"""Generate the release's arm64 protection and KMI lists without running Starlark."""
from pathlib import Path
import ast
import hashlib
import re
import sys

root, out = map(Path, sys.argv[1:])

def pinned(file, digest):
    data = (root / file).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        sys.exit(f"{file} changed. Review the arm64 rules before regenerating.")
    return data.decode()

modules = pinned("modules.bzl", "d0fde197a9e945563925b22539f85e73421900b249f0939aeb4ca4b293425901")
build = pinned("BUILD.bazel", "fef1925af5a8c31543e9b8514037c7e193e33a66da5cc239a5487f13b53404d2")
data = {node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse(modules).body if isinstance(node, ast.Assign) and isinstance(node.value, ast.List)}
# Mirror get_gki_protected_modules_list("arm64"), including KUnit.
included = set()
for key in ("_COMMON_GKI_MODULES_LIST", "_ARM64_GKI_MODULES_LIST",
            "_KUNIT_FRAMEWORK_MODULES", "_KUNIT_COMMON_MODULES_LIST", "_KUNIT_CLK_MODULES_LIST"):
    included.update(data[key])
excluded = set(data["_COMMON_UNPROTECTED_MODULES_LIST"])
if not excluded <= included or not all(x.endswith(".ko") for x in included):
    sys.exit("Unexpected module list")
protected = [name[:-3] for name in sorted(included - excluded)]
paths = set(re.findall(r'"(gki/aarch64/symbols/[a-zA-Z0-9_]+)"', build))
if len(paths) != 26:
    sys.exit("Unexpected arm64 symbol sources")
symbols = set()
for path in paths:
    for line in (root / path).read_text().splitlines():
        value = line.strip()
        if not value or value.startswith("#") or value == "[abi_symbol_list]":
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_]+", value):
            sys.exit(f"Unexpected entry in {path}: {value}")
        symbols.add(value)
if not protected or not {"module_layout", "mem_alloc_profiling_key", "spi_sync"} <= symbols:
    sys.exit("Incomplete lists")
out.mkdir(parents=True, exist_ok=True)
for name, entries in (("protected_module_names_list", protected),
                      ("abi_symbollist.raw", sorted(symbols))):
    payload = ("\n".join(entries) + "\n").encode()
    (out / name).write_bytes(payload)
    print(name, len(entries), hashlib.sha256(payload).hexdigest())
