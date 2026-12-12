"""Validate files, normalize metadata and construct auditable processing records."""
import csv
from datetime import datetime
import io
import json
import re
import unicodedata
from collections import defaultdict
from urllib.parse import urlparse, unquote
from .config import RAW_FIELDS, REQUIRED

ALIASES = {'playstore':'playstore','googleplay':'playstore','googleplaystore':'playstore', 'appstore':'appstore','appleappstore':'appstore','apple':'appstore', 'consumercomplaints':'consumercomplaints','consumercomplaintsin':'consumercomplaints','youtube':'youtube','reddit':'reddit','other':'other'}
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+', re.I)
PHONE = re.compile(r'(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)')
ADDRESS = re.compile(r'(?im)\b(?:address|addr|street address)\s*[:\-]\s*[^\n,;]+(?:[,;][^\n]+)?')
USER = re.compile(r'(?i)(?<!\w)/?u/[\w-]+')
UUID = re.compile(r'(?i)(?<![\da-f])[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}(?![\da-f])')

def redact(text):
    text = str(text or '')
    uuids=[]
    def keep_uuid(match):
        uuids.append(match.group())
        return f'[uuid-placeholder-{len(uuids)-1}]'
    text = UUID.sub(keep_uuid, text)
    text = EMAIL.sub('[email]', text)
    text = PHONE.sub('[phone]', text)
    text = ADDRESS.sub('[address]', text)
    text = USER.sub('[user]', text).strip()
    for i,value in enumerate(uuids): text=text.replace(f'[uuid-placeholder-{i}]',value)
    return text

def normalize_source(source):
    return ALIASES.get(re.sub(r'[^a-z0-9]', '', source.lower()), 'other')

def normalize_date(value):
    value = (value or '').strip()
    if not value: return ''
    try:
        return datetime.fromisoformat(value.replace('Z','+00:00')).isoformat()
    except ValueError:
        raise ValueError('date must be ISO 8601, e.g. 2025-03-02 or 2025-03-02T10:30:00Z')

def safe_url(value):
    if not value: return ''
    p = urlparse(value)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password:
        raise ValueError('source_url must be an http(s) URL without credentials')
    checked = UUID.sub('[uuid]', unquote(value))
    if redact(checked) != checked:
        raise ValueError('source_url contains possible personal information; remove it before upload')
    return value

def parse_files(files, max_bytes=10_000_000, max_rows=10000):
    """Return accepted records, rejected entries and all row count; never trust CSV headers or filenames."""
    records, errors, raw_count = [], [], 0
    for name, content in files:
        name = str(name).replace('\n',' ')[:200]
        if len(content) > max_bytes:
            errors.append({'file':name,'row':'','reason':'File exceeds size limit'}); continue
        try:
            decoded = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            errors.append({'file':name,'row':'','reason':'Use UTF-8 encoding'}); continue
        reader = csv.DictReader(io.StringIO(decoded, newline=''), strict=True)
        try:
            names = reader.fieldnames
            if not names:
                errors.append({'file':name,'row':'','reason':'File is empty or has no header'}); continue
            names = [n.strip() for n in names]
            reader.fieldnames = names
            missing = REQUIRED - set(names)
            if missing or len(set(names)) != len(names):
                errors.append({'file':name,'row':'','reason':f"Missing columns: {', '.join(sorted(missing))}" if missing else 'Duplicate column names'}); continue
            for row in reader:
                raw_count += 1
                line = reader.line_num
                if raw_count > max_rows:
                    errors.append({'file':name,'row':line,'reason':f'Total upload exceeds {max_rows} rows; remaining rows skipped'})
                    return records, errors, raw_count
                if None in row:
                    masked={k:redact(row.get(k) or '') for k in RAW_FIELDS}
                    errors.append({**masked,'file':name,'row':line,'source':normalize_source(row.get('source') or ''),'reason':'More values than columns; check CSV quoting'}); continue
                data = {k: (row.get(k) or '').strip() for k in RAW_FIELDS}
                masked = {k:redact(v) for k,v in data.items()}
                missing_values = [k for k in REQUIRED if not data[k]]
                if missing_values:
                    errors.append({**masked,'file':name,'row':line,'source':normalize_source(data['source']),'reason':'Missing required value(s): '+', '.join(sorted(missing_values))}); continue
                try:
                    if not UUID.fullmatch(data['review_id']) and redact(data['review_id']) != data['review_id']:
                        raise ValueError('review_id contains possible personal information; use an anonymous ID')
                    data['source_original'] = redact(data['source'])
                    data['source'] = normalize_source(data['source'])
                    data['published_date'] = normalize_date(data['published_date'])
                    data['collected_date'] = normalize_date(data['collected_date'])
                    data['source_url'] = safe_url(data['source_url'])
                    if data['rating']:
                        rating = float(data['rating'])
                        if not 1 <= rating <= 5: raise ValueError('rating must be between 1 and 5')
                        data['rating'] = str(int(rating)) if rating.is_integer() else str(rating)
                    for key in ('title','review_text','context','collection_query','sampling_bucket'):
                        data[key] = redact(data[key])
                    data['_file'] = name
                    data['_row'] = line
                    records.append(data)
                except ValueError as exc:
                    errors.append({**masked,'file':name,'row':line,'source':normalize_source(data['source']),'reason':str(exc)})
        except csv.Error as exc:
            errors.append({'file':name,'row':reader.line_num,'reason':f'Invalid CSV: {exc}'})
    return records, errors, raw_count

def normalized_text(text):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', text).casefold()))

def deduplicate(records):
    """Deterministic exact and conservative token-Jaccard near duplicates; first item retained."""
    from difflib import SequenceMatcher
    accepted, excluded, ids, exact, index = [], [], set(), {}, defaultdict(set)
    for record in records:
        rid = record['review_id']
        norm = normalized_text(record['review_text'])
        if rid in ids:
            excluded.append({**record, 'exclusion_reason':'Duplicate review_id'}); continue
        ids.add(rid)
        if norm in exact:
            other = exact[norm]
            excluded.append({**record,'exclusion_reason':('Exact cross-source duplicate' if other['source'] != record['source'] else 'Exact duplicate'), 'duplicate_of':other['review_id']}); continue
        words = set(norm.split())
        candidates = set()
        if len(words) >= 10:
            for word in sorted(words, key=lambda w:len(index[w]))[:10]: candidates.update(index[word])
        match = None
        for idx in sorted(candidates):
            prior = accepted[idx]
            priorwords = set(normalized_text(prior['review_text']).split())
            if len(words & priorwords) / len(words | priorwords) >= .9 and SequenceMatcher(None,norm,normalized_text(prior['review_text']),autojunk=False).ratio() >= .9:
                match = prior; break
        if match:
            excluded.append({**record,'exclusion_reason':('Potential cross-posted near duplicate' if match['source'] != record['source'] else 'Near duplicate'), 'duplicate_of':match['review_id']}); continue
        exact[norm] = record
        for word in words: index[word].add(len(accepted))
        accepted.append(record)
    return accepted, excluded

def csv_bytes(rows, fields=None):
    """Safe spreadsheet export. Prefix dangerous formulas without changing stored data."""
    if fields is None:
        fields = list(dict.fromkeys(k for row in rows for k in row if not k.startswith('_')))
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction='ignore', lineterminator='\r\n')
    writer.writeheader()
    for row in rows:
        safe = {}
        for key in fields:
            value = row.get(key, '')
            if isinstance(value, list):
                value = json.dumps(value,ensure_ascii=False) if any(isinstance(x,(dict,list)) for x in value) else '; '.join(str(x) for x in value)
            elif isinstance(value,dict): value=json.dumps(value,ensure_ascii=False)
            value = str(value if value is not None else '')
            if value.lstrip(' \t\r\n').startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n')): value = "'" + value
            safe[key] = value
        writer.writerow(safe)
    return output.getvalue().encode('utf-8-sig')
