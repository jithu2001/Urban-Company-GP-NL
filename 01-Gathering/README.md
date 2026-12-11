# Urban Company feedback gathering

Collect public Urban Company feedback from Google Play, the Indian App Store, ConsumerComplaints.in, and top-level YouTube comments into a single CSV. This is independent of `discovery-engine`; it reuses that engine's app IDs, complaint listing and default YouTube queries. It does not read or modify its database.

## Setup and run

```bash
cd 01-Gathering
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export YOUTUBE_API_KEY='your YouTube Data API v3 key'
.venv/bin/python collect.py
```

Enable YouTube Data API v3 for the key in Google Cloud. `YOUTUBE` is also accepted for compatibility with the discovery engine. Set the variable in the environment; this script does not automatically load `discovery-engine/.env`. The key is sent in a request header, not embedded in URLs or the output. YouTube searches consume quota: the defaults use up to 10 searches and 15 videos per query, with up to 5 pages of 100 comments per video, stopping when the overall comment limit is reached. Search requests cost substantially more quota than comment requests.

To collect without a key, select the other sources explicitly:

```bash
.venv/bin/python collect.py --sources playstore appstore consumercomplaints
```

A small run:

```bash
.venv/bin/python collect.py --sources playstore appstore consumercomplaints \
  --play-limit 20 --apple-pages 1 --complaint-pages 1 --complaint-limit 5
.venv/bin/python collect.py --sources youtube --youtube-query 'urban company cleaning review' \
  --youtube-videos 2 --youtube-pages 1
```

Run `.venv/bin/python collect.py --help` for all options. Use `--output /path/to/file.csv` to choose another file; the default is `01-Gathering/data/reviews.csv`. Set `--youtube-query` repeatedly to replace the default phrases. The default limits per run are 500 Play Store reviews, 500 App Store reviews, 200 complaints, and 3,800 YouTube comments: up to 5,000 items in total. Change them with `--play-limit`, `--apple-limit`, `--complaint-limit`, and `--youtube-limit` respectively. Other bounds still apply: the App Store feed has at most 10 pages, complaints use up to 10 listing pages, and YouTube uses up to 15 videos per query and 5 comment pages per video. A 1.5-second delay applies between ConsumerComplaints listing/detail page requests; the script checks its robots.txt before fetching pages.

Re-running merges new observations by `(source, review_id)` and retains the first stored row, including its original `collected_date`, query and bucket. Changes or deletions at the source are not reflected. Limits apply to items fetched on each run, including existing ones; they do not cap the accumulated CSV. Availability, errors and duplicates can reduce the number of new rows. Runs revisit the newest window and are not an automatic historical backfill. For more history raise the limits where the source permits it. YouTube queries are processed in order, so reaching the limit can leave later queries unsearched; repeated or overlapping queries use the first query that found a video/comment. Existing output must have the exact header below and unique, nonempty `(source, review_id)` pairs. The CSV is replaced atomically after each source, including after a source fails; rows already collected during that source are preserved. Failed sources are reported, later sources still run, and the process exits nonzero if any source failed (including a missing YouTube key).

## CSV fields

```text
review_id,source,source_url,published_date,collected_date,rating,title,review_text,context,collection_query,sampling_bucket
```

- `review_id`: source-provided ID; uniqueness is scoped to `source`.
- `source`: `playstore`, `appstore`, `consumercomplaints`, or `youtube`.
- `source_url`: direct complaint or YouTube comment link, Play review link, or App Store app page (the Apple feed does not provide a direct review permalink).
- `published_date`: source-supplied timestamp as returned, when available. Google Play returns a timestamp without timezone; no timezone is inferred. `collected_date` is the first collection timestamp in UTC ISO 8601.
- `rating`, `title`, `review_text`: the source's values when available; missing values are empty. Ratings are out of five when present. YouTube comments and complaint pages have no assigned rating in this pipeline.
- `context`: app/store context, complaint-listing context, or YouTube video title. It is not an inference about the author or their experience.
- `collection_query`: app ID, listing URL, or the YouTube search phrase that first found the video.
- `sampling_bucket`: collection method: `newest`, `listing_newest`, or `search_top_videos_newest_comments`.

These are convenience samples, not a representative or exhaustive customer survey. App Store RSS exposes a limited recent window; Play and Apple are set to India, with Play English. YouTube includes only top-level comments on search results, including comments from viewers without first-hand experience. ConsumerComplaints may include service-provider complaints. All sources may include out-of-scope topics and duplicate narratives across platforms. Text may contain sensitive personal details: emails and common Indian phone number patterns are masked, YouTube handles are masked, and complaint custom-field tables (which can contain addresses) are removed. This is not comprehensive de-identification; inspect before sharing. Authors are not collected.

## Check

```bash
.venv/bin/python -m unittest discover -s tests -v
node tests/test_reddit_console.js
```

## Reddit thread: export loaded comments in Chrome

1. Open [the Urban Company thread in r/india](https://www.reddit.com/r/india/comments/yekdqy/is_urban_company_really_that_good/) in Chrome.
2. Wait for comments to load, scroll down, and manually expand any **More replies** or collapsed threads you want. Only currently loaded comments can be exported; the export is not guaranteed to contain the full thread.
3. Open DevTools with `Ctrl+Shift+J` (or `Cmd+Option+J` on macOS), select **Console**, and paste the complete contents of `reddit_console.js`. Press Enter. If Chrome blocks pasting, follow its on-screen instructions to allow it.
4. Chrome downloads `reddit_yekdqy_comments.csv` to its Downloads folder. It uses the same header as `data/reviews.csv`, but is a separate file; it is not merged automatically. Re-running downloads another snapshot and does not deduplicate across files.

The script reads the visible page's loaded comment elements and makes no API requests. It includes available replies, skips deleted/removed or unreadable bodies and duplicate IDs, and does not export author names. The sampling bucket is `thread_loaded_comments`, and rating and title are blank. User mentions, common Indian phone numbers and email addresses in comment text are masked; this is not comprehensive de-identification. Some publication dates can be blank if Reddit does not expose them. Reddit's page structure may change, so check the console's exported and skipped counts.
