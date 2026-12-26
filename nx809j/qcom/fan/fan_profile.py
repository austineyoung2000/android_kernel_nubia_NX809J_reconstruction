"""Select only the fan profile established for the supplied reference."""
import hashlib
from pathlib import Path
import sys

# MOVZ W9, #step at fan_level_set+0xa4, followed by MUL at +0xac.
PROFILES = {
    "4da6fb10051f99abf84552f6f0dd7ef2dc21f331871ec9988ce2e922e0012793": 8000,
    "c44fcbcc2f571cfa6cdc286be02ea0478c5edb7c9606810bea90e27b0f56ebdb": 5500,
}


def select(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest not in PROFILES:
        raise ValueError("Unrecognized soc_fan.ko, refusing to guess the level step")
    return PROFILES[digest]


if __name__ == "__main__":
    print("#define FAN_STEP_NS %dU" % select(Path(sys.argv[1])))
