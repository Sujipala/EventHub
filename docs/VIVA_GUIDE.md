# Project explanation & viva guide

## 1. 60-second pitch
> "EventHub is a Django web application that brings local events and festivals into one place. Visitors can search and filter events by name, location, category and date, or browse a calendar. Registered users can register for events, receive a QR-code ticket, cancel, and save favorites. Organizers publish events and manage attendees, including QR check-in. Nothing goes public until an administrator approves it. Administrators manage users, categories and see platform analytics. It uses Django, Bootstrap 5 and PostgreSQL/SQLite, has 109 automated tests, and follows security practices such as CSRF protection, role-based access control and validated uploads."

## 2. Suggested demo script (8-10 minutes)
1. **Home page** - hero search, categories, *near you* (pick Bengaluru), trending, festivals.
2. **Explore** - search "music", filter by city and "next 7 days", sort by popular; open the **Calendar**.
3. **Sign up** as an attendee → open an event → **Register** → show the **QR ticket** and the bell notification → **Cancel** and re-register.
4. Click the **heart** on two events → **Favorites** page.
5. Log in as `organizer1` → **Create event** (upload poster) → show it is **pending** and *not* on the public site (open a private window).
6. Log in as `admin` → **Approval queue** → approve one, reject another with a reason → show the organizer's notifications.
7. As organizer: **Dashboard** charts → **Attendees** → open a ticket QR link as the organizer → **Mark as attended** → **Export CSV**.
8. As admin: Users (change a role), Categories, Registration monitor.
9. Show `python manage.py test` passing (109 tests) and the `docs/` folder (ER, DFD, use cases).
10. Mention PWA: DevTools → Application → Manifest/Service Worker, "Install app".

## 3. Likely questions and good answers

**Why Django?** Batteries included: ORM, migrations, authentication, CSRF/XSS protection, admin, testing. It lets me focus on application logic and security instead of re-implementing basics.

**Explain MVT.** Models (data + rules), Views (request handling), Templates (HTML). URLconf maps URLs to views. Business rules that don't belong in a view live in services/querysets.

**How did you implement role-based access control?** `User.role` has three values. Decorators `organizer_required` and `admin_required` guard views (redirect anonymous users to login, 403 for the wrong role). On top of the role, *ownership* is checked: an organizer can only edit their own events (`Event.can_be_managed_by`). Tests prove an organizer cannot touch someone else's event.

**How is the approval workflow implemented?** `Event.status`. New events default to `pending`. Every public query uses `Event.objects.published()`. Admin approve/reject actions are POST-only, notify the organizer, and rejection stores a reason. Editing a rejected event re-submits it.

**How do you prevent duplicate registrations?** Two layers: the service checks for an existing confirmed registration, and the database has `UNIQUE(user, event)`. A test tries to bypass the service and the DB raises `IntegrityError`.

**How do you enforce capacity - what about two people clicking at once?** The check and the insert happen inside `transaction.atomic()` with `select_for_update()` on the event row, so concurrent requests are serialised on PostgreSQL. (SQLite serialises writes anyway.) I tested the sequential last-seat case; a true multi-connection race test needs PostgreSQL.

**Why one Registration row per user/event with a status instead of deleting on cancel?** History for analytics, a stable ticket code, a simple unique constraint, and re-registering simply re-activates the row.

**How does the QR ticket work?** `ticket_code` is a UUID4. The QR image (generated with the `qrcode` library) encodes the URL `/registrations/checkin/<uuid>/`. Only the event's organizer/admin can mark attendance on that page.

**How are searching and filtering done?** `events/filters.py::filter_events` chains ORM filters (`icontains` for name/location, exact slug/city, date overlap for multi-day events) and a sort. It is shared by the web list and the REST API.

**How do "trending" and "recommended" work?** Trending = 3×(registrations in last 14 days) + 2×favorites + views/10. Recommended = upcoming events in categories the user has registered for or saved (plus their city), excluding events they already joined. It is a simple content-based approach - no ML, and I can explain its limits.

**What database design choices did you make?** Normalised to 3NF; association tables with their own attributes; `CHECK` constraints; composite indexes for the hot queries (`status, start_date`). `PROTECT` on category so you cannot orphan events.

**How is file upload security handled?** Size limit, Pillow verify, format whitelist, re-encode (strips scripts/metadata), random file names, resized.

**What security issues did you consider?** CSRF, XSS, SQL injection, IDOR, privilege escalation, open redirects, CSV injection, clickjacking, secret management, HTTPS in production. See `docs/ARCHITECTURE.md` §6.

**How are passwords stored?** PBKDF2-SHA256 with salt via Django's hasher; never plain text; validators enforce strength.

**How did you test?** 109 tests with Django's `TestCase`: authentication, permissions, event CRUD, approval, registration rules, capacity, filtering, dashboards, notifications, API, security headers. They run in ~2 seconds on SQLite.

**What is the REST API for?** Read-only JSON for events and categories (DRF), showing the data can power a mobile app or third-party widgets. It exposes only approved events and is throttled.

**What would you improve next?** Online payments (needs a paid gateway), e-mail reminders (Celery + SMTP), Google Maps/geolocation, image storage on a CDN, a full REST API with token auth for a mobile app, WebSocket notifications, and a PostgreSQL concurrency test in CI.

**What were the hardest problems?** (Pick two) Making capacity safe under concurrency; designing the cancel/re-register lifecycle with a unique constraint; keeping unapproved events out of *every* public query (home, list, calendar, API, favorites).

**Is anything not production-ready?** Local-disk media, no payment processing, CDN-hosted front-end libraries, and the PostgreSQL path was not exercised in my development environment - I would run the suite against Postgres in CI before real deployment.

## 4. Numbers worth remembering
5 Django apps + `core` · 6 domain models · 109 tests · 3 roles · 12+ constraints/indexes · 25 seeded demo events with generated posters.
