# งานวัย 60+ (Jobs for people aged 60+ in Thailand)

**เว็บ / Site:** https://vachnet.github.io/jobs-60-plus-thailand/

รวมประกาศงานทั่วไทยที่รับคนอายุ 60 ปีขึ้นไป กรองได้ตามจังหวัด ประเภทงาน อายุ ค่าจ้าง สัญญาจ้าง และวุฒิ

A single-page site listing Thai job ads that accept people aged 60 and over, with filters for province, job function, age, pay, contract and education.

## How it works

- `collect.py` finds the jobs and writes `data/jobs.js`. It needs Python 3.11 or newer and no packages.
- `build.py` turns them into pages: the marked parts of `index.html`, one page per job, province, kind of work and employer, plus `llms.txt` and `sitemap.xml`. `collect.py` calls it.
- `index.html`, `site.css` and `site.js` are the website. `rights.html` and `prepare.html` are written by hand.
- Saved jobs, text size and the resume stay in the visitor's browser.

```bash
python3.11 collect.py --test
```

```bash
python3.11 collect.py
```

Collect and upload to GitHub in one step. It uploads only job data, and stops if there are unfinished design edits:

```bash
./refresh.sh
```

Once a week, read the text of every ad instead of only the newest (15 to 20 minutes):

```bash
python3.11 collect.py --full
```

If a run finds far fewer jobs than the last one, it stops and keeps the old data.

## Data

Job ads come from [ไทยมีงานทำ](https://xn--72c5abh2bf8icw0m9d.doe.go.th/job), Department of Employment, its partner feed, and [ThaiJobsGov](https://www.thaijobsgov.com/) (facts about local-government posts for people aged 60+). The ads belong to their owners. This is not a government website. Phone numbers, emails and contact names are removed; each job links to the original ad.

- Monthly pay for daily and hourly jobs is an estimate: 26 days a month, 8 hours a day.
- "May have a branch near you" is a guess based on ads with 10 or more openings in Bangkok.
- Ads can be filled or changed before the next refresh. Call the employer first.

Photos: Unsplash, [Unsplash License](https://unsplash.com/license); photographers are credited in the page footer.

Font: IBM Plex Sans Thai Looped, [SIL Open Font License](fonts/OFL.txt).

## License

Code: [MIT](LICENSE). It does not cover the job ads, photos or font, which keep the terms above.
