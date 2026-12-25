#!/usr/bin/env python3.11
"""Collect Thai job ads open to people aged 60+ into data/jobs.js, then let build.py write the pages.

python3.11 collect.py         refresh the data (about 2 minutes)
python3.11 collect.py --full  the same, but reads all partner ads instead of the newest 1,000 (about 15 to 20 minutes)
python3.11 collect.py --test  offline self-check

Sources
1. ไทยมีงานทำ, Department of Employment: its age filter finds every ad whose age range reaches 60.
2. Its partner feed (JobBKK, Adecco and others): no age field, so titles and ad text are searched.
3. ThaiJobsGov: local-government posts reserved for people aged 60+. Facts only, linked to its page.
JobThai, JobTopGun and HaaJob forbid reuse in their terms, so index.html only links to them.
"""
import hashlib, html, http.cookiejar, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import islice
from pathlib import Path

from build import publish, render, facts, write, job_page, posting, groups

BASE = 'https://xn--72c5abh2bf8icw0m9d.doe.go.th'
ROOT = Path(__file__).parent
OUT = ROOT / 'data' / 'jobs.js'
GOV = 'https://www.thaijobsgov.com/wp-json/wp/v2/posts'
NOW = datetime.now(timezone(timedelta(hours=7)))

PROVINCES = '''กรุงเทพมหานคร กระบี่ กาญจนบุรี กาฬสินธุ์ กำแพงเพชร ขอนแก่น จันทบุรี ฉะเชิงเทรา ชลบุรี ชัยนาท ชัยภูมิ ชุมพร
เชียงราย เชียงใหม่ ตรัง ตราด ตาก นครนายก นครปฐม นครพนม นครราชสีมา นครศรีธรรมราช นครสวรรค์ นนทบุรี นราธิวาส น่าน บึงกาฬ
บุรีรัมย์ ปทุมธานี ประจวบคีรีขันธ์ ปราจีนบุรี ปัตตานี พระนครศรีอยุธยา พะเยา พังงา พัทลุง พิจิตร พิษณุโลก เพชรบุรี เพชรบูรณ์ แพร่
ภูเก็ต มหาสารคาม มุกดาหาร แม่ฮ่องสอน ยโสธร ยะลา ร้อยเอ็ด ระนอง ระยอง ราชบุรี ลพบุรี ลำปาง ลำพูน เลย ศรีสะเกษ สกลนคร สงขลา
สตูล สมุทรปราการ สมุทรสงคราม สมุทรสาคร สระแก้ว สระบุรี สิงห์บุรี สุโขทัย สุพรรณบุรี สุราษฎร์ธานี สุรินทร์ หนองคาย หนองบัวลำภู
อ่างทอง อำนาจเจริญ อุดรธานี อุตรดิตถ์ อุทัยธานี อุบลราชธานี'''.split()

# Searched in partner job titles. Tested 2026-12-25: 'อาวุโส' and 'senior' mean job rank, and '60' means pay, so they are left out.
PARTNER_WORDS = ('เกษียณ', 'สูงอายุ', 'สูงวัย', 'วัยเก๋า', 'วัยอิสระ', '60 ปี', 'ไม่จำกัดอายุ', 'retire')
NEWEST = 20  # partner pages of 50 ads, and three times as many government pages of 10, read for wording inside the ad
# "No age limit", but not "ไม่จำกัดเพศ อายุ 25-40" (any gender, aged 25-40).
NO_LIMIT = re.compile(r'ไม่(?:จำกัด|กำหนด|เกี่ยง)\s*(?:เพศ\s*(?:(?:และ|หรือ|/|,)\s*|(?:และ\s*)?ไม่จำกัด\s*))?(?:วัย|อายุ)(?!\s*[:：]*\s*(?:ระหว่าง\s*)?\d)')
AGE_RANGE = re.compile(r'อายุ[^\d\n]{0,20}(\d\d)\s*(?:ปี)?\s*(?:-|–|ถึง)\s*([6-9]\d)(?!\d)|อายุ[^\d\n]{0,12}ไม่เกิน\s*([6-9]\d)(?!\d)')
OVER_50 = re.compile(r'อายุ[^\d\n]{0,12}([5-7]\d)\s*(?:ปี)?\s*ขึ้นไป')
# Not "หลังเกษียณ": insurance sales ads talk about saving for it.
RETIRED = re.compile(r'(?:รับ|เหมาะ)\S{0,8}(?:วัย|ผู้|พนักงาน)เกษียณ|เกษียณสำราญ|วัยเก๋า|(?:ยินดี|เปิด|สมัคร)รับ(?:สมัคร)?ผู้(?:สูงอายุ|สูงวัย)')
STUDENTS = re.compile(r'ฝึกงาน|นักศึกษา|น้อง ?ๆ')

# Kinds of work shown to visitors, from the Department of Employment's job functions.
KINDS = ((r'^การขาย', 'ขายและจัดเรียงสินค้า'), (r'^บริการลูกค้า|^ท่องเที่ยว', 'บริการลูกค้า'), (r'^อาหาร', 'อาหารและเครื่องดื่ม'),
         (r'^ส่งเอกสาร', 'ขับรถ แม่บ้าน รปภ.'), (r'^โรงงาน|^ช่าง|^วิศวกร|^เกษตร', 'โรงงาน ช่าง คนสวน'), (r'^จัดซื้อ', 'คลังสินค้า'),
         (r'^ธุรการ|^บัญชี|^บุคคล|^เลขา|^ผู้บริหาร|^ประชาสัมพันธ์|^คอมพิวเตอร์|^กฎหมาย', 'งานสำนักงาน'), (r'', 'อื่น ๆ'))
# What the ad itself says about how hard the work is. Never guessed from the job title.
WORK = ((r'(?<!แ)ยก(?:ของ|สินค้า|สิ่งของ|กล่อง|น้ำหนัก)|แบก', 'ยกของ'), (r'ยืน(?:ทำงาน|นาน|ขาย)', 'ยืนทำงาน'), (r'กลางคืน|กะดึก|เข้ากะ|เป็นกะ|หมุนกะ', 'เข้ากะหรือทำงานกลางคืน'),
        (r'ล่วงเวลา|\bOT\b|โอที', 'มีล่วงเวลา'))
# These titles are jobs caring for older people, not jobs offered to them.
CARE = re.compile(r'(ดูแล|ดูเเล|พยาบาล|บริบาล|ครู|สอน|caregiver)', re.I)
# The partner feed gives the employer's industry, not the job function, so read the function from the title.
FUNCTIONS = ((r'ขับรถ|แม่บ้าน|รปภ|รักษาความปลอดภัย|ส่งเอกสาร', 'ส่งเอกสาร-ผลิตภัณฑ์/ขับรถ/แม่บ้าน/รปภ.'),
             (r'บัญชี|การเงิน', 'บัญชี/การเงิน'), (r'ขาย|การตลาด', 'การขาย/การตลาด'),
             (r'ธุรการ|ประสานงาน', 'ธุรการ/ประสานงานทั่วไป/คีย์ข้อมูล'), (r'ช่าง', 'ช่าง/โฟร์แมน'),
             (r'ครัว|อาหาร|กาแฟ', 'อาหารและเครื่องดื่ม'), (r'ผลิต|โรงงาน', 'โรงงาน/ผลิต/ควบคุมคุณภาพ'))

jar = http.cookiejar.CookieJar()
# The site shows an announcement before the first page. Its script marks it as seen with this cookie; we run no scripts.
jar.set_cookie(http.cookiejar.Cookie(0, 'thaime_homepage_banner_visited', '1', None, False, BASE.split('//')[1], True, False,
                                     '/', True, False, None, False, None, None, {}))
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
opener.addheaders = [('User-Agent', 'SeniorJobsTH/1.0 (non-commercial job index)')]


def fetch(path, form=None):
    body = urllib.parse.urlencode(form).encode() if form else None
    for wait in (3, 10, None):
        try:
            time.sleep(0.2)
            return opener.open(BASE + path, body, timeout=40).read().decode('utf-8', 'replace')
        except OSError as e:
            if wait is None:
                raise
            # The site allows 180 requests a minute. If it says stop, wait a full minute.
            time.sleep(60 if isinstance(e, urllib.error.HTTPError) and e.code == 429 else wait)


def pages(path, form, limit=10, most=None):
    page = 1
    while True:
        r = json.loads(fetch(path, {**form, 'page': page, 'limit': limit}))
        if r.get('status') != 'success':
            raise RuntimeError(f'{path} answered {str(r)[:200]}')
        yield from r['data']
        if page >= int(r['allpage']) or page == most:
            return
        page += 1


def text(s):
    s = html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))
    return re.sub(r'\s+', ' ', re.sub('เ[เแ]', 'แ', s)).strip()  # employers often type แ as เเ


def clean(s):
    """Ad text without personal contacts or links; people apply through the original ad."""
    s = re.sub(r'https?://\S+|www\.\S+|\S+@\S+\.\S+', '', html.unescape(s or ''))
    s = re.sub(r'(?i)line\s*(id)?\s*[:：]?\s*@?[\w.-]+', '', s)
    s = re.sub(r'(ติดต่อ\s*)?(คุณ|นาย|นางสาว|นาง|น\.ส\.)\s?[ก-๙]+\s*(?=[\d(+])', '', s)
    s = re.sub(r'\(\s*คุณ(?!สมบัติ)[ก-๙]+\s*\)[ ,]*', '', s)
    s = re.sub(r'(?:โทร\S*\s*)?\+?\d(?:[\s-]?\d){8,}', '', s)
    s = re.sub(r'\?{2,}|^\s*\?\s', '', s, flags=re.M)  # emoji the source could not store
    s = re.sub(r'(สนใจ)?ติดต่อ(สอบถาม)?\s*[:：]?\s*$', '', s.strip(), flags=re.M)
    return re.sub(r'\s*\n\s*', '\n', s).strip(' -\n')


def number(s):
    m = re.search(r'\d[\d,]*(?:\.\d+)?', str(s or ''))
    return float(m[0].replace(',', '')) if m else None


def pay(low, high, unit):
    """Return (min, max, unit, unit_was_corrected, rough monthly baht)."""
    low, high = number(low) or None, number(high) or None
    low = low or high
    unit = next((u for u in ('ชั่วโมง', 'วัน', 'เดือน') if u in (unit or '')), None)
    if not low or not unit:
        return None, None, None, False, None
    fixed = unit
    if low < 100:
        fixed = 'ชั่วโมง'  # legal daily minimum is above 300 baht, so under 100 must be hourly
    elif unit == 'เดือน' and low < 1000:
        fixed = 'วัน'
    monthly = low * {'ชั่วโมง': 8 * 26, 'วัน': 26, 'เดือน': 1}[fixed]
    return low, high if high and high > low else None, fixed, fixed != unit, round(monthly)


def iso(s):
    """'24/12/2569', '2569-07-09 ...' or '2026-11-18 ...' to '2026-12-24'."""
    if m := re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s or ''):
        d, mo, y = m.groups()
    elif m := re.match(r'(\d{4})-(\d\d)-(\d\d)', s or ''):
        y, mo, d = m.groups()
    else:
        return None
    y = int(y) - 543 if int(y) > 2400 else int(y)
    return f'{y}-{int(mo):02}-{int(d):02}'


def provinces(main, *more):
    found = [p for p in PROVINCES if p in (main or '')]
    # Free text counts only after จ./จังหวัด/สาขา, because names like ตาก and เลย are also common words.
    name = '|'.join(['กรุงเทพ', *PROVINCES[1:]])
    for s in more:
        for run in re.findall(rf'(?:จ\.|จังหวัด|สาขา)\s*((?:(?:{name})(?:มหานคร|ฯ)?[\s,/]*(?:และ)?\s*)+)', s or ''):
            found += [p for p in PROVINCES if p[:7] in run and (p in run or p == 'กรุงเทพมหานคร')]
    return list(dict.fromkeys(found))


def after(page, heading):
    m = re.search(r'<h3>\s*' + re.escape(heading) + r'\s*</h3>\s*(.*?)</div>', page, re.S)
    return text(m[1]) if m else ''


def government_job(a, page, functions):
    ages = re.findall(r'\d+', after(page, 'อายุ(ปี)'))
    low, high, unit, corrected, monthly = pay(a['Wage_Min'], a['Wage_Max'], a['SalaryRequireUnitName'])
    hours = [t for t in (a['WorkTimeStart'], a['WorkTimeEnd']) if t and t != '00:00']
    welfare = after(page, 'สวัสดิการ')
    contract = a['TypeName'] or ''
    return {
        'id': f"doe-{a['JobAnnounceID']}", 'title': text(a['JobPosition']), 'employer': text(a['EmployerName']),
        'provinces': provinces(a['ProvinceName'], a['JobDescription']), 'district': a['DistrictName'] or '',
        'function': functions.get(a['JobFieldID'], 'งานอื่นๆ'),
        'payMin': low, 'payMax': high, 'payUnit': unit, 'payUnitCorrected': corrected, 'monthly': monthly,
        'contract': 'พาร์ทไทม์' if 'part' in contract.lower() else 'ชั่วคราว' if 'ชั่วคราว' in contract else 'ประจำ',
        'ageMin': int(ages[0]) if ages else None, 'ageMax': int(ages[1]) if len(ages) > 1 else None, 'ageNote': 'รับผู้สูงอายุ ไม่ระบุช่วงอายุ',
        'education': re.sub(r'\{\{.*?\}\}', '', after(page, 'ระดับการศึกษา')).strip(),
        'hours': '-'.join(hours) if len(hours) == 2 else '',
        'openings': max(int(a['PositionAmount'] or 0) - int(a['HiredAmount'] or 0), 0),
        'forDisabled': a['ApplicantTypeID'] == 3, 'description': clean(a['JobDescription']), 'welfare': clean(welfare),
        'posted': iso(a['AnnounceDate']), 'expires': iso(a['ExpireDate']),
        'source': 'ไทยมีงานทำ', 'url': f"{BASE}/job/detail/{a['JobAnnounceID']}"}


def age_in_text(s):
    """(youngest, oldest, note) when the ad's own words welcome people aged 60+, else None."""
    if m := AGE_RANGE.search(s):
        return int(m[1]) if m[1] else None, int(m[2] or m[3]), f'รับอายุไม่เกิน {m[2] or m[3]} ปี'
    if NO_LIMIT.search(s) and not STUDENTS.search(s):
        return None, None, 'ประกาศระบุว่าไม่จำกัดอายุ'
    if m := OVER_50.search(s):
        return int(m[1]), None, ''
    if RETIRED.search(s):
        return None, None, 'รับผู้สูงอายุ ไม่ระบุช่วงอายุ'


def partner_job(x, ages=(None, None, 'รับผู้เกษียณ ไม่ระบุช่วงอายุ')):
    title = text(x['PositionName'])
    low, high, unit, corrected, monthly = pay(x['WageMin'], x['WageMax'], x['SalaryUnit'])
    contract = x['JobAnnounceType'] or ''
    return {
        'id': 'partner-' + hashlib.md5(x['Url'].encode()).hexdigest()[:10], 'title': title, 'employer': text(x['EmployerName']),
        'provinces': provinces(x['WorkProvince']), 'district': ', '.join(dict.fromkeys(re.split(r',\s*', x['WorkDistrict'] or ''))),
        'function': next((f for rx, f in FUNCTIONS if re.search(rx, title)), 'งานอื่นๆ'),
        'payMin': low, 'payMax': high, 'payUnit': unit, 'payUnitCorrected': corrected, 'monthly': monthly,
        'contract': 'พาร์ทไทม์' if re.search('part|พาร์ท', contract, re.I) else 'ประจำ' if 'ประจำ' in contract else 'ชั่วคราว',
        'ageMin': ages[0], 'ageMax': ages[1], 'ageNote': ages[2],
        'education': ' ถึง '.join(dict.fromkeys(d for d in (x['DegreeMin'], x['DegreeMax']) if d)), 'hours': '',
        'openings': int(x['PositionAmount'] or 0), 'forDisabled': False, 'description': clean(text(x['JobDescription'])), 'welfare': clean(x['Welfare']),
        'posted': iso(x['AnnounceDate']), 'expires': iso(x['ExpireDate']),
        'source': 'JobBKK' if x['Source'] == 'jobbkk' else x['Source'] or 'เว็บพันธมิตร', 'url': x['Url']}


def for_seniors(title):
    return bool(re.search(r'เกษียณ|สูงวัย|วัยเก๋า|สูงอายุ', title)) and not CARE.search(title)


def partner_jobs(form, old, full):
    """Partner ads whose title or text welcomes people aged 60+."""
    found = {}

    def look(rows):
        for x in rows:
            title, url = text(x['PositionName']), str(x['Url'])
            ages = age_in_text(title + ' | ' + text(x['JobDescription']))
            if url.startswith('https://') and (ages or for_seniors(title)):
                found[url] = partner_job(x, ages) if ages else partner_job(x)

    for word in PARTNER_WORDS:
        look(pages('/api/doepartner/filter', {**form, 'position': word}))
    look(pages('/api/doepartner/filter', form, 50, None if full else NEWEST))
    # Older ads found by an earlier run: look each one up by its title, and keep it only if it is still listed.
    for j in old:
        if j['id'].startswith('partner-') and j['url'] not in found:
            same = (x for x in pages('/api/doepartner/filter', {**form, 'position': j['title'][:40]}, 50) if x['Url'] == j['url'])
            look(islice(same, 1))
    return list(found.values())


MONTHS = 'มกราคม กุมภาพันธ์ มีนาคม เมษายน พฤษภาคม มิถุนายน กรกฎาคม สิงหาคม กันยายน ตุลาคม พฤศจิกายน ธันวาคม'.split()


def state_job(p):
    """A ThaiJobsGov post as a job, or None unless it is a post for people aged 60+. Facts only, no copied text."""
    title, body = text(p['title']['rendered']), text(p['content']['rendered'])
    role = re.search(r'ตำแหน่ง\s*(พนักงานผู้สูงอายุ\S*)', body)
    end = re.search(r'(?<!เ)ปิดรับสมัคร\s*(\d{1,2}) (' + '|'.join(MONTHS) + r') (25\d\d)', body)
    if not role or not end or not re.search(r'(?:ไม่ต่ำกว่า|ตั้งแต่)\s*60\s*ปี|60\s*ปี(?:บริบูรณ์)?\s*ขึ้นไป', body):
        return None
    employer = re.split(r'\s*(?:เปิด)?รับสมัคร', title)[0]
    wage, amount = re.search(r'เงินเดือน\s*([\d,]+)\s*บาท', body), re.search(r'จำนวนรับทั้งหมด\s*(\d+)', body)
    low, high, unit, corrected, monthly = pay(wage and wage[1], None, 'เดือน')
    return {
        'id': f"state-{p['id']}", 'title': role[1], 'employer': employer, 'provinces': provinces(employer), 'district': '', 'function': 'งานหน่วยงานรัฐ',
        'payMin': low, 'payMax': high, 'payUnit': unit, 'payUnitCorrected': corrected, 'monthly': monthly, 'contract': 'ชั่วคราว',
        'ageMin': 60, 'ageMax': None, 'ageNote': '', 'education': 'ตามประกาศ', 'hours': '', 'openings': int(amount[1]) if amount else 1, 'forDisabled': False,
        'description': 'งานของหน่วยงานรัฐที่เปิดรับเฉพาะผู้สูงอายุ บางตำแหน่งต้องเคยรับราชการ อ่านคุณสมบัติและเอกสารในประกาศก่อนสมัคร', 'welfare': '',
        'posted': p['date'][:10], 'expires': f'{int(end[3]) - 543}-{MONTHS.index(end[2]) + 1:02}-{int(end[1]):02}', 'source': 'ThaiJobsGov', 'url': p['link']}


def state_jobs(old):
    since, posts, page = (NOW - timedelta(days=45)).strftime('%Y-%m-%dT00:00:00'), [], 1
    try:
        while True:
            q = urllib.parse.urlencode({'after': since, 'per_page': 100, 'page': page, '_fields': 'id,date,link,title,content'})
            with opener.open(f'{GOV}?{q}', timeout=60) as r:
                posts += json.load(r)
                if page >= int(r.headers['X-WP-TotalPages']):
                    break
            page += 1
            time.sleep(1)
    except (OSError, ValueError, TypeError) as e:  # a small extra source must not stop the main one
        print(f'WARNING ThaiJobsGov not read, its old jobs kept: {e}')
        return [j for j in old if j['source'] == 'ThaiJobsGov']
    return list(filter(None, map(state_job, posts)))


def collect(old, full=False):
    token = re.search(r'name="_token"[^>]*value="([^"]+)"', fetch('/job'))
    if not token:
        sys.exit('STOPPED, old data kept: the job search page has changed or is hidden behind another page')
    token = token[1]
    form = {'_token': token, 'sort': 'latest'}
    functions = {f['value']: f['name'].strip(' /') for f in json.loads(fetch('/api/job/type', form))['data']}
    ads = {}
    # The site's "welcomes older workers" box, plus any other ad whose age range reaches 60.
    for want in ({'ApplicantTypeID': 2}, {'min_age': 60}):
        for row in pages('/api/job/filter', {**form, 'type': '/job/detail', **want}):
            ads[row['content']['allData']['JobAnnounceID']] = row['content']['allData']
    # Some employers welcome older workers in the text but leave the age field at, say, 20-45.
    ids, said, path = set(ads), {}, '/api/job/filter'

    def look(rows):
        for row in rows:
            a = row['content']['allData']
            if a['JobAnnounceID'] not in ids and (ages := age_in_text(text(a['JobPosition']) + ' | ' + text(a['JobDescription']))):
                ads[a['JobAnnounceID']], said[a['JobAnnounceID']] = a, ages

    look(pages(path, {**form, 'type': '/job/detail'}, most=None if full else NEWEST * 3))
    for j in old:  # found by an earlier run and older than the pages just read
        if j['id'].startswith('doe-') and int(j['id'][4:]) not in ads:
            same = (r for r in pages(path, {**form, 'type': '/job/detail', 'position': j['title'][:40]}) if f"doe-{r['content']['allData']['JobAnnounceID']}" == j['id'])
            look(islice(same, 1))  # stops reading pages once found
    with ThreadPoolExecutor(3) as pool:  # 3 at a time to stay gentle on a public service
        details = pool.map(lambda i: fetch(f'/job/detail/{i}'), ads)
        jobs = [government_job(a, page, functions) for a, page in zip(ads.values(), details)]
    for j in jobs:
        if ages := said.get(int(j['id'][4:])):
            j['ageMin'], j['ageMax'], j['ageNote'] = ages
    jobs += partner_jobs(form, old, full) + state_jobs(old)
    for j in jobs:
        words = ' '.join((j['title'], j['description'], j['welfare']))
        j['kind'] = next(name for rx, name in KINDS if re.search(rx, j['function']))
        j['work'] = [label for rx, label in WORK if re.search(rx, words)]
    today, year_ago = NOW.date().isoformat(), (NOW - timedelta(days=365)).date().isoformat()
    # Partner ads often have no closing date; after a year they are almost surely filled.
    return [j for j in jobs if (j['expires'] >= today if j['expires'] else (j['posted'] or today) >= year_ago)]


def main():
    old = json.loads(OUT.read_text('utf-8').split('=', 1)[1].rstrip(';\n'))['jobs'] if OUT.exists() else []
    jobs = collect(old, '--full' in sys.argv)
    aged = sum(j['ageMin'] is not None for j in jobs)
    # A site change usually shows up as missing jobs or missing ages. Keep the last good file then.
    if len(jobs) < max(10, len(old) * 0.4) or aged < len(jobs) * 0.5:
        sys.exit(f'STOPPED, old data kept: got {len(jobs)} jobs ({aged} with an age), last run had {len(old)}')
    jobs.sort(key=lambda j: j['posted'] or '', reverse=True)
    updated = NOW.isoformat(timespec='minutes')
    data = json.dumps({'updated': updated, 'jobs': jobs}, ensure_ascii=False, indent=1)
    OUT.parent.mkdir(exist_ok=True)
    write(OUT, 'window.JOB_DATA = ' + data.replace('<', '\\u003c') + ';\n')
    publish(jobs, updated)
    before, now = {j['id'] for j in old}, {j['id'] for j in jobs}
    print(f"OK {len(jobs)} jobs, {sum(j['openings'] for j in jobs)} openings, {len(now - before)} new, {len(before - now)} gone, sources: "
          + ', '.join(f'{s} {n}' for s, n in Counter(j['source'] for j in jobs).most_common()))


def test():
    assert pay('10,000', None, 'เดือน') == (10000, None, 'เดือน', False, 10000)
    assert pay('347', None, 'เดือน') == (347, None, 'วัน', True, 9022)
    assert pay('50', None, 'วัน') == (50, None, 'ชั่วโมง', True, 10400)
    assert pay(12000, 17000, 'รายเดือน')[:3] == (12000, 17000, 'เดือน')
    assert pay(None, None, 'วัน')[4] is None and pay('0', None, 'วัน')[0] is None
    assert iso('24/12/2569') == '2026-12-24' == iso('2026-12-24 00:00:00.000')
    assert iso('2569-07-09 00:00') == '2026-07-09' and iso(None) is None
    assert for_seniors('ขับรถ (โครงการเกษียณสำราญ)') and for_seniors('พนักงานทั่วไป (ผู้สูงอายุ)')
    assert not for_seniors('พนักงานดูเเลผู้สูงอายุ') and not for_seniors('ครูสอนว่ายน้ำ ผู้สูงอายุ')
    assert text('<b>เแม่บ้าน</b>  ดูเเล') == 'แม่บ้าน ดูแล'
    assert provinces('กรุงเทพมหานคร', 'สาขา จ. ภูเก็ต 20 คน จ. ชลบุรี อยากทำเลย') == ['กรุงเทพมหานคร', 'ภูเก็ต', 'ชลบุรี']
    assert provinces('อุบลราชธานี', 'ในจังหวัด อุบลราชธานี สุรินทร์ และยโสธร') == ['อุบลราชธานี', 'ยโสธร', 'สุรินทร์']
    c = clean('ติดต่อคุณสมมติ  091 234 5678\r\n(คุณเอ) 0812345678\r\nงานขาย 20 คน\r\nสนใจติดต่อ\r\nLine ID@abc\r\nhttps://x.y/z a@b.co')
    assert c == 'งานขาย 20 คน', c
    job = {'title': '<b>ขาย</b>', 'employer': 'ก & ข', 'provinces': ['ตาก'], 'function': 'การขาย', 'payMin': 350.0, 'payMax': None, 'payUnit': 'วัน',
           'ageMin': 60, 'ageMax': 70, 'contract': 'ประจำ', 'openings': 2, 'expires': '2027-01-05', 'source': 'x', 'url': 'javascript:alert(1)',
           'id': 'doe-1', 'kind': 'ขายและจัดเรียงสินค้า', 'work': ['ยกของ'], 'district': '', 'hours': '', 'education': '', 'description': 'ก</script>', 'welfare': '', 'posted': '2026-12-20', 'monthly': 9100, 'ageNote': ''}
    assert facts(job) == 'ก & ข, ตาก, 350 บาท/วัน, อายุ 60-70 ปี, ประจำ, รับ 2 คน, ปิดรับ 5 ม.ค. 2570', facts(job)
    page = ''.join(f'<!--{n}:start-->old<!--{n}:end-->' for n in ('data', 'total', 'updated', 'jobs', 'faq', 'links'))
    lists = groups([job, job, job])
    done = render(page, [job], '2026-12-24T12:30+07:00', lists)
    assert 'old' not in done and '<b>' not in done and 'javascript:' not in done and '&lt;b&gt;ขาย' in done
    assert render(done, [job], '2026-12-24T12:30+07:00', lists) == done
    json.loads(re.search(r'ld\+json">(.*?)</script>', done)[1])
    assert set(lists) >= {'province/ตาก.html', 'work/sell.html'} and groups([job]) == {}
    one = job_page(job, [])
    assert '<b>' not in one and 'javascript:' not in one and json.loads(re.search(r'ld\+json">(.*?)</script>', one)[1])['validThrough'].startswith('2027-01-05')
    assert posting({**job, 'description': ''}) is None
    assert age_in_text('คุณสมบัติ อายุ :: 30 – 60 ปี') == (30, 60, 'รับอายุไม่เกิน 60 ปี') and age_in_text('อายุไม่เกิน 65 ปี')[1] == 65
    assert age_in_text('ไม่จำกัดเพศ ไม่จำกัดอายุ') and age_in_text('(ไม่จำกัดเพศและอายุ)') and age_in_text('ยินดีรับวัยเกษียณ')
    assert age_in_text('ยินดีรับผู้สูงอายุเกิน 60') and age_in_text('อายุตั้งแต่ 18 - 70 ปี')[:2] == (18, 70) and age_in_text('อายุ 50 ขึ้นไป/ ไม่จำกัดวุฒิ')[:2] == (50, None)
    for no in ('ไม่จำกัดเพศ อายุ 25-40 ปี', '1.ไม่จำกัดเพศอายุ:: 20 - 35 ปี', 'อายุ 20-45 ปี', 'เงินชดเชยเกษียณอายุ', 'น้องๆที่ฝึกงาน ไม่จำกัดอายุ', 'ขับรถให้ผู้บริหาร อายุ 71 ปี', 'ออมเงินเพื่อใช้หลังเกษียณให้เพียงพอ', 'ดูแลผู้สูงอายุที่บ้าน', 'อายุ 20 ปีขึ้นไป'):
        assert not age_in_text(no), no
    lift = next(rx for rx, label in WORK if label == 'ยกของ')
    assert re.search(lift, 'จัดส่งและยกสินค้า') and not re.search(lift, 'คัดแยกของ')
    post = {'id': 1, 'date': '2026-12-12T14:06:07', 'link': 'https://x', 'title': {'rendered': 'องค์การบริหารส่วนจังหวัดเชียงใหม่ เปิดรับสมัคร 1 อัตรา 2569'},
            'content': {'rendered': 'ตำแหน่ง พนักงานผู้สูงอายุชำนาญงาน เงินเดือน 30,000 บาท เปิดรับสมัคร 21 ธันวาคม 2569 ปิดรับสมัคร 30 ธันวาคม 2569 อายุไม่ต่ำกว่า 60 ปี'}}
    s = state_job(post)
    assert (s['employer'], s['provinces'], s['payMin'], s['expires']) == ('องค์การบริหารส่วนจังหวัดเชียงใหม่', ['เชียงใหม่'], 30000, '2026-12-30'), s
    assert state_job({**post, 'content': {'rendered': 'เบี้ยผู้สูงอายุ 60 ปีขึ้นไป'}}) is None
    print('self-check passed')


if __name__ == '__main__':
    test() if '--test' in sys.argv else main()
