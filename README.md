# 🎪 EventHub - Local Event & Festival Aggregator

A full-stack Django web application for discovering local events, festivals, workshops and
community activities - with registration, QR-code tickets, organizer tools, an admin approval
workflow, in-app notifications, analytics and PWA support.

**Stack:** Python 3.12 · Django 5.2 · Django REST Framework · Bootstrap 5 · Chart.js · SQLite / PostgreSQL · Pillow · python-dotenv · qrcode
Everything is free and open source. No paid APIs.

---

## Features

| Area | What's included |
|---|---|
| **Accounts** | Register / login (username **or** email) / logout, password reset by email, change password, profile + avatar upload, 3 roles (Attendee, Organizer, Administrator) |
| **Homepage** | Hero search (name + location), featured, recommended, *near you* (city picker), upcoming, trending, festivals, popular, recently added, category tiles |
| **Discovery** | Search by name & location, filter by category / city / date / "when" / festival / free / past, sort (soonest, latest, popular), pagination, **calendar view** |
| **Events** | Create / edit / delete / cancel, poster upload (validated + re-encoded), capacity, registration deadline, multi-day festivals, share buttons (WhatsApp, X, Facebook, email, copy link, native share) |
| **Registration** | Register, cancel, re-register, duplicate prevention (DB constraint + service check), capacity enforced under a row lock, **QR ticket**, printable ticket |
| **Attendance** | Organizer scans the ticket QR → check-in page → *Mark as attended*; manual check-in list; CSV export |
| **Favorites** | AJAX heart toggle, saved-events page |
| **Notifications** | In-app bell with unread badge: approval, rejection, registration, cancellation, schedule changes, event cancelled/deleted, new pending events (to admins) |
| **Organizer dashboard** | Totals (created / pending / approved / rejected), registrations, check-ins, charts, per-event attendee management |
| **Admin dashboard** | Platform stats + charts, approval queue (approve / reject-with-reason), all events (feature / edit / delete), users & organizers (change role, deactivate), category CRUD, registration monitor |
| **Extras** | Recommendations, trending score, public read-only REST API, PWA (manifest, service worker, offline page) |

## Quick start (SQLite, ~2 minutes)

```bash
git clone <your-repo-url> eventhub && cd eventhub
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                 # Windows: copy .env.example .env
# generate a secret key and paste it into .env as DJANGO_SECRET_KEY
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"

python manage.py migrate
python manage.py seed_demo           # optional: demo data, posters and accounts
python manage.py runserver
```

Open <http://127.0.0.1:8000>.

**Demo accounts** (created by `seed_demo`, password `Demo@12345` - demo only, never deploy these):

| Role | Username |
|---|---|
| Administrator | `admin` |
| Organizer | `organizer1`, `organizer2`, `organizer3` |
| Attendee | `user1` … `user12` |

### Creating your own admin account
```bash
python manage.py createsuperuser     # superusers are automatically given the Administrator role
```
The custom admin panel lives at **/manage/**; Django's built-in data admin at **/django-admin/**.

### Using PostgreSQL
1. Create the database (once):
   ```sql
   CREATE DATABASE eventhub;
   CREATE USER eventhub WITH PASSWORD 'choose-a-password';
   GRANT ALL PRIVILEGES ON DATABASE eventhub TO eventhub;
   \c eventhub
   GRANT ALL ON SCHEMA public TO eventhub;
   ```
2. In `.env` set `DB_ENGINE=postgres`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
3. `python manage.py migrate && python manage.py seed_demo`

### Password-reset emails
By default emails are printed in the terminal running the server (copy the link from there).
For real delivery set the `EMAIL_*` variables in `.env` (e.g. a free Gmail app password).

## Running the tests
```bash
python manage.py test            # 109 tests
python manage.py test events -v 2
```
See [`docs/TEST_RESULTS.txt`](docs/TEST_RESULTS.txt).

## Project layout
```
config/            settings (env-driven), root urls
core/              shared utilities: image validation/optimisation, PWA views, error pages, test factories
accounts/          custom User model (role + profile), auth forms/views, RBAC decorators, login-by-email backend
events/            Category, Event, Favorite; filters; views; REST API; seed_demo command
registrations/     Registration model, capacity-safe service layer, tickets, QR, check-in
notifications/     Notification model, service helpers, context processor, views
dashboard/         organizer + administrator dashboards, analytics
templates/         Bootstrap 5 templates (base, partials, per-app)
static/            css/main.css (design system), js/main.js, js/sw.js, PWA icons
docs/              architecture, diagrams, viva guide, deployment, test results
```
More detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) · [`docs/VIVA_GUIDE.md`](docs/VIVA_GUIDE.md)

## Public API (read-only)
```
GET /api/events/?q=&location=&category=&city=&date=&when=&sort=&past=1   (paginated)
GET /api/events/<slug>/
GET /api/events/trending/
GET /api/categories/
```
Only approved events are ever returned.

## Screenshots
Run `python scripts/capture_screenshots.py` (instructions inside the script) to generate images in `docs/screenshots/`, then embed them here.

## Known limitations (honest list)
- Ticket prices are informational; **no payment processing** (a real gateway is a paid/commercial integration).
- "Near you" uses the city from the user's profile or a city picker. Automatic GPS lookup was left out because reverse geocoding needs a third-party service.
- Uploaded media is stored on local disk. Free hosts with ephemeral disks lose uploads on redeploy - see `docs/DEPLOYMENT.md`.
- Bootstrap, Bootstrap Icons, Chart.js and Google Fonts load from public CDNs (free); the UI degrades gracefully offline but looks plain without them.
- Developed and tested on SQLite. The PostgreSQL configuration and the row-locking path are standard Django but were not exercised in the development sandbox - run the tests against Postgres once before demoing (`DB_ENGINE=postgres python manage.py test`).

## License
MIT - free for learning and portfolio use.
