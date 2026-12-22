"""Fixture tests are offline. Never connect to a phone or load signing material."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import prepare_assets as assets


class AssetPreparation(unittest.TestCase):
    def test_preview_requires_matching_media_controls(self):
        import gallery
        ui=Mock()
        ui.shot.return_value=Image.new('RGB',(480,880))
        with patch.object(gallery,'is_chart',return_value=True):
            ui.p.find.return_value=[]
            gallery.verify_preview(ui,'photo')
            with self.assertRaises(RuntimeError):gallery.verify_preview(ui,'video')
            ui.p.find.return_value=[{}]
            gallery.verify_preview(ui,'video')
            with self.assertRaises(RuntimeError):gallery.verify_preview(ui,'photo')
            ui.p.find.return_value=[{},{}]
            with self.assertRaises(RuntimeError):gallery.verify_preview(ui,'video')
            ui.p.click.assert_not_called()

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.folder = self.work / 'sample'
        shutil.copytree(assets.ASSETS, self.folder)

    def test_select_known_chart(self):
        with Image.open(self.folder / 'wx-lab.jpg') as image:
            self.assertTrue(assets.is_chart(image))
            thumb = ImageOps.fit(image, (85, 85))
            self.assertTrue(assets.is_chart(thumb))
            self.assertFalse(assets.is_chart(ImageOps.mirror(thumb)))
            self.assertFalse(assets.is_chart(Image.new('RGB', (84, 84), 'white')))
            self.assertFalse(assets.is_chart(None))

    def test_video_chart(self):
        import av
        with av.open(str(self.folder / 'wx-lab.mp4')) as video:
            self.assertEqual(len(video.streams.audio), 0)
            self.assertAlmostEqual(video.duration / 1e6, 3.0, places=1)
            frames = list(video.decode(video=0))
            self.assertEqual(len(frames), 60)
            for i in [0, 29, 59]:
                self.assertTrue(assets.is_chart(ImageOps.fit(frames[i].to_image(), (94, 94))))

    def test_stage_only_fixed_files(self):
        (self.folder / 'private.txt').write_text('must not ship')
        self.assertTrue(assets.stage_project(self.work, self.folder).is_dir())
        self.assertEqual({p.name for p in (self.work / 'fixtures').iterdir()},
                         set(assets.FILES) | {'manifest.json'})

    def test_fail_tampered(self):
        (self.folder / 'wx-lab.mp4').write_bytes(b'changed')
        with self.assertRaises(RuntimeError):
            assets.stage_project(self.work, self.folder)

    def test_fail_link(self):
        photo = self.folder / 'wx-lab.jpg'
        photo.unlink()
        photo.symlink_to(assets.ASSETS / photo.name)
        with self.assertRaises(RuntimeError):
            assets.validate_assets(self.folder)

    def test_stale_receipt_or_wrong_file(self):
        receipt = self.work / 'receipt.json'
        file = self.work / 'wx-lab.txt'
        receipt.write_text('{}')
        file.write_text('other')
        with self.assertRaises(RuntimeError):
            assets.verify_receipt(receipt, file, self.folder)
        receipt.write_text(json.dumps(assets.validate_assets(self.folder)))
        with self.assertRaises(RuntimeError):
            assets.verify_receipt(receipt, file, self.folder)
        shutil.copyfile(self.folder / file.name, file)
        self.assertEqual(assets.verify_receipt(receipt, file, self.folder),
                         assets.validate_assets(self.folder))
