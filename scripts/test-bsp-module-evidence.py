#!/usr/bin/env python3
"""Exercise canonical export-owner paths in retained BSP symbol tables."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    'audit_module_evidence', ROOT / 'scripts/audit-bsp-module-evidence.py')
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class SymbolTablePathChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.table = Path(self.temp.name) / 'Module.symvers'

    def test_internal_dot_components_are_canonicalized(self):
        self.table.write_text(
            '0x00000001\tshared\tdrivers/./owner\tEXPORT_SYMBOL\t\n'
            '0x00000002\tdevice_shared\tkernel_device_modules-6.6/./owner\tEXPORT_SYMBOL\t\n')
        rows = AUDIT.read_symbols(self.table)
        self.assertEqual([row['provider'] for row in rows],
                         ['drivers/owner', 'kernel_device_modules-6.6/owner'])

    def test_traversal_and_canonical_duplicate_owners_are_rejected(self):
        self.table.write_text(
            '0x00000001\tshared\tdrivers/./owner\tEXPORT_SYMBOL\t\n'
            '0x00000002\tshared\tdrivers/owner\tEXPORT_SYMBOL\t\n')
        with self.assertRaisesRegex(ValueError, 'same owner repeats'):
            AUDIT.read_symbols(self.table)
        for provider in ('/absolute', '../owner', 'drivers/../owner',
                         'drivers//owner', 'drivers/owner/', 'drivers\\owner'):
            with self.subTest(provider=provider):
                self.table.write_text(
                    f'0x00000001\tshared\t{provider}\tEXPORT_SYMBOL\t\n')
                with self.assertRaises(ValueError):
                    AUDIT.read_symbols(self.table)


if __name__ == '__main__':
    unittest.main(verbosity=2)
