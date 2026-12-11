// Paste this entire file into Chrome DevTools Console on the specified Reddit post.
// First expand the replies you want to include; only loaded comments are exported.
(() => {
  const postId = 'yekdqy';
  const postUrl = 'https://www.reddit.com/r/india/comments/yekdqy/is_urban_company_really_that_good/';
  const postTitle = 'Is Urban Company really THAT good?';
  const fields = ['review_id', 'source', 'source_url', 'published_date', 'collected_date',
    'rating', 'title', 'review_text', 'context', 'collection_query', 'sampling_bucket'];

  if (!/(^|\.)reddit\.com$/i.test(location.hostname) ||
      !new RegExp(`/comments/${postId}(?:/|$)`, 'i').test(location.pathname)) {
    console.error(`Open ${postUrl} in this tab before running the script.`);
    return;
  }

  const clean = text => String(text || '')
    .replace(/[\w.+-]+@[\w-]+\.[\w.]+/g, '[email]')
    .replace(/(?:\+?91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b/g, '[phone]')
    .replace(/\b(?:\/?u\/)\w[\w-]*/gi, '[user]')
    .trim();
  const csvCell = value => `"${String(value ?? '').replace(/"/g, '""')}"`;
  const collected = new Date().toISOString();
  const comments = Array.from(document.querySelectorAll('shreddit-comment'));
  const seen = new Set();
  const rows = [];
  let skipped = 0;

  for (const comment of comments) {
    const rawId = comment.getAttribute('thingid') || comment.getAttribute('id') || '';
    const id = rawId.replace(/^t1_/, '');
    if (!/^[a-z0-9]+$/i.test(id) || seen.has(id)) {
      skipped++;
      continue;
    }
    // Only use a body belonging to this comment, not one of its nested replies.
    const bodies = Array.from(comment.querySelectorAll(
      '[slot="comment"], [id$="-comment-rtjson-content"], [id$="-post-rtjson-content"]'
    ));
    const body = bodies.find(node => node.closest('shreddit-comment') === comment);
    const text = clean(body ? (body.innerText || body.textContent) : '');
    if (!text || text === '[deleted]' || text === '[removed]') {
      skipped++;
      continue;
    }
    const timeNode = Array.from(comment.querySelectorAll('time[datetime], relative-time[datetime]'))
      .find(node => node.closest('shreddit-comment') === comment);
    const rawDate = comment.getAttribute('created-timestamp') || comment.getAttribute('created') ||
      (timeNode && timeNode.getAttribute('datetime')) || '';
    let published = '';
    if (rawDate) {
      const numeric = /^\d+(?:\.\d+)?$/.test(rawDate) ? Number(rawDate) : null;
      const date = new Date(numeric === null ? rawDate : numeric < 1e12 ? numeric * 1000 : numeric);
      if (!Number.isNaN(date.getTime())) published = date.toISOString();
    }
    seen.add(id);
    rows.push({
      review_id: id,
      source: 'reddit',
      source_url: `https://www.reddit.com/r/india/comments/${postId}/_/${id}/`,
      published_date: published,
      collected_date: collected,
      rating: '',
      title: '',
      review_text: text,
      context: postTitle,
      collection_query: postUrl,
      sampling_bucket: 'thread_loaded_comments'
    });
  }

  if (!rows.length) {
    console.error(`No readable comments found (${comments.length} comment elements inspected). ` +
      'Wait for comments to load, expand them, and try again; Reddit may also have changed its layout.');
    return;
  }

  const csv = [fields.join(','), ...rows.map(row => fields.map(field => csvCell(row[field])).join(','))].join('\r\n') + '\r\n';
  const blobUrl = URL.createObjectURL(new Blob([csv], {type: 'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = `reddit_${postId}_comments.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
  console.log(`Downloaded ${rows.length} comments; skipped ${skipped} duplicate, deleted, or unreadable elements.`);
  console.log('Only comments loaded on the page were exported. Expand more replies and rerun to include them.');
})();
