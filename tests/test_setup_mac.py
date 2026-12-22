"""Offline checks for first-time setup. Never start any service or contact a phone."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import setup_mac as setup


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "submission"
        self.repo.mkdir()

    def test_existing_lab_or_secrets_are_never_replaced(self):
        setup.check_layout(self.repo)
        for name in ("lab", "private", "src/sonic-ios-wda", "artifacts/caddy"):
            with self.subTest(name=name):
                item = self.root / name
                item.mkdir(parents=True)
                with self.assertRaisesRegex(ValueError, "overwrite"):
                    setup.check_layout(self.repo)
                self.assertTrue(item.is_dir())
                item.rmdir()

    def test_reject_wrong_root_and_dangling_links(self):
        with self.assertRaisesRegex(ValueError, "submission"):
            setup.check_layout(self.root / "demo")
        (self.root / "src").symlink_to(self.root / "missing")
        with self.assertRaisesRegex(ValueError, "overwrite"):
            setup.check_layout(self.repo)

    def test_cache_requires_verified_bytes_even_without_network(self):
        item = self.root / "web.tgz"
        item.write_bytes(b"archive")
        with patch.object(setup.sp, "run") as run:
            for h in (hashlib.sha256, hashlib.sha512):
                self.assertEqual(setup.fetch(item, h(b"archive").hexdigest()), item)
            with self.assertRaisesRegex(ValueError, "Checksum"):
                setup.fetch(item, "0" * 64)
            self.assertEqual(item.read_bytes(), b"archive")
            run.assert_not_called()

    def test_failed_download_never_becomes_a_cached_package(self):
        item = self.root / "agent.zip"
        def partial(cmd, **kwargs):
            Path(cmd[cmd.index("--output") + 1]).write_bytes(b"incomplete")
        with patch.object(setup.sp, "run", side_effect=partial):
            with self.assertRaisesRegex(ValueError, "Checksum"):
                setup.fetch(item, "0" * 64, url="https://example.invalid/agent.zip")
        self.assertFalse(item.exists())

    def test_cpu_specific_packages_have_separate_cache_keys(self):
        def names(arch):
            with patch.object(setup, "fetch", side_effect=lambda path, *a, **kw: path):
                return setup.downloads(self.root, arch)
        intel, arm = names("x86_64"), names("arm64")
        for name in ("agent", "mysql", "caddy"):
            self.assertNotEqual(intel[name], arm[name])
        self.assertEqual(intel["wda"], arm["wda"])
        for name in setup.LAYERS:
            self.assertEqual(intel[name], arm[name])

    def test_busy_port_fails_before_launch(self):
        with patch.object(setup.socket, "socket") as sock:
            sock.return_value.__enter__.return_value.bind.side_effect = OSError()
            with self.assertRaisesRegex(RuntimeError, str(setup.PORTS[0])):
                setup.check_ports()
