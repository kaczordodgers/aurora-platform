from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / 'udev/85-aurora-hide-apple-partitions.rules'

APPLE_INTERNAL_GUIDS = (
    '69646961-6700-11aa-aa11-00306543ecac',  # iBootSystemContainer
    '52637672-7900-11aa-aa11-00306543ecac',  # RecoveryOSContainer
    '426f6f74-0000-11aa-aa11-00306543ecac',  # Apple Boot
    '7c3457ef-0000-11aa-aa11-00306543ecac',  # Apple APFS container (macOS + stub)
)


class HideApplePartitionsRuleTest(unittest.TestCase):
    def test_rule_syntax_with_udevadm(self):
        udevadm = shutil.which('udevadm')
        if not udevadm:
            self.skipTest('udevadm not installed')
        result = subprocess.run(
            [udevadm, 'verify', '--no-style', str(RULE)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_scopes_to_internal_apple_nvme_and_covers_all_apple_guids(self):
        text = RULE.read_text()
        self.assertIn('SUBSYSTEMS=="nvme", ATTRS{transport}=="apple-nvme"', text)
        self.assertIn('ENV{ID_PART_ENTRY_SCHEME}!="gpt"', text)
        self.assertIn('ENV{UDISKS_IGNORE}="1"', text)
        for guid in APPLE_INTERNAL_GUIDS:
            self.assertIn(guid, text)
        # Must not hide generic Linux filesystems or external USB/PCIe drives.
        self.assertNotIn('0fc63daf-8483-4772-8e79-3d69d8477de4', text)
        self.assertNotIn('SUBSYSTEMS=="usb"', text)
        self.assertNotIn('ATTRS{transport}=="pcie"', text)

    def test_apfs_starts_read_only_on_every_bus(self):
        lines = [line for line in RULE.read_text().splitlines() if line and not line.startswith('#')]
        read_only = 'ENV{ID_FS_TYPE}=="apfs", ENV{UDISKS_MOUNT_OPTIONS_APFS_DEFAULTS}="ro"'
        self.assertIn(read_only, lines)
        # Only the action and subsystem checks may skip it: a USB disk, or one
        # without a partition table, has to reach it too.
        self.assertEqual(lines[:lines.index(read_only)], [
            'ACTION!="add|change", GOTO="aurora_apple_partitions_end"',
            'SUBSYSTEM!="block", GOTO="aurora_apple_partitions_end"',
        ])

    def test_make_install_common_installs_rule(self):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(
                ['make', 'install-common', f'DESTDIR={td}', 'PREFIX=/usr'],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
            installed = Path(td) / 'usr/lib/udev/rules.d/85-aurora-hide-apple-partitions.rules'
            self.assertTrue(installed.is_file())
            self.assertEqual(installed.read_text(), RULE.read_text())


if __name__ == '__main__':
    unittest.main()
