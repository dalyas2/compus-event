[![Tests](https://github.com/OWNER/compus-events/actions/workflows/tests.yml/badge.svg)](https://github.com/OWNER/compus-events/actions/workflows/tests.yml)

# Campus Events

## Local setup (Windows PowerShell)

From the repository root, run:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py runserver
```

The default database is SQLite. Set `DATABASE_URL` in `.env` to use another
database, and replace the example `SECRET_KEY` before deployment.

`npm run build` runs Django's system checks and collects static assets for deployment.
