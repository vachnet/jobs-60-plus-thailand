# งานวัย 60+ (Jobs for people aged 60+ in Thailand)

**เว็บ / Site:** https://vachnet.github.io/jobs-60-plus-thailand/

รวมประกาศงานทั่วไทยที่รับคนอายุ 60 ปีขึ้นไป กรองได้ตามจังหวัด ประเภทงาน อายุ ค่าจ้าง สัญญาจ้าง และวุฒิ

A single-page site listing Thai job ads that accept people aged 60 and over, with filters for province, job function, age, pay, contract and education.

## How it works

- `collect.py` reads job ads and writes `data/jobs.js`. It needs Python 3.11 or newer and no packages.
- `index.html` shows them. Open it directly in a browser; there is nothing to build.

```bash
python3.11 collect.py --test
```

```bash
python3.11 collect.py
```

If a run finds far fewer jobs than the last one, it stops and keeps the old data.

## Data

Job ads come from [ไทยมีงานทำ](https://xn--72c5abh2bf8icw0m9d.doe.go.th/job), Department of Employment, and its partner feed. The ads belong to their owners. This is not a government website. Phone numbers, emails and contact names are removed; each job links to the original ad.

- Monthly pay for daily and hourly jobs is an estimate: 26 days a month, 8 hours a day.
- "May have a branch near you" is a guess based on ads with 10 or more openings in Bangkok.
- Ads can be filled or changed before the next refresh. Call the employer first.

Fonts: Noto Sans Thai and Noto Serif Thai, [SIL Open Font License](fonts/OFL.txt).
