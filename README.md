# Reddit Archive App

A local web app for archiving media from visible Reddit users and subreddits.

> Local-first Reddit media downloader with browser mode, target lists, TXT import/export, sorting, time filters, and download controls.

## Features

- Local browser-based web interface
- Add Reddit users and subreddits manually
- Import users/subreddits from `.txt`
- Export users/subreddits to `.txt`
- Search inside target lists
- Remove individual targets
- Remove all users or all subreddits
- Sort by:
  - Best
  - Hot
  - New
  - Top
  - Rising
- Top time filters:
  - Today
  - Last 7 days
  - Last 30 days
  - This year
  - All time
- Browser mode via Playwright
- Optional Reddit browser login session
- Download images, GIFs, and videos where technically available
- Stop buttons for browser mode and gallery-dl mode
- Optional metadata saving
- Local SQLite storage

## Important Disclaimer

This app does **not** bypass private subreddits, paywalls, access restrictions, authentication requirements, or platform protections.

It only downloads content that is publicly visible or normally visible to your local browser session.

You are responsible for respecting applicable laws, platform terms, copyright, creator rights, and privacy expectations.

## Requirements

- Windows recommended
- Python 3.12
- Internet connection
- PowerShell or CMD

## Quick Start

Download or clone the repository.

```powershell
git clone https://github.com/YOUR-USERNAME/reddit-archive-app.git
cd reddit-archive-app
.\run.bat
```

Then open:

```txt
http://127.0.0.1:8787
```

The first start installs dependencies and Playwright Chromium.

## Manual Setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
```

## Browser Login

For NSFW or account-visible content:

1. Click **Reddit Login öffnen**
2. Log in inside the opened Chromium window
3. Close the Chromium window
4. Click **Session prüfen**
5. Start **Browser-Modus**

The local browser session is stored in:

```txt
browser-profile/
```

This folder is ignored by Git.

## TXT Import Format

One entry per line.

Users:

```txt
username1
u/username2
https://www.reddit.com/user/username3
```

Subreddits:

```txt
subreddit1
r/subreddit2
https://www.reddit.com/r/subreddit3
```

Lines starting with `#` are ignored.

## Project Structure

```txt
reddit-archive-app/
├── app/
│   ├── main.py
│   ├── database.py
│   ├── downloader.py
│   ├── browser_downloader.py
│   ├── reddit_url.py
│   ├── templates/
│   │   └── index.html
│   └── static/
│       ├── app.js
│       └── style.css
├── data/
│   └── .gitkeep
├── downloads/
│   └── .gitkeep
├── browser-profile/
│   └── .gitkeep
├── requirements.txt
├── run.bat
├── LICENSE
├── DISCLAIMER.md
├── SECURITY.md
└── CONTRIBUTING.md
```

## Runtime Data

These folders are generated locally and should not be committed:

```txt
data/
downloads/
browser-profile/
.venv/
```

## Notes

`gallery-dl` mode can hit Reddit API rate limits without OAuth credentials. Browser mode is usually more practical for normal local browsing sessions.

## License

MIT
