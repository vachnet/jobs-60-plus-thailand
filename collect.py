#!/usr/bin/env python3.11
"""Collect Thai job ads open to people aged 60+ into data/jobs.js.

python3.11 collect.py         refresh the data
python3.11 collect.py --test  offline self-check

Source: ไทยมีงานทำ, Department of Employment. Its own listings plus its partner feed (JobBKK and others).
JobThai, JobTopGun and HaaJob forbid reuse in their terms, so index.html only links to them.
"""
import html, http.cookiejar, json, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = 'https://xn--72c5abh2bf8icw0m9d.doe.go.th'
OUT = Path(__file__).parent / 'data' / 'jobs.js'
NOW = datetime.now(timezone(timedelta(hours=7)))

PROVINCES = '''กรุงเทพมหานคร กระบี่ กาญจนบุรี กาฬสินธุ์ กำแพงเพชร ขอนแก่น จันทบุรี ฉะเชิงเทรา ชลบุรี ชัยนาท ชัยภูมิ ชุมพร
เชียงราย เชียงใหม่ ตรัง ตราด ตาก นครนายก นครปฐม นครพนม นครราชสีมา นครศรีธรรมราช นครสวรรค์ นนทบุรี นราธิวาส น่าน บึงกาฬ
บุรีรัมย์ ปทุมธานี ประจวบคีรีขันธ์ ปราจีนบุรี ปัตตานี พระนครศรีอยุธยา พะเยา พังงา พัทลุง พิจิตร พิษณุโลก เพชรบุรี เพชรบูรณ์ แพร่
ภูเก็ต มหาสารคาม มุกดาหาร แม่ฮ่องสอน ยโสธร ยะลา ร้อยเอ็ด ระนอง ระยอง ราชบุรี ลพบุรี ลำปาง ลำพูน เลย ศรีสะเกษ สกลนคร สงขลา
สตูล สมุทรปราการ สมุทรสงคราม สมุทรสาคร สระแก้ว สระบุรี สิงห์บุรี สุโขทัย สุพรรณบุรี สุราษฎร์ธานี สุรินทร์ หนองคาย หนองบัวลำภู
อ่างทอง อำนาจเจริญ อุดรธานี อุตรดิตถ์ อุทัยธานี อุบลราชธานี'''.split()

PARTNER_WORDS = ('เกษียณ', 'สูงอายุ', 'สูงวัย', 'วัยเก๋า')
# These titles are jobs caring for older people, not jobs offered to them.
CARE = re.compile(r'(ดูแล|ดูเเล|พยาบาล|บริบาล|ครู|สอน|caregiver)', re.I)
# The partner feed gives the employer's industry, not the job function, so read the function from the title.
FUNCTIONS = ((r'ขับรถ|แม่บ้าน|รปภ|รักษาความปลอดภัย|ส่งเอกสาร', 'ส่งเอกสาร-ผลิตภัณฑ์/ขับรถ/แม่บ้าน/รปภ.'),
             (r'บัญชี|การเงิน', 'บัญชี/การเงิน'), (r'ขาย|การตลาด', 'การขาย/การตลาด'),
             (r'ธุรการ|ประสานงาน', 'ธุรการ/ประสานงานทั่วไป/คีย์ข้อมูล'), (r'ช่าง', 'ช่าง/โฟร์แมน'),
             (r'ครัว|อาหาร|กาแฟ', 'อาหารและเครื่องดื่ม'), (r'ผลิต|โรงงาน', 'โรงงาน/ผลิต/ควบคุมคุณภาพ'))

opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
opener.addheaders = [('User-Agent', 'SeniorJobsTH/1.0 (non-commercial job index)')]


def fetch(path, form=None):
    body = urllib.parse.urlencode(form).encode() if form else None
    for wait in (3, 10, None):
        try:
            time.sleep(0.2)
            return opener.open(BASE + path, body, timeout=40).read().decode('utf-8', 'replace')
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def pages(path, form):
    page = 1
    while True:
        r = json.loads(fetch(path, {**form, 'page': page, 'limit': 10}))
        if r.get('status') != 'success':
            raise RuntimeError(f'{path} answered {str(r)[:200]}')
        yield from r['data']
        if page >= int(r['allpage']):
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
        'ageMin': int(ages[0]) if ages else None, 'ageMax': int(ages[1]) if len(ages) > 1 else None,
        'education': re.sub(r'\{\{.*?\}\}', '', after(page, 'ระดับการศึกษา')).strip(),
        'hours': '-'.join(hours) if len(hours) == 2 else '',
        'openings': max(int(a['PositionAmount'] or 0) - int(a['HiredAmount'] or 0), 0),
        'forDisabled': a['ApplicantTypeID'] == 3, 'description': clean(a['JobDescription']), 'welfare': clean(welfare),
        'posted': iso(a['AnnounceDate']), 'expires': iso(a['ExpireDate']),
        'source': 'ไทยมีงานทำ', 'url': f"{BASE}/job/detail/{a['JobAnnounceID']}"}


def partner_job(x):
    title = text(x['PositionName'])
    low, high, unit, corrected, monthly = pay(x['WageMin'], x['WageMax'], x['SalaryUnit'])
    contract = x['JobAnnounceType'] or ''
    return {
        'id': f"partner-{x['Url']}", 'title': title, 'employer': text(x['EmployerName']),
        'provinces': provinces(x['WorkProvince']), 'district': ', '.join(dict.fromkeys(re.split(r',\s*', x['WorkDistrict'] or ''))),
        'function': next((f for rx, f in FUNCTIONS if re.search(rx, title)), 'งานอื่นๆ'),
        'payMin': low, 'payMax': high, 'payUnit': unit, 'payUnitCorrected': corrected, 'monthly': monthly,
        'contract': 'พาร์ทไทม์' if re.search('part|พาร์ท', contract, re.I) else 'ประจำ' if 'ประจำ' in contract else 'ชั่วคราว',
        'ageMin': x['AgeMin'], 'ageMax': x['AgeMax'],
        'education': ' ถึง '.join(dict.fromkeys(d for d in (x['DegreeMin'], x['DegreeMax']) if d)), 'hours': '',
        'openings': int(x['PositionAmount'] or 0), 'forDisabled': False, 'description': clean(text(x['JobDescription'])), 'welfare': clean(x['Welfare']),
        'posted': iso(x['AnnounceDate']), 'expires': iso(x['ExpireDate']),
        'source': 'JobBKK' if x['Source'] == 'jobbkk' else x['Source'], 'url': x['Url']}


def for_seniors(title):
    return bool(re.search(r'เกษียณ|สูงวัย|วัยเก๋า|สูงอายุ', title)) and not CARE.search(title)


def collect():
    token = re.search(r'name="_token"[^>]*value="([^"]+)"', fetch('/job'))[1]
    form = {'_token': token, 'sort': 'latest'}
    functions = {f['value']: f['name'].strip(' /') for f in json.loads(fetch('/api/job/type', form))['data']}
    ads = {}
    # The site's "welcomes older workers" box, plus any other ad whose age range reaches 60.
    for want in ({'ApplicantTypeID': 2}, {'min_age': 60}):
        for row in pages('/api/job/filter', {**form, 'type': '/job/detail', **want}):
            ads[row['content']['allData']['JobAnnounceID']] = row['content']['allData']
    with ThreadPoolExecutor(3) as pool:  # 3 at a time to stay gentle on a public service
        details = pool.map(lambda i: fetch(f'/job/detail/{i}'), ads)
        jobs = [government_job(a, page, functions) for a, page in zip(ads.values(), details)]
    seen = set()
    for word in PARTNER_WORDS:
        for x in pages('/api/doepartner/filter', {**form, 'position': word}):
            if x['Url'] not in seen and str(x['Url']).startswith('https://') and for_seniors(x['PositionName']):
                seen.add(x['Url'])
                jobs.append(partner_job(x))
    today = NOW.date().isoformat()
    return [j for j in jobs if not j['expires'] or j['expires'] >= today]


def main():
    jobs = collect()
    old = json.loads(OUT.read_text('utf-8').split('=', 1)[1].rstrip(';\n'))['jobs'] if OUT.exists() else []
    aged = sum(j['ageMin'] is not None for j in jobs)
    # A site change usually shows up as missing jobs or missing ages. Keep the last good file then.
    if len(jobs) < max(10, len(old) * 0.4) or aged < len(jobs) * 0.5:
        sys.exit(f'STOPPED, old data kept: got {len(jobs)} jobs ({aged} with an age), last run had {len(old)}')
    jobs.sort(key=lambda j: j['posted'] or '', reverse=True)
    data = json.dumps({'updated': NOW.isoformat(timespec='minutes'), 'jobs': jobs}, ensure_ascii=False, indent=1)
    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix('.tmp')
    tmp.write_text('window.JOB_DATA = ' + data.replace('<', '\\u003c') + ';\n', 'utf-8')
    tmp.replace(OUT)
    before, now = {j['id'] for j in old}, {j['id'] for j in jobs}
    print(f"OK {len(jobs)} jobs, {sum(j['openings'] for j in jobs)} openings, {len(now - before)} new, {len(before - now)} gone")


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
    print('self-check passed')


if __name__ == '__main__':
    test() if '--test' in sys.argv else main()
