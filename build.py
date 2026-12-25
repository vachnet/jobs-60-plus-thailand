"""Write the jobs as plain HTML for visitors without scripts, search engines and AI tools.

collect.py calls publish(). It fills the marked parts of index.html and writes one page per job (jobs/),
per province (province/), per kind of work (work/) and per employer (employer/), plus sitemap.xml and llms.txt.
"""
import hashlib, html, json, re, shutil, statistics, urllib.parse
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
SITE = 'https://vachnet.github.io/jobs-60-plus-thailand/'
SOURCE = 'https://xn--72c5abh2bf8icw0m9d.doe.go.th/job'
MIN_LIST = 3  # a list page with fewer jobs than this says too little to be worth a visit
UNITS = {'ชั่วโมง': 'HOUR', 'วัน': 'DAY', 'เดือน': 'MONTH'}
CONTRACTS = {'ประจำ': 'FULL_TIME', 'พาร์ทไทม์': 'PART_TIME', 'ชั่วคราว': 'TEMPORARY'}
WORK_PAGES = {'ขายและจัดเรียงสินค้า': 'sell', 'บริการลูกค้า': 'service', 'อาหารและเครื่องดื่ม': 'food', 'ขับรถ แม่บ้าน รปภ.': 'drive',
              'โรงงาน ช่าง คนสวน': 'craft', 'คลังสินค้า': 'store', 'งานสำนักงาน': 'office'}


def thai_date(d):
    y, m, d = map(int, d[:10].split('-'))
    return f"{d} {'ม.ค. ก.พ. มี.ค. เม.ย. พ.ค. มิ.ย. ก.ค. ส.ค. ก.ย. ต.ค. พ.ย. ธ.ค.'.split()[m - 1]} {y + 543}"


def facts(j):
    """One line of plain facts about a job, the same wording as the cards in index.html."""
    return ', '.join(filter(None, [j['employer'], ' '.join(j['provinces']) or 'ไม่ระบุสถานที่', pay_text(j), age_text(j), j['contract'],
                                   f"รับ {j['openings']:,} คน", j['expires'] and 'ปิดรับ ' + thai_date(j['expires'])]))


def questions(jobs, updated):
    """Common questions, answered from this run's data only."""
    top = lambda values, n: ', '.join(f'{k} ({c} งาน)' for k, c in Counter(values).most_common(n))
    pays = []
    for unit in ('ชั่วโมง', 'วัน', 'เดือน'):
        if p := [j['payMin'] for j in jobs if j['payUnit'] == unit]:
            pays.append(f'งานราย{unit}ค่ากลาง {statistics.median(p):,.0f} บาท (ต่ำสุด {min(p):,.0f} สูงสุด {max(p):,.0f} จาก {len(p)} งาน)')
    openings = sum(j['openings'] for j in jobs)
    return [
        ('อายุ 60 ปีขึ้นไป ทำงานอะไรได้บ้าง', f"ข้อมูลวันที่ {thai_date(updated)} มี {len(jobs)} ประกาศที่รับคนอายุ 60 ปีขึ้นไป เปิดรับรวม {openings:,} คน กลุ่มงานที่พบมากที่สุดคือ {top([j['function'] for j in jobs], 5)}"),
        ('จังหวัดไหนมีงานผู้สูงอายุมากที่สุด', f"จังหวัดที่มีประกาศมากที่สุดคือ {top([p for j in jobs for p in j['provinces']], 5)} บริษัทใหญ่บางแห่งลงประกาศที่กรุงเทพฯ แต่รับหลายสาขา จึงควรโทรถามสาขาใกล้บ้าน"),
        ('งานผู้สูงอายุได้ค่าจ้างเท่าไร', f"ค่าจ้างเริ่มต้นในประกาศ: {', '.join(pays)}"),
        ('สมัครงานอย่างไร เสียค่าใช้จ่ายไหม', 'กดปุ่ม "ดูประกาศต้นฉบับและสมัคร" ในงานที่สนใจ แล้วติดต่อนายจ้างตามประกาศ การหางานผ่านกรมการจัดหางานไม่มีค่าใช้จ่าย ถ้ามีคนขอเงินค่าสมัคร อย่าโอน และแจ้งสายด่วน 1694'),
        ('ข้อมูลงานมาจากไหน', 'มาจากเว็บไทยมีงานทำ ของกรมการจัดหางาน และเว็บพันธมิตร เช่น JobBKK ทุกงานมีลิงก์ไปยังประกาศต้นฉบับ เว็บนี้ไม่ใช่เว็บของหน่วยงานรัฐ'),
    ]


def fill(page, name, content):
    """Replace what sits between <!--name:start--> and <!--name:end-->."""
    page, n = re.subn(rf'(<!--{name}:start-->).*?(<!--{name}:end-->)', lambda m: m[1] + content + m[2], page, flags=re.S)
    if n != 1:
        raise RuntimeError(f'index.html needs exactly one {name} marker, found {n}')
    return page


def write(path, content):
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(content, 'utf-8')
    tmp.replace(path)


def safe_url(j):
    return j['url'] if j['url'].startswith('https://') else SITE


def render(page, jobs, updated, lists):
    e, faq = html.escape, questions(jobs, updated)
    # Google allows JobPosting markup only on a page about one job, so this list uses ItemList.
    graph = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': SITE + '#site', 'url': SITE, 'name': 'งานวัย 60+', 'inLanguage': 'th'},
        {'@type': 'CollectionPage', 'url': SITE, 'name': 'งานผู้สูงอายุ 60 ปีขึ้นไปทั่วไทย', 'inLanguage': 'th', 'dateModified': updated,
         'isPartOf': {'@id': SITE + '#site'}, 'isBasedOn': SOURCE, 'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(jobs), 'itemListElement': [
             {'@type': 'ListItem', 'position': i, 'name': f"{j['title']} - {j['employer']}", 'url': link(f"jobs/{j['id']}.html")} for i, j in enumerate(jobs, 1)]}},
        {'@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faq]}]}
    page = fill(page, 'data', json_ld(graph))
    page = fill(page, 'total', f"มี {len(jobs)} งาน เปิด⁠รับ {sum(j['openings'] for j in jobs):,} คน")
    page = fill(page, 'updated', f'อัปเดต {thai_date(updated)} เวลา {updated[11:16]} น.')
    page = fill(page, 'faq', ''.join(f'<details><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q, a in faq))
    ranked = sorted(lists.items(), key=lambda x: -len(x[1][1]))
    links = lambda folder, extra: '<ul class="lists">' + ''.join(
        f'<li><a href="{urllib.parse.quote(p)}">{e(h.replace(extra, ""))} ({len(g)})</a></li>' for p, (h, g) in ranked if p.startswith(folder)) + '</ul>'
    page = fill(page, 'links', f'<h3>งานผู้สูงอายุแยกตามจังหวัด</h3>{links("province", "งานผู้สูงอายุ ")}<h3>แยกตามประเภทงาน</h3>{links("work", " สำหรับวัย 60+")}'
                               f'<details><summary>นายจ้างที่มีประกาศรับวัย 60+ มากกว่า 1 งาน</summary>{links("employer", "งานวัย 60+ ที่ ")}</details>')
    return fill(page, 'jobs', job_list(jobs))


def link(path):
    return SITE + urllib.parse.quote(path)


def json_ld(data):
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('<', '\\u003c') + '</script>'


def page(path, title, description, body, data=None):
    e, up = html.escape, '../' * path.count('/')
    return f'''<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{link(path)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="th_TH">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{link(path)}">
<meta property="og:image" content="{SITE}images/share.jpg">
<link rel="stylesheet" href="{up}site.css">
{json_ld(data) if data else ''}
</head>
<body>
<nav class="site wrap" aria-label="เมนูหลัก"><a href="{up}index.html">งานวัย 60+</a><div class="sizes" role="group" aria-label="ขนาดตัวอักษร"><button type="button" value="1" aria-label="ตัวอักษรปกติ">ก</button><button type="button" value="2" aria-label="ตัวอักษรใหญ่">ก</button><button type="button" value="3" aria-label="ตัวอักษรใหญ่มาก">ก</button></div></nav>
<main class="page wrap">
{body}
</main>
<footer class="wrap"><p><a href="{up}index.html#find">ดูงานทั้งหมด</a> · <a href="{up}prepare.html">เตรียมตัวสมัคร</a> · <a href="{up}rights.html">สิทธิของคุณ</a></p><p>หน้านี้ไม่ใช่เว็บของหน่วยงานรัฐ งานอาจเต็มหรือปิดรับก่อนกำหนด โปรดถามนายจ้างก่อนเดินทาง</p></footer>
<script src="{up}site.js"></script>
</body>
</html>
'''


def posting(j):
    """Google's JobPosting markup, or None when a required part is missing from the ad."""
    if not (j['posted'] and j['provinces'] and j['description']) or j['source'] == 'ThaiJobsGov':
        return None
    data = {'@context': 'https://schema.org', '@type': 'JobPosting', 'title': j['title'], 'description': html.escape(j['description']).replace('\n', '<br>'),
            'datePosted': j['posted'], 'employmentType': CONTRACTS[j['contract']], 'directApply': False, 'totalJobOpenings': j['openings'] or 1,
            'hiringOrganization': {'@type': 'Organization', 'name': j['employer']},
            'identifier': {'@type': 'PropertyValue', 'name': j['source'], 'value': j['id']},
            'jobLocation': [{'@type': 'Place', 'address': {'@type': 'PostalAddress', 'addressRegion': p, 'addressCountry': 'TH',
                             **({'addressLocality': j['district']} if j['district'] and len(j['provinces']) == 1 else {})}} for p in j['provinces']]}
    if j['expires']:
        data['validThrough'] = j['expires'] + 'T23:59:59+07:00'
    if j['payMin']:
        amount = {'minValue': j['payMin'], 'maxValue': j['payMax']} if j['payMax'] else {'value': j['payMin']}
        data['baseSalary'] = {'@type': 'MonetaryAmount', 'currency': 'THB', 'value': {'@type': 'QuantitativeValue', **amount, 'unitText': UNITS[j['payUnit']]}}
    return data


def pay_text(j):
    return f"{j['payMin']:,.0f}{'-' + format(j['payMax'], ',.0f') if j['payMax'] else ''} บาท/{j['payUnit']}" if j['payMin'] else 'ค่าจ้างตามตกลง'


def age_text(j):
    return j['ageNote'] if j['ageMin'] is None else f"อายุ {j['ageMin']}{'-' + str(j['ageMax']) if (j['ageMax'] or 0) > j['ageMin'] else ''} ปี{'' if j['ageMax'] else 'ขึ้นไป'}"


def job_page(j, pages):
    e, where = html.escape, ' '.join(j['provinces']) or 'ไม่ระบุสถานที่'
    rows = [('อายุที่รับ', age_text(j)), ('สถานที่', f"{j['district']} {where}".strip()), ('เวลา', j['hours'] and j['hours'].replace('-', ' ถึง ') + ' น.'),
            ('สัญญาจ้าง', j['contract']), ('จำนวนที่รับ', f"{j['openings']:,} คน"), ('วุฒิ', j['education']),
            ('ลักษณะงาน', 'ประกาศระบุว่า: ' + ', '.join(j['work']) if j['work'] else 'ประกาศไม่ได้บอกว่างานหนักแค่ไหน ควรถามนายจ้าง'),
            ('ลงประกาศ', j['posted'] and thai_date(j['posted'])), ('ปิดรับ', j['expires'] and thai_date(j['expires']))]
    line = 'https://social-plugins.line.me/lineit/share?' + urllib.parse.urlencode({'url': link(f"jobs/{j['id']}.html"), 'text': 'งานวัย 60+: ' + j['title']})
    report = 'https://github.com/vachnet/jobs-60-plus-thailand/issues/new?' + urllib.parse.urlencode({'title': f"แจ้งปัญหาประกาศ {j['id']}"})
    aloud = '. '.join(filter(None, [j['title'], facts(j), j['description']]))
    body = f'''<h1>{e(j['title'])}</h1>
<p class="lead">{e(j['employer'])}</p>
<p class="pay">{e(pay_text(j))}</p>
<div class="btns" data-job="{e(j['id'])}" data-title="{e(j['title'])}" data-read="{e(aloud)}"><a class="btn main" target="_blank" rel="noopener" href="{e(safe_url(j))}">ดูประกาศต้นฉบับและสมัคร</a><a class="btn" target="_blank" rel="noopener" href="{e(line)}">ส่งทาง LINE</a></div>
<table>{''.join(f'<tr><th scope="row">{e(k)}</th><td>{e(v)}</td></tr>' for k, v in rows if v)}</table>
{f'<h2>รายละเอียดงาน</h2><p class="text">{e(j["description"])}</p>' if j['description'] else ''}
{f'<h2>สวัสดิการ</h2><p class="text">{e(j["welfare"])}</p>' if j['welfare'] else ''}
<h2>ก่อนสมัคร</h2>
<p>โทรถามนายจ้างก่อนเดินทาง ดู<a href="../prepare.html">คำถามที่ควรถาม</a> และ<a href="../rights.html">สิทธิของคนทำงานวัย 60+</a> ถ้ามีคนขอเงินค่าสมัคร อย่าโอน และโทร <a href="tel:1694">1694</a></p>
<p>อ้างอิง: <a target="_blank" rel="noopener" href="{e(safe_url(j))}">ประกาศต้นฉบับจาก {e(j['source'])}</a></p>
<p><a target="_blank" rel="noopener" href="{e(report)}">แจ้งว่าข้อมูลหน้านี้ผิดหรืองานเต็มแล้ว</a> (ต้องมีบัญชี GitHub)</p>
{'<h2>ดูงานอื่น</h2><p>' + ' · '.join(f'<a href="../{urllib.parse.quote(p)}">{e(t)}</a>' for p, t in pages) + '</p>' if pages else ''}'''
    return page(f"jobs/{j['id']}.html", f"{j['title']} {where} รับอายุ 60 ปีขึ้นไป | งานวัย 60+", facts(j), body, posting(j))


def groups(jobs):
    """List pages worth making: {path: (heading, jobs)}."""
    found = {}
    for j in jobs:
        for p in j['provinces']:
            found.setdefault(f'province/{p}.html', (f'งานผู้สูงอายุ {p}', []))[1].append(j)
        if j['kind'] in WORK_PAGES:
            found.setdefault(f"work/{WORK_PAGES[j['kind']]}.html", (f"งาน{j['kind']} สำหรับวัย 60+", []))[1].append(j)
        code = hashlib.md5(j['employer'].encode()).hexdigest()[:8]
        found.setdefault(f'employer/{code}.html', (f"งานวัย 60+ ที่ {j['employer']}", []))[1].append(j)
    return {path: g for path, g in found.items() if len(g[1]) >= (2 if path.startswith('employer') else MIN_LIST)}


def job_list(jobs, up=''):
    e = html.escape
    return '\n'.join(f'<li class="job"><h3><a href="{up}jobs/{e(j["id"])}.html">{e(j["title"])}</a></h3><p>{e(facts(j))}</p>'
                     f'<p>อ้างอิง: <a href="{e(safe_url(j))}">ประกาศต้นฉบับ {e(j["source"])}</a></p></li>' for j in jobs)


def list_page(path, heading, jobs, updated):
    openings, pays = sum(j['openings'] for j in jobs), [j['monthly'] for j in jobs if j['monthly']]
    lead = f"ข้อมูลวันที่ {thai_date(updated)} มี {len(jobs)} ประกาศที่รับคนอายุ 60 ปีขึ้นไป เปิดรับรวม {openings:,} คน"
    if len(pays) >= 3:
        lead += f' รายได้ค่ากลางประมาณ {statistics.median(pays):,.0f} บาทต่อเดือน ถ้าทำเต็มเวลา'
    data = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'url': link(path), 'name': heading, 'inLanguage': 'th', 'dateModified': updated,
            'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(jobs), 'itemListElement': [
                {'@type': 'ListItem', 'position': i, 'name': j['title'], 'url': link(f"jobs/{j['id']}.html")} for i, j in enumerate(jobs, 1)]}}
    body = f'<h1>{html.escape(heading)}</h1><p class="lead">{html.escape(lead)}</p><ul class="jobs">{job_list(jobs, "../")}</ul>'
    return page(path, f'{heading} | งานวัย 60+', lead, body, data)


def publish(jobs, updated):
    lists = groups(jobs)
    for folder in ('jobs', 'province', 'work', 'employer'):  # written fresh each run, so closed jobs disappear
        shutil.rmtree(ROOT / folder, ignore_errors=True)
        (ROOT / folder).mkdir()
    for j in jobs:
        write(ROOT / 'jobs' / f"{j['id']}.html", job_page(j, [(p, h) for p, (h, g) in lists.items() if j in g]))
    for path, (heading, group) in lists.items():
        write(ROOT / path, list_page(path, heading, group, updated))
    index = ROOT / 'index.html'
    write(index, render(index.read_text('utf-8'), jobs, updated, lists))
    urls = ['', 'rights.html', 'prepare.html', *lists, *(f"jobs/{j['id']}.html" for j in jobs)]
    write(ROOT / 'sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + '\n'.join(f'<url><loc>{link(u)}</loc>{"" if u in ("rights.html", "prepare.html") else f"<lastmod>{updated}</lastmod>"}</url>' for u in urls) + '\n</urlset>\n')
    name = lambda j: re.sub(r'[\[\]\n]', ' ', j['title'])
    write(ROOT / 'llms.txt', f"""# งานวัย 60+ (Jobs in Thailand for people aged 60 and over)

> รวมประกาศงานทั่วไทยที่รับคนอายุ 60 ปีขึ้นไป ข้อมูลเมื่อ {updated} มี {len(jobs)} งาน ที่มา: ไทยมีงานทำ กรมการจัดหางาน และเว็บพันธมิตร
> Free, unofficial index of Thai job ads open to ages 60+. Every job links to its original ad, where people apply. Jobs may close at any time.

- [เว็บไซต์ / Website]({SITE})
- [สิทธิของคนทำงานวัย 60+]({SITE}rights.html)
- [คำถามก่อนสมัครและตัวช่วยทำประวัติย่อ]({SITE}prepare.html)

## คำถามที่พบบ่อย

""" + '\n\n'.join(f'### {q}\n{a}' for q, a in questions(jobs, updated)) + '\n\n## งานที่เปิดรับ\n\n'
          + '\n'.join(f'- [{name(j)}]({safe_url(j)}): {facts(j)}' for j in jobs) + '\n')
