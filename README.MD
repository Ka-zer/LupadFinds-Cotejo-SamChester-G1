# LupadFinds

A Django web application for reporting and managing **lost items** on campus. Students and staff can submit lost-item reports, while administrators can see and manage all reports.

---

## Features

- School-email-only signup and login (`@cit.edu` by default)
- User profiles with role-based access control:
  - **Student** / **Staff** — see and manage only their own lost reports
  - **Admin** — see and manage all lost reports
- Role-specific dashboards with counts and recent activity
- Lost-item reports with category, last-known location, date lost, and description
- Validation: item name ≥ 3 characters, description ≥ 10 characters, date lost cannot be in the future
- Seeded categories and locations (via data migration)
- Toggle between local **SQLite** and remote **PostgreSQL / Supabase** using one environment variable

### Report Found Item
Students and staff report items they found. Each found report stores the item name,
category, location found, date found and a general description, plus **1 to 5
verification questions with their right answers** (for example "What sticker is on the back?").

- **Create / Read / Update / Delete** from *My found reports* (admins see all found reports).
- **Validation:** item name >= 3 characters, description >= 10 characters, date found cannot be
  in the future, at least one question (>= 5 characters) with a right answer (>= 2 characters).
- **Privacy:** right answers are visible only to the poster and admins, never in search results.
- **Claims:** a report that already has claims cannot be deleted, and its questions are locked
  so existing claim answers stay valid.
- **Roles:** students and staff create and manage their own found reports; admins cannot create
  found reports but can view, edit and delete any of them. Dashboards show found-report counts
  and recent reports.

### Item Search and Filter
Any logged-in user (Student, Staff, Admin) can search open lost and found reports by
keyword (name or description) and filter by type, category, location and date range.
Results are paginated and keep the filters between pages. Other users' reports are
view-only, and verification questions, right answers and contact numbers are never shown.

### Claim Verification
Found items carry up to a few verification questions (e.g. "What colour is it?"),
managed by staff through the Django admin inline on the item report.

- A logged-in user can claim a **found** item they did not report from the item's page.
- They answer every verification question; answers are compared case-insensitively.
- All answers correct → the claim is **Verified** automatically. Otherwise it stays
  **Pending review** so staff can check it manually.
- Claimants can edit their answers or withdraw a claim while it is still pending.
- Staff and admins see every claim and can **Verify**, **Reject**, or **Mark as collected**.
  Completing a claim marks the item as **Returned** and closes the other open claims.
- Correct answers are only visible to staff and admins, never to claimants.

### Admin Claim Review
Administrators open **Claim review** (`/claims/review/`) to see claims waiting for a decision.
The review page shows the claimant's answers next to the right answers. The admin can
**approve**, **reject** (remarks required) or mark the claim **completed**. Each decision stores
the reviewer, the time and the remarks, and the claimant can read the remarks on their claim.
Completing a claim marks the item **Returned** and closes the other open claims on it.
Staff can view claims but cannot decide them (403). 

### Claim Status Tracking
Claimants follow each claim from **My claims**. A progress bar shows where it is
(Submitted → Under review → Approved → Collected, or Rejected), a short message says what
to do next, and a status history lists every change with its date and the reviewer's remarks.
Status cards count claims by Pending / Verified / Completed / Rejected and filter the list.
Student and Staff dashboards show the same counts plus the five most recent claims.
Claimants see only their own claims; admins and staff see all of them.

### Notifications
Users are notified automatically when something happens to their claims or found items:
- **Finder:** someone files a claim on their found item, and later when the item is returned.
- **Admins:** a claim needs manual review.
- **Claimant:** the claim is approved, rejected (with the admin's reason), completed, or closed
  because the item went to someone else.

The **Notifications** page (`/notifications/`) lists them with All / Unread tabs. Clicking one
marks it read and opens what it is about. Users can mark a notification read or unread, delete
it, mark all as read, or clear read ones. A badge in the sidebar shows the unread count, and
every role dashboard shows the five most recent. Users only ever see their own notifications.

### Summary Reports
Administrators open **Summary reports** (`/summary/`) to see how many items were lost, found
and returned, broken down **by category**, **by place** and **by date** (grouped by month or by
day). Filters cover a date range, one category and one place; an end date before the start
date is rejected. Each table has a total row and can be downloaded as a CSV file that keeps the
chosen filters. Dates are the day each item was lost or found. Only admins can open the page;
students and staff get a 403.
---

## Tech stack

- Python 3.13+
- Django 6.1
- `psycopg[binary]` (for optional PostgreSQL/Supabase use)
- `python-dotenv`
- SQLite (default local database)

---

## Getting started

### 1. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Create a `.env` file in the project root

```dotenv
SECRET_KEY=replace-with-a-long-random-string
DEBUG=True

# Local development (default)
DB_ENGINE=sqlite

# Only needed when DB_ENGINE is set to postgresql
DB_NAME=postgres
DB_USER=your-user
DB_PASSWORD=your-password
DB_HOST=your-host.pooler.supabase.com
DB_PORT=5432
DB_SSLMODE=require
```

> `.env` is listed in `.gitignore` and must never be committed. Generate a real `SECRET_KEY` with:
> `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`

### 4. Run migrations

```powershell
python manage.py migrate
```

### 5. Start the development server

```powershell
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in your browser. Create an account at `/accounts/signup/`, or create an admin with:

```powershell
python manage.py createsuperuser
```

(Superusers are automatically assigned the ADMIN role.)

---

## Database configuration

`lupadfinds/settings.py` reads `DB_ENGINE` from `.env`:

| `DB_ENGINE` | Database used |
|---|---|
| `sqlite` (default) | Local `db.sqlite3` file — no external setup required |
| `postgresql` (or any other value) | PostgreSQL using the `DB_*` variables, e.g. Supabase |

To switch to Supabase later, set `DB_ENGINE=postgresql` and fill in the `DB_*` variables. Make sure a working PostgreSQL driver is available. On Windows, if you see
`DLL load failed while importing pq: An Application Control policy has blocked this file`, the `psycopg` binary DLL is being blocked by a machine security policy (WDAC/AppLocker/SmartScreen); the pure-Python fallback requires a system `libpq` installation. SQLite avoids this entirely for local development.

---

## Project structure

```
lupadfinds/          Project settings, URLs, WSGI/ASGI
accounts/            Signup, login, logout, profile, custom user model
dashboard/           Role-based dashboards (student / staff / admin)
items/               Lost-item reports: models, forms, views, URLs, migrations
claims/              Claim verification: claims, answers, staff decisions
templates/           HTML templates grouped by app
static/css/          Stylesheets
requirements.txt     Python dependencies
.env                 Local secrets and database config (gitignored)
db.sqlite3           Local development database
manage.py            Django management entry point
```

### Main routes

| URL | Description |
|---|---|
| `/` | Redirects logged-in users to their role dashboard |
| `/accounts/signup/` | Register |
| `/accounts/login/` / `/accounts/logout/` | Authentication |
| `/accounts/profile/` / `/accounts/profile/edit/` | Profile |
| `/dashboard/student/` / `/dashboard/staff/` / `/dashboard/admin/` | Role dashboards |
| `/reports/lost/` | List lost reports |
| `/reports/lost/new/` | Create a lost report |
| `/reports/lost/<pk>/` | Report detail |
| `/reports/lost/<pk>/edit/` / `/reports/lost/<pk>/delete/` | Update / delete |
| `/claims/` | Claims list (own claims; all claims for staff/admins) |
| `/claims/new/<item_pk>/` | File a claim by answering the item's verification questions |
| `/claims/<pk>/` | Claim detail |
| `/claims/<pk>/edit/` / `/claims/<pk>/withdraw/` | Edit / withdraw a pending claim |
| `/claims/<pk>/verify/` / `reject/` / `complete/` | Staff-only claim decisions (POST) |
| `/admin/` | Django admin site |

---

## Testing

```powershell
python manage.py test
python manage.py test items
python manage.py test items.test_hardening.LostReportHardeningTests

## Test Accounts

One working account per role on the deployed site. These are test passwords only.

| Role | Username | Password |
|------|----------|----------|
| Admin | Kaizo | 12345678 |
| Student | Student | jordan12345 |
| Staff | PenSport | metro123 |

Log in at the deployment link. The Student and Staff accounts can report and claim items.
The Admin account can review claims and open the Summary, Catalog and Users pages.
```

`python manage.py check` validates settings, URLs, and models without touching the database.

---

## Troubleshooting

| Error | Cause | Fix |
|---|---|---|
| `No module named 'django'` | Dependencies not installed in the active virtual environment | `python -m pip install -r requirements.txt` |
| `Error loading psycopg2 or psycopg module` | PostgreSQL backend selected but no usable driver (blocked DLL / missing libpq / missing psycopg2) | Use `DB_ENGINE=sqlite` locally, or install and allow a working PostgreSQL driver |
| `module 'items.views' has no attribute 'LostReportListView'` | `items/views.py` did not define the views referenced in `items/urls.py` | Ensure all five `LostReport*` class-based views are defined in `items/views.py` |