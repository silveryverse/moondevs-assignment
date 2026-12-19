import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import Mock, patch

import bot

SEED = (bot.ROOT / "seed.xml").read_bytes()
UPLOAD = (bot.ROOT / "upload.xml").read_bytes()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.send = Mock()

    def test_parse_and_seed(self):
        self.assertEqual(bot.parse_feed(UPLOAD, "demo")[0][1], "Lighting & shadows")
        with self.assertRaises(ValueError):
            bot.poll(self.db, "wrong", UPLOAD, self.send)
        bot.poll(self.db, "demo", SEED, self.send)
        self.send.assert_not_called()

    def test_feed_channel_prefix(self):
        channel = "UC" + "a" * 22
        for feed_id in (channel, channel[2:]):
            with self.subTest(feed_id=feed_id):
                xml = SEED.replace(b">demo<", f">{feed_id}<".encode())
                self.assertEqual(len(bot.parse_feed(xml, channel)), 1)

    def test_reject_other_channel_and_keep_strict_entry_check(self):
        channel = "UC" + "a" * 22
        for wrong in ("b" * 22, "UC" + "b" * 22):
            with self.assertRaises(ValueError):
                bot.parse_feed(SEED.replace(b">demo<", f">{wrong}<".encode()), channel)
        xml = SEED.replace(b">demo<", f">{channel[2:]}<".encode())
        entry = f"<entry><yt:channelId>{channel[2:]}</yt:channelId>"
        with self.assertRaisesRegex(ValueError, "Wrong channel"):
            bot.parse_feed(xml.replace(b"<entry>", entry.encode()), channel)

    def test_duplicate_edit_restart(self):
        repeated = UPLOAD.replace(b"</feed>", UPLOAD[UPLOAD.index(b"<entry>"):])
        with tempfile.TemporaryDirectory() as folder:
            for xml in (SEED, repeated, UPLOAD):
                with closing(sqlite3.connect(folder + "/test.sqlite3")) as db:
                    bot.poll(db, "demo", xml, self.send)
        self.send.assert_called_once_with(
            "Lighting & shadows\nhttps://www.youtube.com/watch?v=demoNew0002")

    def test_oldest_first(self):
        empty = SEED[:SEED.index(b"<entry>")] + b"</feed>"
        bot.poll(self.db, "demo", empty, self.send)
        bot.poll(self.db, "demo", UPLOAD, self.send)
        self.assertEqual(len(self.send.call_args_list), 2)
        self.assertIn("demoOld0001", self.send.call_args_list[0].args[0])

    @patch("bot.request")
    def test_unconfirmed_stays_pending(self, request):
        bot.poll(self.db, "demo", SEED, self.send)
        request.side_effect = [TimeoutError(), b'{}', b'{"id":"123"}']

        def send(msg):
            bot.deliver("/fake", msg)

        with self.assertRaises(TimeoutError):
            bot.poll(self.db, "demo", UPLOAD, send)
        with self.assertRaises(ValueError):
            bot.poll(self.db, "demo", SEED, send)
        bot.poll(self.db, "demo", SEED, send)
        bot.poll(self.db, "demo", UPLOAD, send)
        self.assertEqual(request.call_count, 3)
        self.assertEqual(request.call_args.args[1], "/fake?wait=true")
        self.assertEqual(request.call_args.args[2]["allowed_mentions"], {"parse": []})

    @patch("bot.http.HTTPSConnection")
    def test_http_errors(self, connection):
        response = connection.return_value.getresponse.return_value
        response.getheader.return_value = None
        response.read.return_value = b'{"retry_after":72.5}'
        for status, delay in [(429, 72.5), (503, 30)]:
            response.status = status
            with self.assertRaises(bot.RetryLater) as result:
                bot.deliver("/fake", "message")
            self.assertEqual(result.exception.delay, delay)
        response.status = 403
        with self.assertRaises(SystemExit):
            bot.deliver("/fake", "message")
