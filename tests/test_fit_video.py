"""Use only synthetic video and audio in private temporary folders."""
from contextlib import ExitStack, redirect_stdout
from decimal import Decimal
from io import StringIO
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import fit_video as fit


class Video(unittest.TestCase):
    def setUp(self):
        context = ExitStack()
        self.addCleanup(context.close)
        self.tmp = Path(context.enter_context(tempfile.TemporaryDirectory())).resolve()
        context.enter_context(redirect_stdout(StringIO()))

    def test_pace(self):
        for seconds, factor in [('299', '1'), ('299.001', '1.25'), ('373.75', '1.25'),
                                ('374', '1.5'), ('448.5', '1.5'), ('448.51', '1.501'),
                                ('600', '2.007'), ('900', '3.011')]:
            with self.subTest(seconds=seconds):
                speed = fit.playback_speed(seconds)
                self.assertEqual(speed, Decimal(factor))
                self.assertLessEqual(Decimal(seconds) / speed, 299)
        for invalid in [0, -1, 'NaN', 'Infinity']:
            with self.assertRaises(ValueError):
                fit.playback_speed(invalid)

    def test_only_latest_finalized_file(self):
        for i in range(3):
            folder = self.tmp / str(i)
            folder.mkdir()
            path = folder / 'original.mov'
            path.write_bytes(b'video' if i < 2 else b'')
            os.utime(path, (i + 1, i + 1))
        (folder / 'recording.partial.mov').write_bytes(b'partial')
        self.assertEqual(fit.source_file('', self.tmp), self.tmp / '1' / 'original.mov')

    def test_terminal_drop(self):
        path = self.tmp / '录制 (1).MOV'
        path.touch()
        for argument in [str(path), shlex.quote(str(path)), str(path).replace(' ', '\\ ')]:
            self.assertEqual(fit.source_file(argument, self.tmp), path)
        for invalid in ['', 'https://example.com/abc.mov', f'{path} {path}']:
            with self.assertRaises(ValueError):
                fit.source_file(invalid, self.tmp)

    def test_verification_rejects_long_or_unmuted_output(self):
        video = dict(codec_type='video', codec_name='h264', duration='298', pix_fmt='yuv420p')
        for seconds, tracks in [('300.01', [video]), ('298', [video, dict(codec_type='audio')])]:
            data = dict(format=dict(duration=seconds), streams=tracks)
            with patch.object(fit.subprocess, 'run') as command, self.assertRaises(ValueError):
                command.return_value.stdout = json.dumps(data)
                fit.inspect('probe', self.tmp / 'result.mp4', exported=True)

    def test_synthetic_short_and_long_exports(self):
        with ExitStack() as context:
            try:
                encoder, probe = context.enter_context(fit.binaries())
            except RuntimeError as err:
                self.skipTest(str(err))
            for duration, speed in ((2, '1'), (320, '1.25'), (400, '1.5'), (500, '1.673')):
                with self.subTest(seconds=duration):
                    source = self.tmp / f'测试 {duration}.mov'
                    args = [encoder, '-loglevel', 'error', '-f', 'lavfi', '-i',
                            f'testsrc2=size=128x72:duration={duration}:rate=1']
                    if duration == 2:
                        args += ['-f', 'lavfi', '-i', 'sine=duration=2', '-c:a', 'aac']
                    subprocess.run(args + ['-c:v', 'libx264', str(source)], check=True)
                    original = source.read_bytes()
                    result = fit.export(source, encoder, probe)
                    actual = fit.inspect(probe, result, exported=True)
                    self.assertLessEqual(actual, 300)
                    self.assertLess(abs(actual - Decimal(duration) / Decimal(speed)), Decimal('.15'))
                    self.assertIn(speed + 'x', result.name)
                    self.assertIn(speed + 'x', (result.parent / '播放说明.txt').read_text())
                    self.assertEqual(source.read_bytes(), original)
                    if duration==320:
                        full=fit.export(source,encoder,probe,full_length=True)
                        self.assertEqual(fit.inspect(probe,full,exported=True,full_length=True),Decimal('320'))
                        self.assertNotEqual(full,result)
                        with self.assertRaises(ValueError):fit.inspect(probe,full,exported=True)
                        self.assertEqual(source.read_bytes(),original)
                    if duration == 2:
                        repeat = fit.export(source, encoder, probe)
                        self.assertNotEqual(repeat, result)
                        self.assertTrue(result.exists() and repeat.exists())
