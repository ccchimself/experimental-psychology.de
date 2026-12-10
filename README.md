# experimental-psychology.de

Personal homepage of Prof. Dr. Claus-Christian Carbon (University of Bamberg).
A static one-page site that rebuilds itself every week from his Word publication
list, a content workbook, ORCID, OpenAlex, Crossref and two RSS feeds.

**Maintenance guide: [GUIDE.md](GUIDE.md)**

```
content/          what you edit: homepage-content.xlsx, List_of_publications.docx
config.json       ORCID iD, OpenAlex author ID, feeds, options
tools/            update.py (fetch + merge), build.py (render), upload.sh (SFTP to IONOS), publist.py, workbook.py
templates/        page templates (Jinja2)
assets/           CSS, JS, self-hosted fonts (OFL), images, press portrait
data/             generated data, committed by the weekly run (do not edit)
.github/workflows update-and-publish.yml (weekly run + upload to IONOS via SFTP, or GitHub Pages)
```

Design: black on white with one International Klein Blue accent. Jost for display, Newsreader for text.
No cookies, no tracking, no third-party requests at page load.
