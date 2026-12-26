# REDMAGIC 11 Pro · NX809J kernel research

Private standalone audit of ZTE’s Android 16 Linux 6.12.23 release. No ROM integration, device changes or approved flashable builds.

**[Read the audit](AUDIT.md)** · [Module evidence](evidence/module-inventory.md) · [79 changed paths](evidence/changed-paths.txt) · [Verified import run](https://github.com/austineyoung2000/android_kernel_nubia_NX809J_reconstruction/actions/runs/51878627312)

## Branches

| Branch | Purpose |
|---|---|
| [zte-stock](https://github.com/austineyoung2000/android_kernel_nubia_NX809J_reconstruction/tree/zte-stock) | Original extracted source and prebuilts. Preserve as the comparison point. |
| [reconstruction](https://github.com/austineyoung2000/android_kernel_nubia_NX809J_reconstruction/tree/reconstruction) | Starts at the exact stock commit. No replacements integrated. |
| [experimental](https://github.com/austineyoung2000/android_kernel_nubia_NX809J_reconstruction/tree/experimental) | Reserved for isolated experiments. Starts at stock. |
| [coding-br-reference](https://github.com/austineyoung2000/android_kernel_nubia_NX809J_reconstruction/blob/coding-br-reference/references.json) | Pinned external revisions and audit evidence. No copy of community firmware or binary candidates. |
| main | Audit notes, provenance and reproduction tools. |

## Original release

[ZTE Open Source](https://opensource.ztedevices.com/) → Smart Phones → NX809J → source code. Review the vendor download terms. [Archive](https://download.ztedevices.com/device/global/support/opensource/2/20251225_02/NX809J_Android16_kernel%286.12.23%29.tar.gz) size is 1,385,287,128 bytes.

```text
SHA-256  10737aff687ce83aed242d7e07b966cd2e16d022ca8d9743c05ab3a57882b62b
Git tree 0a989e2aeb3baa618d02b8787b70e398f41ccd9b
```

All 100,935 tracked paths were checked against the archive by Git blob hash, including symlink targets. The archive repeats 432 names as hard links. Git records file contents, executable flags and symlinks. It does not preserve hard-link identity, empty directories, timestamps, ownership or all filesystem permissions. Use the archive for those. The digest is measured here, not a vendor signature.

## Comparison

Against [Coding-BR’s pinned kernel](https://github.com/Coding-BR/android_kernel_nubia_sm8850_qwjujube/tree/efee6f411184886b0fbdaf63fc9db36b3ed96036), 95,909 paths match exactly, 79 shared paths changed, 4,947 paths appear only in ZTE and 105,562 only in Coding-BR. Of the latter, 104,002 are under `decompiled/`. The larger repository does not establish source completeness.

From a clone of this repository on main, fetch the stock tree and use a separate no-checkout clone. The script reads Git objects without executing vendor build scripts. If Coding-BR’s default branch has advanced, ensure the pinned commit remains available locally.

```bash
git fetch origin zte-stock
git clone --no-checkout --single-branch --branch main https://github.com/Coding-BR/android_kernel_nubia_sm8850_qwjujube.git ../coding-br-nx809j
python3 audit.py . ../coding-br-nx809j > ../nx809j-delta.tsv
```

To repeat the source-name search, run [scan.py](evidence/scan.py) with the stock checkout as the working directory. The import workflow is limited to pushes changing its own file on main. It verifies the archive digest and tree before attempting to create all three source branches atomically. It uses no force push.
