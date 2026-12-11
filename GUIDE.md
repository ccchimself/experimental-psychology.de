# How the new experimental-psychology.de runs itself

The homepage is one static page. It is rebuilt automatically every Monday night,
and within minutes after you upload a change to the repository, and then uploaded
to your ALL-INKL web space. You maintain almost nothing by hand.

## What updates automatically

| On the site | Comes from | What you do |
|---|---|---|
| Publications list | Your Word publication list (`content/List_of_publications.docx`) | Nothing; or upload a newer Word file when you like |
| New papers not yet in the Word list | ORCID and OpenAlex (added with a small “New” tag) | Nothing |
| DOIs, open-access links, citation counts per paper | OpenAlex and Crossref | Nothing |
| Citations, h-index, i10-index, citations per year | Google Scholar profile (once a week) | Nothing (see “Google Scholar” below if it is ever blocked) |
| Top-1 % / top-10 % papers, co-author countries, open-access share | OpenAlex | Nothing |
| Scientometrics section: citations, topic network, co-author network, world map | Google Scholar, OpenAlex (topics, countries) and your Word list (co-authors) | Nothing |
| Journal articles per year, number of co-authors | Your Word list | Nothing |
| Press and news | The department news feed on uni-bamberg.de (`/allgpsych/news/`) | Nothing, as long as the department posts the item there |
| Podcast | The Psychokalypse RSS feed | Nothing |
| Talks | “Invited presentations” and “Public symposiums” in the Word list | Nothing |
| Profile, projects, honours, roles, press kit | `content/homepage-content.xlsx` | Edit a row when something changes |
| Links on organisations, companies and journals | Tab *Links* (group `Organisations`) and the *link* column in *Editorial* | Add a row when a new organisation appears |
| `cv-short-CCC.pdf` (download) | Generated from the workbook (two pages) | Nothing |
| `cv-CCC.pdf` (download) | Your own `content/cv-CCC.pdf` if present, else generated from the workbook | Optional: upload your own PDF |
| `publications-CCC.pdf` (download) | Generated from the publication data, always current | Nothing |

If a source is down, the site keeps the last good data. Nothing is ever emptied.

## How it is set up

The weekly job runs on GitHub (repository `ccchimself/experimental-psychology.de`).
The finished page is uploaded by encrypted FTP (FTPS) to ALL-INKL.

Repository *Settings › Secrets and variables › Actions*:

| Tab | Name | Value |
|---|---|---|
| Secrets | `OPENALEX_API_KEY` | your free OpenAlex key |
| Secrets | `SFTP_HOST` | the ALL-INKL FTP server, e.g. `w013341f.kasserver.com` |
| Secrets | `SFTP_USER` | the FTP login |
| Secrets | `SFTP_PASSWORD` | the password of that FTP login |
| Secrets | `SERPAPI_KEY` | optional, see “Google Scholar” |
| Variables | `DEPLOY_TARGET` | `ftps` |
| Variables | `SFTP_DIR` | `.` for the live site (`neu` for a test folder) |

The names say “SFTP” for historical reasons; they are used for FTPS as well.
Your FTP login starts inside the domain folder `/experimental-psychology.de/`,
so `.` means the domain's main folder.

To run the job by hand: *Actions › Update and publish homepage › Run workflow*.

Old page names (ccc.html, cv_fulltrack.html, publications-…html, Impressum.html
and so on) are replaced by small forwarding pages. The upload never deletes
anything on the server, so `material_SOM.html`, `ccc_psyscope.html` and any
other old files you copy there stay untouched.

## PDF downloads

The site offers three PDFs, rebuilt on every run:

- **cv-short-CCC.pdf**: a two-page CV generated from the workbook (current and
  previous positions, education, selected honours, editorial roles, five
  selected publications). The old address `cv_shorttrack.html` forwards to it.

- **cv-CCC.pdf**: if `content/cv-CCC.pdf` exists, exactly that file is offered.
  Otherwise the CV is generated from the workbook (positions, education,
  honours, editorial roles, boards, memberships, projects, selected papers).
  A Word file `content/cv-CCC.docx` is also accepted and converted, but the
  layout and images of the Word file are not kept, so a PDF is the better choice.
  The repository is public: put only a CV there that may be public
  (no date of birth, no private details).
- **publications-CCC.pdf**: all publications, conference contributions and
  invited talks, numbered by category, with DOIs. To offer your own file
  instead, upload `content/publications-CCC.pdf`.

## Google Scholar

Google Scholar has no official interface. The job reads your public profile page
(`google_scholar_id` in `config.json`) once a week, which Google's rules for
automated access allow. Google sometimes blocks requests from cloud servers
such as GitHub. Then the job keeps the last numbers and the run summary says
“scholar: failed”.

If that happens regularly, add the free SerpApi service as a fallback:

1. Create a free account at serpapi.com (250 look-ups a month; the homepage
   needs about five).
2. Copy your API key from serpapi.com/manage-api-key.
3. In the repository add the secret `SERPAPI_KEY` with that key.

Until the first successful read, the “In numbers” block shows OpenAlex figures,
and the two Google Scholar facts in the profile show the values from the
workbook.

## OpenAlex profile

Citation counts per paper and the top-1 % figures come from your OpenAlex
author profile (A5057742743). If a paper is missing there, claim the profile
at openalex.org and add the paper's DOI (*Add works*). The next run picks it up.

## Settings (`config.json`)

- `google_scholar_id`: the `user=` part of your Google Scholar profile address.
- `auto_add_from_year`: papers found by ORCID/OpenAlex are only added
  automatically from this year on, to avoid importing old, wrongly attributed records.
- `require_orcid_for_new`: set to `true` to add only papers that are also in your
  ORCID record (stricter).
- `show_citations`: show or hide citation counts.
- `crossref_limit`: Crossref look-ups per run.
- `hosting`: which host the privacy page names (`allinkl`, `ionos` or `github`).

## Data protection

The privacy page says that a contract for commissioned data processing
(Art. 28 GDPR) exists with ALL-INKL (Members Area › Stammdaten ›
Auftragsverarbeitung).

## If something goes wrong

A red cross in the *Actions* tab means one run failed. The site stays as it
was. Open the run to see which step failed. The upload step ends with one
clear line, for example “Cannot reach the server” or “Login failed”, which
names the secret to check. Otherwise the cause is usually a temporarily
unavailable API, and the next run fixes itself. If the Word list cannot be read
(for example after a big layout change), the previous version is kept and the
summary says so.

## Local preview (optional)

```
pip install -r tools/requirements.txt
python tools/update.py      # or: python tools/update.py --offline
python tools/build.py
cd _site && python -m http.server 8000   # then open http://localhost:8000
```
