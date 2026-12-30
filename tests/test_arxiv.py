from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from talent import arxiv
from talent.contracts import Problem

FEED=b"""<feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/2612.00001v1</id><title>Demo paper</title>
<author><name>Demo Name</name></author><published>2026-12-12T01:01:01Z</published>
<summary>Testing</summary></entry>
<entry><id>https://example.invalid/abs/2612.00001</id><title>Untrusted link</title></entry></feed>"""

class TestArchive(TestCase):
    def test_feed(self):
        rows=arxiv.parse(FEED)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['authors'],['Demo Name'])
        self.assertEqual(rows[0]['url'],'https://arxiv.org/abs/2612.00001v1')
        self.assertRaises(Problem,arxiv.parse,b'<!DOCTYPE a><feed/>')
        self.assertRaises(Problem,arxiv.parse,b'not xml')

    def test_query(self):
        u=urlsplit(arxiv.endpoint('KV cache AND inference','7'))
        self.assertEqual(u.hostname,'export.arxiv.org')
        q=parse_qs(u.query)['search_query'][0]
        self.assertIn('all:KV AND all:cache AND all:inference AND submittedDate:[',q)

    @patch('talent.arxiv._next_request',0)
    @patch('talent.arxiv.request',return_value=FEED)
    def test_cooldown(self,fetch):
        tool=arxiv.Arxiv()
        self.assertEqual(len(tool.search('testing',{'period':'all'})),1)
        self.assertRaises(Problem,tool.search,'testing',{'period':'all'})
        fetch.assert_called_once()
        self.assertFalse(fetch.call_args.kwargs)
