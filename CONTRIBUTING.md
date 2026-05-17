# Contributing

Contributions are welcome.

## Development Setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
```

Open:

```txt
http://127.0.0.1:8787
```

## Guidelines

- Keep the app local-first.
- Do not add features that bypass access restrictions.
- Keep generated data out of Git.
- Prefer clear logs and user-facing error messages.
