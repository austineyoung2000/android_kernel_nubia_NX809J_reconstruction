"""Exercise the staged PAS block on the host. No firmware or kernel calls."""
import subprocess
import sys
import tempfile
from pathlib import Path

source = (Path(sys.argv[1]) / "drivers/soc/qcom/mdt_loader.c").read_text()
start = source.index("ret = qcom_scm_pas_init_image(", source.index("int qcom_mdt_pas_init("))
block = source[start:source.index("if (relocate)", start)]
program = r"""
#include <assert.h>
#include <string.h>
#include <stdbool.h>
static int calls, frees, failures, logs, fatal, dev, ctx, metadata;
static bool dma_phys_below_32b;
enum { pas_id = 1, metadata_len = 7 };
static int qcom_scm_pas_init_image(int id, int m, int len, int c, int d)
{
    assert(id == pas_id && m == metadata && len == metadata_len && c == ctx);
    assert(d == (dma_phys_below_32b ? dev : 0) && !frees);
    return ++calls <= failures ? -calls : 0;
}
#undef NULL
#define NULL 0
#define kfree(m) do { assert((m) == metadata); ++frees; } while (0)
#define dev_err(...) (++logs)
#define panic(...) do { assert(frees == 1); ++fatal; return -99; } while (0)
static int run(const char *fw_name)
{
    int ret;
""" + block + r"""
    return 0;
out:
    return ret;
}
int main(void)
{
    dev = 4; ctx = 8; metadata = 16;
    for (int dma = 0; dma <= 1; ++dma)
    for (int adsp = 0; adsp <= 1; ++adsp)
    for (failures = 0; failures <= 2; ++failures) {
        dma_phys_below_32b = dma;
        calls = frees = logs = fatal = 0;
        int result = run(adsp ? "qcom/adsp.mdt" : "cdsp.mdt");
        assert(calls == 1 + (adsp && failures) && frees == 1);
        assert(fatal == (adsp && failures == 2));
        assert(logs == (adsp ? failures : !!failures));
        assert(result == (fatal ? -99 : (!adsp && failures ? -1 : 0)));
    }
}
"""
with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "test"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", binary],
                   input=program, text=True, check=True)
    subprocess.run([binary], check=True)
print("12 mocked PAS cases passed")
