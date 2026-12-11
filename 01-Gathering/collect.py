#!/usr/bin/env python3
"""Collect public Urban Company feedback into one incrementally updated CSV."""
import argparse
import csv
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter, Retry

ROOT = Path(__file__).resolve().parent
FIELDS = ['review_id', 'source', 'source_url', 'published_date', 'collected_date', 'rating', 'title', 'review_text', 'context', 'collection_query', 'sampling_bucket']
PLAY_ID = 'com.urbanclap.urbanclap'
APPLE_ID = '1032480595'
CC_LISTING = 'https://www.consumercomplaints.in/urban-company-b115885'
QUERIES = ['urban company cleaning review', 'urban company bathroom cleaning', 'urban company kitchen cleaning',
           'urban company full home cleaning', 'urban company sofa cleaning', 'urban company deep cleaning',
           'urban company salon at home review', 'urban company ac service review', 'urban company plumber electrician',
           'urban company honest review']
UA = 'UrbanCompanyResearchCollector/1.0'
PII = [(re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+'), '[email]'),
       (re.compile(r'(?:\+?91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b'), '[phone]')]


def scrub(value):
    value = str(value or '')
    for pattern, replacement in PII:
        value = pattern.sub(replacement, value)
    return value.strip()


def row(source, review_id, **values):
    data = dict.fromkeys(FIELDS, '')
    data.update(source=source, review_id=str(review_id), collected_date=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    data.update(values)
    for field in ('title', 'review_text', 'context'):
        data[field] = scrub(data[field])
    return data


class Store:
    def __init__(self, path):
        self.path = path
        self.rows = []
        self.seen = set()
        if path.exists():
            with path.open(encoding='utf-8-sig', newline='') as f:
                reader = csv.DictReader(f)
                if reader.fieldnames != FIELDS:
                    raise ValueError(f'{path}: CSV header does not match the required schema')
                for item in reader:
                    key = (item['source'], item['review_id'])
                    if not all(key) or key in self.seen:
                        raise ValueError(f'{path}: empty or duplicate source/review_id')
                    self.seen.add(key)
                    self.rows.append(item)

    def add(self, item):
        key = (item['source'], item['review_id'])
        if not all(key):
            raise ValueError('source and review_id are required')
        if key in self.seen:
            return False
        self.seen.add(key)
        self.rows.append(item)
        return True

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='', dir=self.path.parent, delete=False) as f:
                name = f.name
                writer = csv.DictWriter(f, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(self.rows)
            os.replace(name, self.path)
        finally:
            if name and os.path.exists(name):
                os.unlink(name)


def session():
    s = requests.Session()
    s.headers['User-Agent'] = UA
    s.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])))
    return s


def get(http, url, **kwargs):
    response = http.get(url, timeout=30, **kwargs)
    response.raise_for_status()
    return response


def playstore(args, http):
    from google_play_scraper import Sort, reviews
    token, count = None, 0
    while count < args.play_limit:
        batch, token = reviews(PLAY_ID, lang='en', country='in', sort=Sort.NEWEST,
                               count=min(200, args.play_limit - count), continuation_token=token)
        for item in batch:
            yield row('playstore', item['reviewId'], source_url=f"https://play.google.com/store/apps/details?id={PLAY_ID}&reviewId={item['reviewId']}",
                      published_date=item['at'].isoformat(), rating=item.get('score', ''), review_text=item.get('content'),
                      context='India; English; Urban Company Android app', collection_query=PLAY_ID, sampling_bucket='newest')
            count += 1
            if count >= args.play_limit:
                return
        if not batch or token is None:
            break


def appstore(args, http):
    count = 0
    for page in range(1, args.apple_pages + 1):
        url = f'https://itunes.apple.com/in/rss/customerreviews/page={page}/id={APPLE_ID}/sortby=mostrecent/json'
        feed = get(http, url).json()['feed']
        entries = feed.get('entry', [])
        if isinstance(entries, dict):
            entries = [entries]
        if not entries:
            break
        for item in entries:
            if 'im:rating' not in item:
                continue
            yield row('appstore', item['id']['label'], source_url=f'https://apps.apple.com/in/app/id{APPLE_ID}',
                      published_date=item.get('updated', {}).get('label', ''), rating=item['im:rating']['label'],
                      title=item.get('title', {}).get('label', ''), review_text=item.get('content', {}).get('label', ''),
                      context='India; Urban Company iOS app', collection_query=APPLE_ID, sampling_bucket='newest')
            count += 1
            if count >= args.apple_limit:
                return


def complaint_body(soup):
    body = soup.select_one('[itemprop="reviewBody"]')
    if body is None:
        raise ValueError('missing complaint reviewBody')
    for node in body.select('table.custom-fields, [itemprop="publisher"], script, style'):
        node.decompose()
    return body.get_text('\n', strip=True)


def consumercomplaints(args, http):
    robots = RobotFileParser()
    robots.parse(get(http, 'https://www.consumercomplaints.in/robots.txt').text.splitlines())
    if not robots.can_fetch(UA, CC_LISTING):
        raise RuntimeError('ConsumerComplaints robots.txt disallows the listing')
    seen = set()
    collected = 0
    for page in range(1, args.complaint_pages + 1):
        listing = CC_LISTING + (f'/page/{page}' if page > 1 else '')
        if not robots.can_fetch(UA, listing):
            raise RuntimeError(f'ConsumerComplaints robots.txt disallows listing page {page}')
        if page > 1:
            time.sleep(args.complaint_delay)
        soup = BeautifulSoup(get(http, listing).text, 'html.parser')
        links = []
        for a in soup.select('a[href]'):
            path = a['href']
            match = re.fullmatch(r'/urban-company[^?#]*-c(\d+)', path)
            if match and match[1] not in seen:
                seen.add(match[1])
                links.append((path, match[1]))
        if not links:
            # A changed listing must not silently look like a successful run.
            raise RuntimeError(f'no complaint links found on listing page {page}; site layout may have changed')
        for path, cid in links:
            url = urljoin(CC_LISTING, path)
            if not robots.can_fetch(UA, url):
                print(f'consumercomplaints: robots.txt disallows complaint {cid}; skipped', file=sys.stderr)
                continue
            time.sleep(args.complaint_delay)
            try:
                page_soup = BeautifulSoup(get(http, url).text, 'html.parser')
                headline = page_soup.select_one('[itemprop="headline"]')
                date = page_soup.select_one('[itemprop="datePublished"]')
                yield row('consumercomplaints', cid, source_url=url,
                          published_date=date.get('content', '') if date else '',
                          title=headline.get('content', '') if headline else '', review_text=complaint_body(page_soup),
                          context='Urban Company complaint listing; may include service partners',
                          collection_query=CC_LISTING, sampling_bucket='listing_newest')
                collected += 1
                if collected >= args.complaint_limit:
                    return
            except (requests.RequestException, ValueError) as exc:
                print(f'consumercomplaints: failed complaint {cid}: {exc}', file=sys.stderr)
                raise


def youtube(args, http):
    key = os.environ.get('YOUTUBE_API_KEY') or os.environ.get('YOUTUBE')
    if not key:
        raise RuntimeError('set YOUTUBE_API_KEY or YOUTUBE to collect YouTube comments')
    headers = {'X-Goog-Api-Key': key}
    videos = set()
    count = 0
    for query in args.youtube_query or QUERIES:
        payload = get(http, 'https://www.googleapis.com/youtube/v3/search', headers=headers,
                      params={'part': 'snippet', 'q': query, 'type': 'video', 'regionCode': 'IN',
                              'maxResults': args.youtube_videos}).json()
        for video in payload.get('items', []):
            vid = video['id']['videoId']
            if vid in videos:
                continue
            videos.add(vid)
            title = video['snippet']['title']
            token = None
            for _ in range(args.youtube_pages):
                params = {'part': 'snippet', 'videoId': vid, 'order': 'time',
                          'maxResults': min(100, args.youtube_limit - count), 'textFormat': 'plainText'}
                if token:
                    params['pageToken'] = token
                response = http.get('https://www.googleapis.com/youtube/v3/commentThreads', headers=headers, params=params, timeout=30)
                if response.status_code in (400, 403, 404):
                    try:
                        reasons = {e.get('reason') for e in response.json().get('error', {}).get('errors', [])}
                    except ValueError:
                        reasons = set()
                    if reasons & {'commentsDisabled', 'videoNotFound'}:
                        print(f'youtube: comments unavailable for video {vid}', file=sys.stderr)
                        break
                response.raise_for_status()
                data = response.json()
                for thread in data.get('items', []):
                    comment = thread['snippet']['topLevelComment']
                    cid, snippet = comment['id'], comment['snippet']
                    text = re.sub(r'@[\w.-]+', '@[user]', snippet.get('textDisplay', ''))
                    yield row('youtube', cid, source_url=f'https://www.youtube.com/watch?v={vid}&lc={cid}',
                              published_date=snippet.get('publishedAt', ''), review_text=text,
                              context=f'Video: {title}', collection_query=query, sampling_bucket='search_top_videos_newest_comments')
                    count += 1
                    if count >= args.youtube_limit:
                        return
                token = data.get('nextPageToken')
                if not token:
                    break


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError('must be at least 1')
    return n


def nonnegative_float(value):
    n = float(value)
    if not 0 <= n < float('inf'):
        raise argparse.ArgumentTypeError('must be a finite non-negative number')
    return n


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', nargs='+', choices=['playstore', 'appstore', 'consumercomplaints', 'youtube'],
                        default=['playstore', 'appstore', 'consumercomplaints', 'youtube'])
    parser.add_argument('--output', type=Path, default=ROOT / 'data' / 'reviews.csv')
    parser.add_argument('--play-limit', type=positive, default=500, help='maximum Play Store reviews per run')
    parser.add_argument('--apple-pages', type=positive, choices=range(1, 11), default=10, metavar='1-10')
    parser.add_argument('--apple-limit', type=positive, default=500, help='maximum App Store reviews per run')
    parser.add_argument('--complaint-pages', type=positive, default=10)
    parser.add_argument('--complaint-limit', type=positive, default=200, help='maximum complaint pages to collect')
    parser.add_argument('--complaint-delay', type=nonnegative_float, default=1.5, help='seconds between complaint-site page requests')
    parser.add_argument('--youtube-query', action='append', help='search phrase; repeat to replace defaults')
    parser.add_argument('--youtube-limit', type=positive, default=3800, help='maximum YouTube comments per run across all videos and queries')
    parser.add_argument('--youtube-videos', type=positive, choices=range(1, 51), default=15, metavar='1-50')
    parser.add_argument('--youtube-pages', type=positive, default=5, help='comment pages per video')
    args = parser.parse_args(argv)
    try:
        store = Store(args.output)
    except (OSError, ValueError, csv.Error) as exc:
        print(f'Cannot read output: {exc}', file=sys.stderr)
        return 1
    http = session()
    failed = False
    for source in dict.fromkeys(args.sources):
        added = 0
        try:
            for item in globals()[source](args, http):
                added += store.add(item)
            print(f'{source}: added {added} rows')
        except Exception as exc:
            failed = True
            print(f'{source}: FAILED after {added} new rows: {type(exc).__name__}: {exc}', file=sys.stderr)
        try:
            store.save()
        except OSError as exc:
            print(f'Cannot save output: {exc}', file=sys.stderr)
            return 1
    print(f'{args.output}: {len(store.rows)} total rows')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
