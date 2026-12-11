import csv
from datetime import datetime
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('collector', Path(__file__).resolve().parents[1] / 'collect.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class Response:
    def __init__(self, data=None, text='', status=200):
        self.data, self.text, self.status_code = data, text, status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise c.requests.HTTPError(str(self.status_code))


class Tests(unittest.TestCase):
    def test_store_deduplicates_and_preserves_first_observation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'out.csv'
            store = c.Store(path)
            self.assertTrue(store.add(c.row('playstore', '1', review_text='email me a@b.com or 9876543210')))
            store.save()
            store = c.Store(path)
            self.assertFalse(store.add(c.row('playstore', '1', review_text='changed')))
            self.assertTrue(store.add(c.row('appstore', '1', review_text='same id, different source')))
            store.save()
            with path.open(newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, c.FIELDS)
                rows = list(reader)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]['review_text'], 'email me [email] or [phone]')
            self.assertTrue(rows[0]['collected_date'])

    def test_complaint_removes_custom_fields_and_publisher(self):
        soup = c.BeautifulSoup('<div itemprop="reviewBody"><table class="custom-fields"><tr><td>Address: secret</td></tr></table>Actual<br>complaint<div itemprop="publisher">publisher</div></div>', 'html.parser')
        self.assertEqual(c.complaint_body(soup), 'Actual\ncomplaint')

    def test_apple_handles_single_entry(self):
        data = {'feed': {'entry': {'id': {'label': '123'}, 'im:rating': {'label': '4'}, 'content': {'label': 'fine'}, 'updated': {'label': '2025-01-01'}}}}
        http = SimpleNamespace(get=lambda *a, **k: Response(data))
        rows = list(c.appstore(SimpleNamespace(apple_pages=1, apple_limit=500), http))
        self.assertEqual(rows[0]['review_id'], '123')
        self.assertEqual(rows[0]['rating'], '4')
        self.assertNotIn('/reviews/id', rows[0]['source_url'])

    def test_youtube_pagination_attribution_and_comment_id(self):
        calls = []
        class Http:
            def get(self, url, **kwargs):
                calls.append(kwargs)
                if url.endswith('/search'):
                    return Response({'items': [{'id': {'videoId': 'video'}, 'snippet': {'title': 'Video'}}]})
                token = kwargs['params'].get('pageToken')
                comment = {'id': 'comment2' if token else 'comment1', 'snippet': {'textDisplay': '@someone great', 'publishedAt': '2025-01-01'}}
                return Response({'items': [{'id': 'thread-id', 'snippet': {'topLevelComment': comment}}], **({} if token else {'nextPageToken': 'next'})})
        args = SimpleNamespace(youtube_query=['urban'], youtube_videos=1, youtube_pages=2, youtube_limit=3800)
        with patch.dict(os.environ, {'YOUTUBE_API_KEY': 'test'}):
            rows = list(c.youtube(args, Http()))
        self.assertEqual([x['review_id'] for x in rows], ['comment1', 'comment2'])
        self.assertEqual(rows[0]['review_text'], '@[user] great')
        self.assertEqual(rows[0]['collection_query'], 'urban')
        self.assertEqual(calls[-1]['params']['pageToken'], 'next')
        self.assertNotIn('test', str(calls[-1]['params']))

    def test_appstore_limit_is_enforced_within_a_page(self):
        entry = {'id': {'label': '123'}, 'im:rating': {'label': '4'}}
        http = SimpleNamespace(get=lambda *a, **k: Response({'feed': {'entry': [entry] * 501}}))
        self.assertEqual(len(list(c.appstore(SimpleNamespace(apple_pages=1, apple_limit=500), http))), 500)

    def test_play_limit_with_continuation_token_batch_size(self):
        # The scraper's continuation token can force the original batch size.
        def reviews(*args, **kwargs):
            return ([{'reviewId': str(i), 'at': datetime(2025, 1, 1)} for i in range(200)], 'token')
        with patch('google_play_scraper.reviews', reviews):
            rows = list(c.playstore(SimpleNamespace(play_limit=500), None))
        self.assertEqual(len(rows), 500)

    def test_youtube_limit_applies_across_videos_and_queries(self):
        calls = []
        class Http:
            def get(self, url, **kwargs):
                calls.append((url, kwargs))
                if url.endswith('/search'):
                    return Response({'items': [
                        {'id': {'videoId': 'video1'}, 'snippet': {'title': 'One'}},
                        {'id': {'videoId': 'video2'}, 'snippet': {'title': 'Two'}}]})
                video = kwargs['params']['videoId']
                comments = [{'snippet': {'topLevelComment': {'id': video + str(i), 'snippet': {'textDisplay': 'text'}}}}
                            for i in range(3)]
                return Response({'items': comments})
        args = SimpleNamespace(youtube_query=['first', 'second'], youtube_videos=2, youtube_pages=1, youtube_limit=4)
        with patch.dict(os.environ, {'YOUTUBE_API_KEY': 'test'}):
            rows = list(c.youtube(args, Http()))
        self.assertEqual(len(rows), 4)
        self.assertEqual([r['review_id'] for r in rows], ['video10', 'video11', 'video12', 'video20'])
        self.assertEqual(len(calls), 3)  # one search, two videos, no second search
        self.assertEqual(calls[-1][1]['params']['maxResults'], 1)

    def test_default_limits(self):
        seen = []
        def collector(args, http):
            seen.append((args.play_limit, args.apple_limit, args.complaint_limit, args.youtube_limit))
            return iter(())
        with tempfile.TemporaryDirectory() as d, patch.object(c, 'playstore', collector):
            self.assertEqual(c.main(['--sources', 'playstore', '--output', str(Path(d) / 'out.csv')]), 0)
        self.assertEqual(seen, [(500, 500, 200, 3800)])

    def test_partial_failure_persists_and_returns_failure(self):
        def broken(args, http):
            yield c.row('playstore', 'one', review_text='saved')
            raise RuntimeError('failed')
        with tempfile.TemporaryDirectory() as d, patch.object(c, 'playstore', broken):
            path = Path(d) / 'out.csv'
            self.assertEqual(c.main(['--sources', 'playstore', '--output', str(path)]), 1)
            self.assertEqual(c.Store(path).rows[0]['review_text'], 'saved')


if __name__ == '__main__':
    unittest.main()
