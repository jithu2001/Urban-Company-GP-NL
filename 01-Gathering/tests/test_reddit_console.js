const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const script = fs.readFileSync(path.join(__dirname, '..', 'reddit_console.js'), 'utf8');

function comment(id, text, date) {
  const el = {
    getAttribute(name) { return name === 'thingid' ? `t1_${id}` : name === 'created' ? date || '' : null; },
    querySelectorAll(selector) { return selector.startsWith('time') ? [] : this.bodies; }
  };
  el.bodies = [{innerText: text, closest: () => el}];
  return el;
}

async function run(hostname, comments) {
  let savedBlob, downloaded = false;
  const errors = [];
  const context = {
    location: {hostname, pathname: '/r/india/comments/yekdqy/is_urban_company_really_that_good/'},
    document: {
      querySelectorAll: () => comments,
      createElement: () => ({click() { downloaded = true; }, remove() {}}),
      body: {appendChild() {}}
    },
    Blob,
    URL: {createObjectURL(blob) { savedBlob = blob; return 'blob:test'; }, revokeObjectURL() {}},
    setTimeout() {},
    console: {log() {}, error(message) { errors.push(message); }}
  };
  vm.runInNewContext(script, context);
  return {csv: savedBlob ? await savedBlob.text() : '', downloaded, errors};
}

(async () => {
  const reply = comment('reply1', 'Reply, with "quotes" and\nnewlines', '2022-10-28T00:00:00Z');
  const parent = comment('parent1', 'Email a@b.com or u/Person', '2022-10-27T00:00:00Z');
  // A nested reply's body must never be mistaken for the parent's body.
  parent.bodies.unshift(reply.bodies[0]);
  const output = await run('www.reddit.com', [parent, reply, reply, comment('dead', '[removed]')]);
  assert.equal(output.downloaded, true);
  assert.match(output.csv, /^review_id,source,source_url,published_date,collected_date,rating,title,review_text,context,collection_query,sampling_bucket\r\n/);
  assert.match(output.csv, /"parent1","reddit"/);
  assert.match(output.csv, /Email \[email\] or \[user\]/);
  assert.match(output.csv, /Reply, with ""quotes"" and\nnewlines/);
  assert.equal((output.csv.match(/"reply1","reddit"/g) || []).length, 1);
  assert.doesNotMatch(output.csv, /"dead","reddit"/);
  assert.match(output.csv, /2022-10-27T00:00:00\.000Z/);
  const wrongPage = await run('example.com', [parent]);
  assert.equal(wrongPage.downloaded, false);
  assert.equal(wrongPage.errors.length, 1);
  const empty = await run('www.reddit.com', []);
  assert.equal(empty.downloaded, false);
  assert.match(empty.errors[0], /No readable comments/);
  console.log('Reddit console export tests passed.');
})().catch(error => { console.error(error); process.exitCode = 1; });
