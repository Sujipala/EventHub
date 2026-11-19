# Deployment & GitHub

> Free-tier terms change often. Check each provider's current limits before relying on them.

## A. Upload to GitHub
```bash
cd eventhub
git init
git add .                      # .gitignore already excludes .env, db.sqlite3, media/, staticfiles/
git status                     # confirm .env is NOT listed
git commit -m "Initial commit: EventHub - Local Event & Festival Aggregator"
git branch -M main
# create an empty repository on github.com (no README), then:
git remote add origin https://github.com/<your-username>/eventhub.git
git push -u origin main
```
Tips for a portfolio repo: add screenshots (`python scripts/capture_screenshots.py`), pin the repo, add a short GIF of the register → ticket → check-in flow, and keep commits small and descriptive from now on.

## B. Production checklist (any host)
1. `DJANGO_DEBUG=False`, a long random `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS=yourdomain`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://yourdomain`.
2. PostgreSQL via the `DB_*` variables.
3. `python manage.py migrate` and `python manage.py collectstatic --noinput` (WhiteNoise serves static files).
4. Start with `gunicorn config.wsgi --log-file -` (a `Procfile` is included).
5. Create the admin: `python manage.py createsuperuser`. **Do not run `seed_demo` in production** (it creates known passwords).
6. `python manage.py check --deploy`.

## C. Option 1 - Render (web service + free PostgreSQL)
1. Push the repo to GitHub. On render.com: **New → PostgreSQL** (free plan), copy the connection values.
2. **New → Web Service** → connect the repo.
   * Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
   * Start command: `gunicorn config.wsgi`
3. Environment variables: everything from section B plus `DB_ENGINE=postgres`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, and `DJANGO_SERVE_MEDIA=True` for a demo.
4. Open the shell (or run a one-off job) → `python manage.py createsuperuser`.

**Caveats:** free web services sleep when idle (first request is slow) and the free database may expire after a period - export a backup before demos. The disk is ephemeral, so uploaded posters disappear on redeploy; for lasting images use object storage with a free tier (e.g. Cloudinary or S3-compatible storage via `django-storages`), which is an extra integration not included here.

## D. Option 2 - PythonAnywhere (free beginner account)
1. Upload/clone the repo, create a virtualenv, `pip install -r requirements.txt`.
2. Use the free MySQL/SQLite option (SQLite works out of the box: leave `DB_ENGINE=sqlite`).
3. *Web* tab → add a manual-config Django app, point the WSGI file to `config.wsgi`, set env vars in the WSGI file (or a `.env`), add static mapping `/static/ → <project>/staticfiles` and media mapping `/media/ → <project>/media` (this gives persistent uploads without `DJANGO_SERVE_MEDIA`).
4. Run `migrate`, `collectstatic`, `createsuperuser` in a Bash console and reload the app.
(Free accounts allow outbound HTTP only to an allow-list; password-reset emails via SMTP may need a paid account, so keep the console backend or skip reset in the demo.)

## E. Option 3 - run it on your laptop for the viva
The simplest, most reliable demo: `python manage.py migrate && python manage.py seed_demo && python manage.py runserver`.
