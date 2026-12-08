# LupadFinds

A Django web application for reporting and recovering **lost and found items** on campus. Students and staff report lost and found items, search the open reports and claim found items by answering verification questions. Administrators review claims, manage categories and locations, and see summary reports.

**Live site:** https://lupadfinds.onrender.com

> Hosted on Render's free plan, so the first load after idle time can take about a minute.

---

## Deployment

### Deployment link

https://lupadfinds.onrender.com

### Test accounts

One working account per role on the deployed site. These are test passwords only.

| Role | Username | Password |
|------|----------|----------|
| Admin | Kaizo | 12345678 |
| Student | Student | jordan12345 |
| Staff | PenSport | metro123 |

The Student and Staff accounts can report, search and claim items. The Admin account can review claims and open the Summary, Catalog and Users pages.

### Deployment steps

1. Created a Supabase project (PostgreSQL) and copied the **Session pooler** connection string (port 5432, because Render has no IPv6).
2. Prepared the code on the `deploy/production-settings` branch: environment-based `settings.py` (DEBUG off by default, `SECRET_KEY` and `DATABASE_URL` read from environment variables), WhiteNoise for static files, `gunicorn`, `requirements.txt`, `.python-version` and `build.sh`.
3. Opened a pull request into `develop`, then a pull request from `develop` into `main`.
4. On Render, chose **New → Web Service**, connected this repository, selected branch `main`, region Singapore and the Free instance type.
5. Build Command: `./build.sh`. It installs the packages, runs `collectstatic` and `migrate`, and creates an admin account when the `DJANGO_SUPERUSER_*` variables are set.
6. Start Command: `gunicorn lupadfinds.wsgi:application`
7. Set these environment variables on Render: `SECRET_KEY`, `DATABASE_URL`, `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL` and `DJANGO_SUPERUSER_PASSWORD`. `DEBUG` is not set, so it stays off.
8. Deployed, then opened the site in an incognito window and tested login and the core feature.
9. Added an UptimeRobot monitor so the free instance stays awake.

### Production settings

- `DEBUG` is off unless it is explicitly turned on.
- `SECRET_KEY` and the database credentials come from environment variables, never from the code.
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` include the Render domain automatically (`RENDER_EXTERNAL_HOSTNAME`).
- Static files are served by WhiteNoise after `collectstatic`.
- The site runs on `gunicorn`, over HTTPS, with secure cookies and an HTTP-to-HTTPS redirect.
- Invalid URLs show the custom 404 page.

---

## Features

- School-email-only signup and login (`@cit.edu` by default)
- User profiles with role-based access control:
  - **Student** / **Staff**: report items, search, claim found items and manage only their own reports and claims
  - **Admin**: see and manage all reports and claims, categories, locations, users and summary reports
- Role-specific dashboards with counts and recent activity
- Lost-item reports with category, last-known location, date lost and description
- Validation: item name at least 3 characters, description at least 10 characters, date lost cannot be in the future
- Seeded categories and locations (via data migration)
- Supabase PostgreSQL in production, with a local SQLite fallback for development

### Report Found Item
Students and staff report items they found. Each found report stores the item name,
category, location found, date found and a general description, plus **1 to 5
verification questions with their right answers** (for example "What sticker is on the back?").

- **Create / Read / Update / Delete** from *My found reports* (admins see all found reports).
- **Validation:** item name at least 3 characters, description at least 10 characters, date found
  cannot be in the future, and at least one question (at least 5 characters) with a right answer
  (at least 2 characters).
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
A logged-in user can claim a **found** item they did not report from the item's page.

- They answer every verification question; answers are compared case-insensitively.
- All answers correct → the claim is **Verified** automatically. Otherwise it stays
  **Pending review** for an administrator to check.
- Claimants can edit their answers or withdraw a claim while it is still pending.
- Completing a claim marks the item as **Returned** and closes the other open claims.
- Correct answers are only visible to the finder and admins, never to claimants.

### Admin Claim Review
Administrators open **Claim review** (`/claims/review/`) to see claims waiting for a decision.
The review page shows the claimant's answers next to the right answers. The admin can
**approve**, **reject** (remarks required) or mark the claim **completed**. Each decision stores
the reviewer, the time and the remarks, and the claimant can read the remarks on their claim.
Completing a claim marks the item **Returned** and closes the other open claims on it.
Staff cannot decide claims (403).

### Claim Status Tracking
Claimants follow each claim from **My claims**. A progress bar shows where it is
(Submitted → Under review → Approved → Collected, or Rejected), a short message says what
to do next, and a status history lists every change with its date and the reviewer's remarks.
Status cards count claims by Pending / Verified / Completed / Rejected and filter the list.
Student and Staff dashboards show the same counts plus the five most recent claims.
Claimants see only their own claims; only admins see all claims.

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

- Python 3.13
- Django 6.1
- PostgreSQL on Supabase (production), SQLite (local fallback)
- `psycopg[binary]` (PostgreSQL driver)
- `django-environ` (configuration from environment variables)
- `whitenoise` (static files)
- `gunicorn` (production server)
- Render (hosting)

---

## Getting started (local development)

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

Copy `.env.example` to `.env` and fill in your own values:

```dotenv
SECRET_KEY=replace-with-a-long-random-string
DEBUG=True

# Leave DATABASE_URL out to use the local SQLite file.
# To use Supabase, add the SESSION POOLER string (port 5432):
# DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require
```

> `.env` is listed in `.gitignore` and must never be committed. Generate a real `SECRET_KEY` with:
> `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
>
> If your Supabase password contains special characters, percent-encode them in the URL.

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

`lupadfinds/settings.py` reads its database from the environment:

| Setting | Database used |
|---|---|
| `DATABASE_URL` set | PostgreSQL (Supabase session pooler) |
| `DATABASE_URL` not set | Local `db.sqlite3` file, with no external setup |

Removing the `DATABASE_URL` line switches the project back to SQLite. The older `DB_ENGINE=postgresql` with `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` and `DB_SSLMODE` variables still works as a second option.

Use Supabase's **session pooler** connection string, not the direct host. The direct host is IPv6 only and fails on Render.

On Windows, if you see `DLL load failed while importing pq: An Application Control policy has blocked this file`, the `psycopg` binary DLL is being blocked by a machine security policy (WDAC/AppLocker/SmartScreen). Use SQLite for local development in that case.

---

## Project structure

```
lupadfinds/          Project settings, URLs, WSGI/ASGI
accounts/            Signup, login, logout, profile, custom user model
dashboard/           Role-based dashboards (student / staff / admin)
items/               Lost and found reports: models, forms, views, URLs, migrations
claims/              Claim verification, review and status tracking
notifications/       In-app notifications
summary/             Admin summary reports and CSV export
templates/           HTML templates grouped by app
static/              CSS, JavaScript and images
build.sh             Render build script (install, collectstatic, migrate)
requirements.txt     Python dependencies
.python-version      Python version used on Render
.env.example         Example environment variables (placeholders only)
.env                 Local secrets and database config (gitignored)
manage.py            Django management entry point
docs/                Project documents, including the final SRS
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
| `/claims/` | Claims list (your own claims; admins see all) |
| `/claims/new/<item_pk>/` | File a claim by answering the item's verification questions |
| `/claims/<pk>/` | Claim detail |
| `/claims/<pk>/edit/` / `/claims/<pk>/withdraw/` | Edit / withdraw a pending claim |
| `/claims/review/` | Admin claim review |
| `/notifications/` | Notifications |
| `/summary/` | Admin summary reports |
| `/admin/` | Django admin site |

---

## Testing

```powershell
python manage.py test
python manage.py test items
python manage.py test items.test_hardening.LostReportHardeningTests
```

`python manage.py check` validates settings, URLs, and models without touching the database.

---

## Troubleshooting

| Error | Cause | Fix |
|---|---|---|
| `No module named 'django'` | Dependencies not installed in the active virtual environment | `python -m pip install -r requirements.txt` |
| `Error loading psycopg2 or psycopg module` | PostgreSQL selected but no usable driver (blocked DLL or missing libpq) | Remove `DATABASE_URL` to use SQLite locally, or install and allow a working PostgreSQL driver |
| `password authentication failed` | The password in `DATABASE_URL` does not match Supabase's | Fix the password. Percent-encode special characters or use letters and digits only |
| `Network is unreachable` on Render | The direct Supabase host (IPv6 only) was used | Use the **session pooler** connection string |
| Pages return 500 with `DEBUG=False` | A template points to a static file that does not exist | Run `python manage.py collectstatic` and check the file path |