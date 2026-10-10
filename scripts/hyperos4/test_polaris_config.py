#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Exercise final-config rejection paths without booting or modifying a device."""
from pathlib import Path
import subprocess
import tempfile
import unittest


CHECK = Path(__file__).with_name("check_polaris_config.sh")
CONFIG = """CONFIG_MACH_XIAOMI_D5X=y
CONFIG_FS_VERITY=y
CONFIG_FS_VERITY_BUILTIN_SIGNATURES=y
CONFIG_SYSTEM_DATA_VERIFICATION=y
CONFIG_KEYS=y
CONFIG_CRYPTO_SHA256=y
CONFIG_EXT4_FS=y
CONFIG_F2FS_FS=y
CONFIG_EXT4_FS_POSIX_ACL=y
CONFIG_F2FS_FS_POSIX_ACL=y
CONFIG_FUSE_FS=y
CONFIG_PSI=y
CONFIG_CGROUPS=y
CONFIG_MEMCG=y
# CONFIG_PSI_DEFAULT_DISABLED is not set
# CONFIG_SDCARD_FS is not set
CONFIG_CMDLINE="ramoops_memreserve=4M"
"""


class ConfigCheckTest(unittest.TestCase):
    def check(self, config, expected):
        result = subprocess.run(["bash", str(CHECK), "/dev/stdin"],
                                input=config, text=True, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_valid_not_set_and_explicit_n(self):
        self.check(CONFIG, 0)
        self.check(CONFIG.replace("# CONFIG_SDCARD_FS is not set", "CONFIG_SDCARD_FS=n"), 0)
        self.check(CONFIG.replace("\n", "\r\n"), 0)

    def test_disabled_missing_modular_or_duplicate_capability(self):
        for replacement in ("", "CONFIG_FS_VERITY=m\n", "CONFIG_FS_VERITY=n\n"):
            with self.subTest(replacement=replacement):
                self.check(CONFIG.replace("CONFIG_FS_VERITY=y\n", replacement), 1)
        self.check(CONFIG + "CONFIG_PSI=y\n", 1)

    def test_sdcardfs_and_optional_split_symbols(self):
        self.check(CONFIG.replace("# CONFIG_SDCARD_FS is not set", "CONFIG_SDCARD_FS=y"), 1)
        self.check(CONFIG + "CONFIG_EXT4_FS_VERITY=y\nCONFIG_F2FS_FS_VERITY=y\n", 0)
        self.check(CONFIG + "# CONFIG_F2FS_FS_VERITY is not set\n", 1)

    def test_boot_time_disablers(self):
        for argument in ("psi=0", "cgroup_disable=pressure", "cgroup_disable=cpu,memory"):
            with self.subTest(argument=argument):
                self.check(CONFIG.replace("ramoops_memreserve=4M", argument), 1)
        self.check(CONFIG.replace("ramoops_memreserve=4M", "psi=1 cgroup_disable=cpu"), 0)

    def test_runtime_cmdline_from_bootloader(self):
        with tempfile.TemporaryDirectory() as directory:
            cmdline = Path(directory) / "cmdline"
            for value, expected in (("console=tty0 psi=0", 1),
                                    ("console=tty0 cgroup_disable=pressure", 1),
                                    ("console=tty0 psi=1", 0)):
                with self.subTest(value=value):
                    cmdline.write_text(value + "\n", encoding="utf-8")
                    result = subprocess.run(["bash", str(CHECK), "/dev/stdin", str(cmdline)],
                                            input=CONFIG, text=True, capture_output=True)
                    self.assertEqual(result.returncode, expected,
                                     result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
