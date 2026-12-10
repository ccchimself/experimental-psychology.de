# How the new experimental-psychology.de runs itself

The homepage is one static page, rebuilt automatically every Monday (and within
minutes after you upload a change) and uploaded to your IONOS web space.
You maintain almost nothing by hand.

## What updates automatically

| On the site | Comes from | What you do |
|---|---|---|
| Publications list | Your Word publication list (`content/List_of_publications.docx`) | Nothing; or upload a newer Word file when you like |
| New papers not yet in the Word list | ORCID and OpenAlex (added with a small “New” tag) | Nothing |
| DOIs, open-access links, citation counts | OpenAlex and Crossref | Nothing |
| Press and news | The department news feed on uni-bamberg.de (`/allgpsych/news/`) | Nothing, as long as the department posts the item there |
| Podcast | The Psychokalypse RSS feed | Nothing |
| Talks | “Invited presentations” and “Public symposiums” in the Word list | Nothing |
| Profile, projects, honours, roles, press kit | `content/homepage-content.xlsx` | Edit a row when something changes |

If a source is down, the site keeps the last good data. Nothing is ever emptied.

## One-time setup (about 30 minutes)

The weekly job runs on GitHub. The finished page is uploaded to your IONOS web
space, so the site stays at www.experimental-psychology.de and nothing changes
at your domain or your email.

**1. GitHub repository.** A free GitHub account and a repository, for example
`experimental-psychology.de`. It can be private. Upload the folder with GitHub
Desktop, or let Claude do it once GitHub is connected to Claude. (Finder and
Explorer hide the folder `.github`, which holds the weekly job; a plain browser
upload can miss it.)

**2. OpenAlex key** (for DOIs and citation counts). Free account at openalex.org,
then in the repository: *Settings › Secrets and variables › Actions › Secrets ›
New repository secret*, name `OPENALEX_API_KEY`.

Optional: an ORCID public API client (orcid.org › your name › Developer tools)
gives a higher quota. Store its two values as `ORCID_CLIENT_ID` and
`ORCID_CLIENT_SECRET`.

**3. IONOS access for the upload.** In your IONOS account open *Hosting*, then
the tile *SFTP & SSH › Verwalten*. Note the **server** (for example
`access123456789.webspace-data.io`) and the **user name** (for example
`u12345678`). Use that account's password, or better create a separate SFTP user
for GitHub with its own password, so you can revoke it independently.

**4. Tell GitHub where to upload.** In the repository: *Settings › Secrets and
variables › Actions*.

| Tab | Name | Value |
|---|---|---|
| Secrets | `SFTP_HOST` | the IONOS server |
| Secrets | `SFTP_USER` | the IONOS SFTP user name |
| Secrets | `SFTP_PASSWORD` | its password |
| Variables | `DEPLOY_TARGET` | `sftp` |
| Variables | `SFTP_DIR` | `neu` (a test folder for the first run) |

**5. First run.** It starts with the upload of the code, or via *Actions ›
Update and publish homepage › Run workflow*. After two to three minutes the
test version is at www.experimental-psychology.de/neu/ (if your domain points
to the main folder of the web space; otherwise below that folder).

**6. Go live.** Change the variable `SFTP_DIR` to `.` (a single dot: the start
folder of the SFTP user, which is the main folder of the web space; if your
domain points to a sub-folder, enter that folder's name instead) and press
*Run workflow* again. The new
`index.html` replaces the old one. The old pages (ccc.html, cv_fulltrack.html,
publications-…html, Impressum.html and so on) are replaced by small forwarding
pages, so old links and search results land in the right section.
`material_SOM.html` and `ccc_psyscope.html` stay exactly as they are, because
published papers may link to them. Nothing on the server is ever deleted;
afterwards you can remove the test folder `neu` with an SFTP program.

**7. Data protection.** The privacy page says that a contract for commissioned
data processing (Art. 28 GDPR) exists with IONOS. IONOS provides it online in
your customer account; please make sure it is concluded.

**Alternative: GitHub hosts the page.** Leave `DEPLOY_TARGET` unset, choose
*Settings › Pages › Source: GitHub Actions*, make the repository public, point
the domain to GitHub (A records 185.199.108.153, .109.153, .110.153,
.111.153; CNAME `www` to *your-name*.github.io) and set `"hosting": "github"` in
`config.json` so the privacy page names GitHub instead of IONOS.

## Let ORCID fill itself

The more complete your ORCID record, the less you ever touch the publication list.

1. **Crossref auto-update.** When a paper with a DOI lists your ORCID iD,
   Crossref asks for permission to add it. Accept the request in your ORCID
   inbox (bell icon) once and choose “allow auto-updates”. Most publishers
   now collect ORCID iDs at submission, so new papers then arrive by themselves.
2. **DataCite** does the same for OSF/Zenodo datasets and preprints: accept its
   inbox request too.
3. **Fill the gaps once.** ORCID › Works › *Add* › *Search & link*:
   run the **Scopus to ORCID** and **Crossref Metadata Search** wizards. For
   German book chapters without DOI, *Add manually* or import a BibTeX file
   exported from EndNote.
4. **Funding and distinctions** (optional). Grants and honours you add in ORCID
   (*Funding*, *Distinctions*) are fetched too. They are stored in `data/orcid.json`;
   tell me if you want them shown automatically on the site.

OpenAlex also finds new papers without ORCID, from Crossref and repositories.
Anything it attributes to you wrongly can be hidden (see below).

## Everyday tasks

| You want to… | Do this |
|---|---|
| Add a paper | Nothing. It appears once ORCID or OpenAlex knows it. When you next update your Word list, upload it to `content/` under the same file name |
| Add a press item | If the department posts it on the uni news page, nothing. Otherwise add a row in the **Press** tab |
| Add a talk | It comes with the Word list. For a talk not yet in the list, use **Talks extra** |
| Add a project, honour, editorial role or board | One row in **Projects**, **Honours**, **Editorial** or **Boards** |
| Change the biography or statement | **Profile** tab (`bio`, `statement`, `intro`); a blank line in `bio` starts a new paragraph |
| Hide a wrong paper or press item | Put its DOI, its URL or part of its title into the **Hide** tab |
| Change the key publications | **Selected** tab (part of the title is enough) |

To upload a changed workbook or Word file: open the repository, go to the
`content` folder, choose *Add file › Upload files*, drop the file (same name)
and press *Commit changes*. The site updates a few minutes later.

**Working in Google Sheets instead of Excel?** Import the workbook into Google
Sheets (File › Import). Then use Share › “Anyone with the link: Viewer”. Put
`https://docs.google.com/spreadsheets/d/YOUR-SHEET-ID/export?format=xlsx`
into `config.json` as `content_workbook_url`. From then on edits in the sheet
appear after the next weekly run, or right away if you press *Run workflow*.

Everything in the repository and in a shared sheet is public. Keep internal
figures (for example grant amounts) out of it.

## Settings (`config.json`)

- `auto_add_from_year`: papers found by ORCID/OpenAlex are only added
  automatically from this year on, to avoid importing old, wrongly attributed records.
- `require_orcid_for_new`: set to `true` to add only papers that are also in your
  ORCID record (stricter).
- `show_citations`: show or hide citation counts.
- `crossref_limit`: Crossref look-ups per run.

## If something goes wrong

A red cross in the *Actions* tab means one run failed. The site stays as it
was. “Login failed” in the upload step means the IONOS server, user name or
password in the secrets does not match. Open the run to see which step failed. Most often the cause is a
temporarily unavailable API, and the next run fixes itself. If the Word list
cannot be read (for example after a big layout change), the previous version
is kept and the summary says so.

## Local preview (optional)

```
pip install -r tools/requirements.txt
python tools/update.py      # or: python tools/update.py --offline
python tools/build.py
cd _site && python -m http.server 8000   # then open http://localhost:8000
```
