# Architecture & Design

## 1. Style
A classic **Django MVT monolith** split into focused apps, with business rules kept out of views:

```
Browser ──HTTP──▶ URLconf ──▶ View (thin) ──▶ Service / QuerySet / Form ──▶ ORM ──▶ DB
                                   │
                                   └──▶ Template (Bootstrap 5)  +  small JS (fetch, Chart.js)
```

| App | Responsibility |
|---|---|
| `accounts` | `User` (role + profile), auth forms/views, RBAC decorators, email-or-username login |
| `events` | `Category`, `Event`, `Favorite`; search/filter logic (`filters.py`), home/list/detail/calendar, REST API |
| `registrations` | `Registration`; **`services.py`** (capacity/duplicate/deadline rules); tickets, QR, check-in |
| `notifications` | `Notification`; `notify()` helper used by all other apps; bell badge via context processor |
| `dashboard` | Organizer and administrator dashboards, approval actions, analytics queries |
| `core` | Image validation/optimisation, PWA manifest + service worker, error pages, test factories |

### Why these decisions
* **One `User` table acts as the profile.** A separate `Profile` table (1-to-1) would add a join to almost every query for no gain here. Role, phone, city, avatar and organization name live on the user.
* **`organizers` is not a separate app.** An organizer is a `User` with `role=organizer`; their organization name is a user field. A dedicated app would only wrap one field and a few queries - the organizer *features* live in `events` (CRUD) and `dashboard` (analytics).
* **Service layer for registration** (`registrations/services.py`): the capacity and duplicate rules are in one place, used by the view, and tested directly. The check + insert run in `transaction.atomic()` with `select_for_update()` on the event row, so on PostgreSQL two people cannot take the last seat at the same time.
* **One row per (user, event)** with a status (`confirmed`/`cancelled`). Cancelling then re-registering re-activates the row. This keeps history, keeps the unique constraint simple, and keeps the ticket UUID stable.
* **`filter_events()` is shared** by the HTML list, and the REST API, so behaviour is identical and tested once.
* **Approval workflow:** `Event.status` ∈ {pending, approved, rejected, cancelled}. Public queries always use `Event.objects.published()`. Owners/admins can see their own unpublished events; everyone else gets a 404.
* **Posters/avatars** go through `core.utils.process_image`: size limit, Pillow `verify()`, format whitelist, EXIF rotation, metadata stripped, downscaled, random filename, re-encoded as JPEG - so a renamed `.php` or a decompression-bomb-sized file is never stored as uploaded.
* **Notifications are rows in the DB** (no paid push/SMS/e-mail service). The navbar badge refreshes by polling a tiny JSON endpoint every 60 s.

## 2. Database design

### ER diagram
```mermaid
erDiagram
    USER ||--o{ EVENT : "organizes"
    USER ||--o{ REGISTRATION : "makes"
    USER ||--o{ FAVORITE : "saves"
    USER ||--o{ NOTIFICATION : "receives"
    CATEGORY ||--o{ EVENT : "classifies"
    EVENT ||--o{ REGISTRATION : "has"
    EVENT ||--o{ FAVORITE : "is saved as"

    USER {
        bigint id PK
        string username UK
        string email UK
        string role "user | organizer | admin"
        string phone
        string city
        string state
        string organization_name
        image avatar
        bool is_active
    }
    CATEGORY {
        bigint id PK
        string name UK
        string slug UK
        string icon
        bool is_active
    }
    EVENT {
        bigint id PK
        string title
        string slug UK
        text description
        image poster
        bigint category_id FK
        bigint organizer_id FK
        date start_date
        date end_date
        time start_time
        time end_time
        datetime registration_deadline
        string venue
        string city
        string state
        int capacity "CHECK >= 1"
        bool is_free
        decimal ticket_price "CHECK >= 0"
        string status "pending|approved|rejected|cancelled"
        string rejection_reason
        bool is_featured
        int views_count
    }
    REGISTRATION {
        bigint id PK
        bigint user_id FK
        bigint event_id FK
        string status "confirmed | cancelled"
        uuid ticket_code UK
        bool attended
        datetime attended_at
        datetime created_at
        datetime cancelled_at
    }
    FAVORITE {
        bigint id PK
        bigint user_id FK
        bigint event_id FK
        datetime created_at
    }
    NOTIFICATION {
        bigint id PK
        bigint user_id FK
        string message
        string kind
        string link
        bool is_read
        datetime created_at
    }
```

### Relationships
* **User 1—N Event** (`organizer`, `on_delete=CASCADE`): an organizer owns many events.
* **Category 1—N Event** (`on_delete=PROTECT`): a category with events cannot be deleted (admin sees an error and can deactivate it instead).
* **User N—M Event via `Registration`**: the association table carries its own data (status, ticket code, attendance). `UNIQUE(user, event)`.
* **User N—M Event via `Favorite`**: pure link table, `UNIQUE(user, event)`.
* **User 1—N Notification**.

### Constraints and indexes
| Constraint / index | Purpose |
|---|---|
| `UNIQUE(user, event)` on `Registration` and `Favorite` | Duplicate prevention enforced by the database, not just by code |
| `UNIQUE(ticket_code)` (UUID4) | Unguessable ticket identifier |
| `CHECK(capacity >= 1)`, `CHECK(end_date >= start_date)`, `CHECK(ticket_price >= 0)` | Invalid rows are impossible even via the shell/admin |
| `UNIQUE(email)`, `UNIQUE(slug)` | Identity and URLs |
| Index `(status, start_date)` | Home/list queries: "published and upcoming, soonest first" |
| Index `(status, -created_at)` | "Recently added" |
| Index `(city, status)` | City filter / near-you |
| Index `(event, status)`, `(user, status)` on `Registration` | Capacity counts and "my tickets" |
| Index `(user, is_read, -created_at)` on `Notification` | Bell badge and list |
| `Event.clean()` | End time after start time (same-day), deadline ≤ start, free ⇒ price 0 |

## 3. Use-case diagram
```mermaid
flowchart LR
    G([Guest])
    U([Attendee])
    O([Organizer])
    A([Administrator])
    U -. is a .-> G
    O -. is an .-> U
    A -. is an .-> O

    subgraph EventHub
        UC1(Browse, search and filter events)
        UC2(View event details / calendar)
        UC3(Register and log in)
        UC4(Register for an event)
        UC5(Cancel registration)
        UC6(View QR ticket)
        UC7(Save / remove favorites)
        UC8(Receive notifications)
        UC9(Manage profile)
        UC10(Create / edit / delete event)
        UC11(View attendees, check in, export CSV)
        UC12(View organizer analytics)
        UC13(Approve / reject events)
        UC14(Manage users, organizers, categories)
        UC15(Monitor registrations and platform stats)
    end
    G --> UC1 & UC2 & UC3
    U --> UC4 & UC5 & UC6 & UC7 & UC8 & UC9
    O --> UC10 & UC11 & UC12
    A --> UC13 & UC14 & UC15
```

## 4. Data-flow diagrams

### Level 0 (context)
```mermaid
flowchart LR
    V[Visitor / Attendee] -- search, register, favorite --> S((EventHub))
    S -- event listings, tickets, notifications --> V
    OR[Organizer] -- event details, poster, check-in --> S
    S -- attendee lists, analytics, alerts --> OR
    AD[Administrator] -- approve / reject, user & category changes --> S
    S -- approval queue, platform statistics --> AD
```

### Level 1
```mermaid
flowchart TB
    OR[Organizer] -->|new / edited event| P1[1. Event management]
    P1 -->|status = pending| D1[(Events)]
    P1 -->|notify admins| P5[5. Notifications]
    AD[Administrator] -->|approve / reject| P2[2. Approval workflow]
    D1 <--> P2
    P2 -->|result| P5
    V[Attendee] -->|query, filters| P3[3. Discovery]
    D1 -->|published events only| P3
    P3 -->|listings| V
    V -->|register / cancel| P4[4. Registration]
    D1 -->|capacity, deadline| P4
    P4 <--> D2[(Registrations)]
    P4 -->|ticket + QR| V
    P4 --> P5
    V -->|heart| P6[6. Favorites]
    P6 <--> D3[(Favorites)]
    P5 <--> D4[(Notifications)]
    P5 -->|bell, list| V
    P5 -->|alerts| OR
    OR -->|scan QR / mark attended| P7[7. Attendance]
    P7 <--> D2
    D1 & D2 --> P8[8. Analytics]
    P8 -->|charts, stats| OR
    P8 -->|charts, stats| AD
```

## 5. Key request flows

**Registering for an event**
1. `POST /registrations/event/<slug>/register/` (login + CSRF required).
2. `register_user()` opens a transaction and locks the event row.
3. Rules, in order: approved? not your own event? not ended? deadline not passed? not already confirmed? seats left?
4. Create (or re-activate) the `Registration`; send two notifications (attendee + organizer).
5. Redirect to the ticket page, which renders a QR code pointing at the check-in URL.

**Approval workflow**
`Organizer submits → status=pending (hidden from public, admins notified) → Admin approves → status=approved (public, organizer notified)` or `→ rejected with reason (organizer notified; editing resubmits it as pending)`. Admin-created events are approved immediately.

**QR check-in**
The QR encodes `/registrations/checkin/<uuid>/`. Scanning it with any phone camera opens that URL; only the event's organizer or an admin gets the *Mark as attended* button (others receive 403), and cancelled tickets are reported invalid.

## 6. Security measures
| Threat | Mitigation |
|---|---|
| CSRF | Django `CsrfViewMiddleware`; every state change is a POST with a token (tested) |
| Weak/leaked passwords | PBKDF2-SHA256 hashing, 4 Django validators, min length 8 |
| Privilege escalation | Role never accepted from the form except Attendee/Organizer; admin actions guarded by `admin_required`; admins cannot demote/deactivate themselves or touch superusers |
| Horizontal access (IDOR) | Every event/registration/ticket lookup checks ownership (`can_be_managed_by`), returns 404/403 otherwise |
| Unapproved content exposure | `published()` filter everywhere (home, list, calendar, API, favorites toggle) |
| Malicious uploads | Size cap, Pillow verification, format whitelist, re-encode, random filenames, `X-Content-Type-Options: nosniff` |
| XSS | Django auto-escaping; no `|safe` on user data; tested with a script payload |
| SQL injection | ORM only, no raw SQL; tested with a payload |
| Open redirects | `next` parameters validated (`url_has_allowed_host_and_scheme` / local-path checks) |
| CSV/formula injection | Cells starting with `= + - @` are prefixed with `'` in exports |
| Clickjacking / sniffing | `X-Frame-Options: DENY`, nosniff, same-origin referrer policy |
| Secrets | `.env` (git-ignored); production refuses to start without `DJANGO_SECRET_KEY` |
| Transport | In production (`DEBUG=False`): HTTPS redirect, secure cookies, HSTS (`check --deploy` passes except the optional preload flag) |
| Account enumeration | Password reset always shows the same message; login runs a dummy hash when the user is unknown |
| Abuse of API | Read-only viewsets, anonymous throttle 120/min |
| Error leakage | Custom 403/404/500 pages; `DEBUG` off by default |

## 7. PWA
`/manifest.webmanifest` (name, theme colour, icons) + `/sw.js` served from the site root. The service worker caches static assets and shows `/offline/` when a page cannot be fetched; authenticated areas (`/accounts`, `/manage`, `/registrations`, `/notifications`, `/api`) are never cached.
