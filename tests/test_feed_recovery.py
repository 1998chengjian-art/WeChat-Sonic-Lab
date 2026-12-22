"""Local in-memory MJPEG relay tests. No devices or UI actions."""
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from video_feed import Stream


def chunk(byte):
    data=b'\xff\xd8'+byte*300
    return b'Content-Length: 302\r\n\r\n'+data+b'\r\n'


class FeedTest(unittest.TestCase):
    def feed(self):
        with patch('video_feed.threading.Thread'):
            return Stream(('old',9100))

    def test_publishes_only_one_complete_frame_at_a_time(self):
        f=self.feed()
        self.assertIsNone(f.read())
        with patch('video_feed.socket.create_connection') as create, \
             patch('video_feed.time.sleep',side_effect=lambda _:setattr(f,'stop',True)):
            stream=create.return_value.__enter__.return_value
            stream.makefile.return_value=BytesIO(chunk(b'a')+chunk(b'b')[:-22])
            f.pump()
        self.assertEqual(f.count,1)
        self.assertIsNone(f.read())
        f.stop=False
        self.assertEqual(f.read(),(1,b'\xff\xd8'+b'a'*300))
        with patch('video_feed.time.monotonic',return_value=f.last+2):
            self.assertIsNone(f.read())

    def test_replug_cannot_reuse_stale_address_if_resolution_fails(self):
        f=self.feed()
        f.resolve=Mock(side_effect=[RuntimeError('offline'),('bound',9100)])
        with patch('video_feed.socket.create_connection') as create, \
             patch('video_feed.time.sleep',side_effect=lambda _:setattr(f,'stop',f.count==1)):
            sock=create.return_value.__enter__.return_value
            sock.makefile.side_effect=[BytesIO(b''),BytesIO(chunk(b'x'))]
            f.pump()
            self.assertEqual([i.args[0] for i in create.call_args_list],[('old',9100),('bound',9100)])
        self.assertEqual(f.resolve.call_count,2)
        self.assertEqual(f.count,1)

    def test_close_wakes_blocking_socket(self):
        f=self.feed()
        f.socket=Mock()
        f.close()
        f.socket.shutdown.assert_called_once()
        f.thread.join.assert_called_once()
        self.assertTrue(f.stop)
