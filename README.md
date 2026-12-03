# PlacementPro

### Smart Placement Preparation and Opportunity Management Portal

**PlacementPro** is a database-driven placement management and preparation portal built with **Python, Flask and MySQL** for a third-year engineering mini project. It brings placement drives, eligibility screening, applications, timed aptitude tests, coding practice, readiness analytics and notifications into one role-based web application.

The system has three protected roles:

| Role | Purpose |
| --- | --- |
| **Student** | Build a profile, upload a resume, find eligible drives, apply, track progress, take aptitude tests, practise coding and view placement readiness. |
| **TPO (Training & Placement Officer)** | Manage companies, drives and eligibility criteria, view eligible students, process applications, manage tests/questions and send notifications. |
| **Admin** | Oversee the complete system: accounts, companies, drives, questions, tests, results, applications, notifications and statistics. |

> **Project status:** implemented and verified. All **106 pytest tests pass**. The repository ships with **no demo accounts or sample data**: create the first administrator, then populate the portal yourself.

---

## Table of contents

- [Objectives](#objectives)
- [Technology stack](#technology-stack)
- [Feature overview](#feature-overview)
- [How the system works](#how-the-system-works)
- [Architecture](#architecture)
- [Project structure](#project-structure)
- [Database design](#database-design)
- [Eligibility engine](#eligibility-engine)
- [Readiness score](#readiness-score)
- [Security implementation](#security-implementation)
- [Local setup on Windows with XAMPP MySQL](#local-setup-on-windows-with-xampp-mysql)
- [Creating accounts](#creating-accounts)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [UI tour and report screenshots](#ui-tour-and-report-screenshots)
- [Limitations and future work](#limitations-and-future-work)

---

## Objectives

1. Replace scattered placement notices, spreadsheets and manual eligibility checks with a single database-backed portal.
2. Enforce eligibility on the **server**, with a transparent pass/fail breakdown for every criterion.
3. Give students a structured preparation workflow: aptitude practice, coding practice, resume management and a measurable readiness score.
4. Give the TPO a complete drive and application management workspace.
5. Give the administrator control over users, academic records and portal-wide data.
6. Demonstrate secure authentication, role-based access control, SQLAlchemy data modelling, CSRF protection, file-upload validation and automated testing.

---

## Technology stack

| Layer | Technology |
| --- | --- |
| Language | Python 3 (tested with Python 3.13.17) |
| Web framework | Flask 3.1 |
| ORM | Flask-SQLAlchemy / SQLAlchemy 2.x |
| Authentication | Flask-Login |
| Forms and CSRF | Flask-WTF / WTForms |
| Database | MySQL / MariaDB (tested with XAMPP MariaDB 10.4.22) |
| Driver | PyMySQL |
| Password hashing | Werkzeug salted password hashes |
| Validation | email-validator, custom server-side validators |
| Front end | HTML5, CSS3, JavaScript, Jinja2 |
| UI | Bootstrap 5.3, Bootstrap Icons, custom dashboard design |
| Charts | Chart.js 4 |
| Testing | pytest, Flask test client, in-memory SQLite |
| Configuration | python-dotenv + environment variables |

No React, Node.js or separate front-end build step is required.

---

## Feature overview

### Student features

- **Registration and login** with duplicate-email prevention and a password policy.
- **Academic profile**: phone, college, USN, branch, CGPA, 10th/12th percentages, graduation year, active and previous backlogs.
- **Skills**: technical skills and programming languages, stored in a separate normalized table.
- **Profile completion meter** with a list of missing fields.
- **Resume management**:
  - PDF and DOCX only;
  - extension, MIME, file-signature and DOCX archive validation;
  - 5 MB default size limit;
  - macro-enabled DOCX files rejected;
  - files stored privately under `instance/uploads/resumes/` with random names;
  - owner, TPO and admin download access only.
- **Browse placement drives** with search, branch filter, open/upcoming/closed filter and pagination.
- **Eligibility checker**:
  - per-criterion pass/fail table;
  - required value vs. student value;
  - explicit missing-profile-field messages;
  - reasons shown before applying.
- **Apply to drives** with server-side checks for:
  - published status;
  - application window (not opened yet / expired);
  - profile completeness;
  - every eligibility criterion;
  - duplicate applications.
- **Application tracking**:
  - current status;
  - full status-history timeline with remarks and timestamps;
  - application detail pages;
  - protection against viewing another student's application.
- **Timed aptitude tests**:
  - four categories: Quantitative Aptitude, Logical Reasoning, Verbal Ability and Technical MCQ;
  - resume an open attempt instead of creating duplicates;
  - server-enforced expiry;
  - browser timer with auto-submit;
  - server-side evaluation only;
  - correct answers and explanations hidden until submission;
  - result page, review of selected/correct answers and attempt history.
- **Coding practice**:
  - Easy/Medium/Hard questions;
  - title, description, input/output format, sample input/output, topic and external practice URL;
  - filters by difficulty, topic and completion state;
  - bookmark and mark-complete toggles;
  - no in-browser compiler or code judge.
- **Placement readiness analytics**:
  - weighted score with Chart.js visualisations;
  - aptitude, logical, technical and coding components;
  - strongest/weakest area and suggestions;
  - incomplete-data warning when any component is missing;
  - performance trend and coding-topic progress.
- **Notifications**:
  - placement drives, deadlines, application status changes, tests and announcements;
  - unread count in the topbar;
  - open, mark-read and mark-all-read actions.
- **Student dashboard** with open drives, applications, upcoming deadlines, readiness snapshot and recent notifications.

### TPO features

- TPO dashboard with placement statistics and recent activity.
- Company CRUD.
- Placement drive CRUD with:
  - job role, package, location, description, openings;
  - opening date and deadline;
  - Draft / Published / Closed status;
  - CGPA, branch, backlog, percentage, graduation-year and skill criteria.
- View **eligible students** for any drive.
- Manage all applications:
  - search and status filters;
  - open an application;
  - update status with optional remarks;
  - every status change writes a history row and a student notification;
  - CSV export of applications.
- Manage aptitude questions, tests and coding questions.
- Create tests only from questions in the same category.
- Send announcements and drive/interview notifications.
- Trigger deadline reminders for eligible students who have not applied.
- Business safeguards:
  - cannot delete a company that has drives;
  - cannot delete a drive that has applications;
  - cannot delete a test that has attempts;
  - cannot delete a question used by a test;
  - cannot delete a coding question with bookmarks/completions;
  - deactivate instead of deleting referenced content.

### Admin features

Everything available to the TPO, plus:

- Admin dashboard with platform-wide counts.
- Student directory, student detail, account editing, password reset and activation toggle.
- TPO directory, creation, editing, password reset and activation toggle.
- Test results across all students.
- System statistics page with charts.
- Company, drive, application, aptitude question, test, coding question and notification management.
- Admin-only notification deletion.
- Protected admin routes; students and TPOs receive HTTP 403 on admin-only pages.

### Cross-cutting features

- Modern blue/white SaaS-style dashboard with responsive collapsible sidebar.
- Reusable Jinja base layout, dashboard layout, macros, pagination and flash partials.
- Stat cards, status badges, search/filter bars, empty states and confirmation dialogs.
- Server-side validation for every form.
- CSRF protection on all state-changing requests.
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
- Custom 400 / 403 / 404 / 413 / 500 pages.
- Health endpoint at `/health` that also checks the database.
- Flash messaging and accessible labels on forms.

---

## How the system works

### Student application flow

1. The student registers or signs in.
2. The student completes academic details and skills, then uploads a resume.
3. The student browses published drives or uses the eligibility checker.
4. The eligibility engine compares the student's database profile against each drive criterion.
5. On apply, the server repeats every check instead of trusting the UI:
   - profile has core academic fields;
   - drive is published;
   - today is inside the application window;
   - the student is eligible;
   - no duplicate application exists.
6. A new application starts at **Applied** and writes the first history row.
7. The TPO updates the status. Each change appends to history and creates a notification.
8. The student tracks the application and its complete timeline.

### Application statuses

```
Applied → Shortlisted → Aptitude Test → Technical Interview → HR Interview → Selected
                                                                          ↘ Rejected
```

All seven statuses are selectable by staff. The system preserves a separate status-history table so earlier stages are never overwritten. Students cannot change statuses.

### Aptitude flow

1. The student starts an active test.
2. The server creates or resumes a `TestAttempt` with a server-side `expires_at`.
3. The test page renders questions and options only; answer keys are not sent to the browser.
4. The browser timer submits when time reaches zero.
5. The server evaluates every submitted option against the database answer key.
6. Unanswered and invalid options score zero.
7. The attempt is stored as `Completed` or `Expired`, with score, total and percentage.
8. The result page reveals correct answers and explanations only after completion.
9. Readiness analytics use completed attempts only.

A 45-second grace period (`APTITUDE_GRACE_SECONDS`) absorbs slow form submissions without allowing students to submit long after expiry. Attempts left open after expiry are automatically finalized the next time the student opens the test area.

### Coding flow

Coding practice is a structured practice tracker, not an online judge:

1. Students filter by difficulty/topic/search.
2. Opening a question shows the statement, formats, samples and an external practice link.
3. Students can bookmark it or mark it completed.
4. Completion counts feed the coding component of the readiness score.

### Notifications flow

- Staff can broadcast announcements to students or everyone.
- Publishing a drive notifies eligible students.
- Status changes notify the affected student.
- New tests/coding content can notify students.
- The CLI command `send-deadline-reminders` creates one reminder per eligible student for drives closing soon.
- Students can open a notification, mark one read, or mark all read.

---

## Architecture

The application uses the Flask application-factory pattern and blueprint-based modular routing.

```mermaid
flowchart LR
    B[Browser<br/>Jinja + Bootstrap + Chart.js] --> F[Flask application factory]
    F --> M[main / auth blueprints]
    F --> S[student blueprint]
    F --> P[placements blueprint]
    F --> A[aptitude blueprint]
    F --> C[coding blueprint]
    F --> AN[analytics blueprint]
    F --> T[tpo + admin blueprints]
    F --> MG[manage blueprint<br/>TPO + Admin CRUD]

    S --> SV[Service layer<br/>eligibility · readiness · aptitude<br/>resumes · notifications]
    P --> SV
    A --> SV
    AN --> SV
    MG --> SV

    SV --> ORM[SQLAlchemy models]
    ORM --> DB[(MySQL / MariaDB)]

    S --> FS[(Private resume storage<br/>instance/uploads/resumes)]
    SV --> FS
```

### Request lifecycle

1. `run.py` calls `create_app()`.
2. `app/config_loader.py` loads `config.py`, which reads `.env`.
3. Extensions (SQLAlchemy, Flask-Login, Flask-WTF CSRF, Flask-Migrate) are initialized.
4. Models are imported so SQLAlchemy knows all tables.
5. Blueprints are registered.
6. Login, role decorators and server-side checks protect each route.
7. Jinja templates render a consistent dashboard or public layout.
8. Services perform eligibility, scoring, readiness and resume operations.
9. SQLAlchemy commits changes to MySQL.

### Separation of responsibilities

- **Blueprints/routes** handle HTTP, permissions, forms and redirects.
- **Services** contain business logic that must not live in templates:
  - `services/eligibility.py`
  - `services/readiness.py`
  - `services/aptitude.py`
  - `services/resumes.py`
  - `services/notifications.py`
- **Models** define relationships, constraints and persistence.
- **Templates** only render server-provided results; they do not decide eligibility.

---

## Project structure

```text
Placement Prep/
├── app/
│   ├── __init__.py               # App factory, security headers, error handlers
│   ├── cli.py                    # init-db, create-admin, deadline reminders
│   ├── config_loader.py          # Imports the root config.py
│   ├── constants.py              # Roles, statuses, branches, categories
│   ├── decorators.py             # student_required / tpo_required / admin_required / staff_required
│   ├── extensions.py             # db, login_manager, csrf, migrate
│   ├── validators.py             # PortalEmail validation
│   │
│   ├── admin/                    # Admin dashboard and account management
│   ├── analytics/                # Readiness and performance analytics
│   ├── aptitude/                 # Test listing, attempts, submission and review
│   ├── auth/                     # Login, registration and logout
│   ├── coding/                   # Coding practice browsing and toggles
│   ├── main/                     # Landing page and health check
│   ├── manage/                   # Shared TPO/Admin CRUD and application processing
│   ├── placements/               # Drive browsing, eligibility checker and apply flow
│   ├── student/                  # Student dashboard, profile, resume, applications, notifications
│   ├── tpo/                      # TPO dashboard
│   │
│   ├── models/
│   │   ├── application.py        # Application + ApplicationStatusHistory
│   │   ├── base.py               # TimestampMixin and UTC helper
│   │   ├── company.py            # Company
│   │   ├── notification.py       # Notification
│   │   ├── placement.py          # PlacementDrive, EligibilityCriteria, EligibleBranch, RequiredSkill
│   │   ├── question.py           # AptitudeQuestion, CodingQuestion, bookmarks, completions
│   │   ├── student.py            # StudentProfile, StudentSkill, Resume
│   │   ├── test.py               # Test, TestQuestion, TestAttempt, StudentAnswer
│   │   └── user.py               # User + password hashing
│   │
│   ├── services/
│   │   ├── aptitude.py           # Timed attempt lifecycle and server-side scoring
│   │   ├── eligibility.py        # Criterion-by-criterion eligibility engine
│   │   ├── notifications.py      # Notification creation and deadline reminders
│   │   ├── readiness.py          # Weighted readiness analytics
│   │   └── resumes.py            # Secure resume validation/storage
│   │
│   ├── static/
│   │   ├── css/style.css
│   │   ├── images/logo.svg
│   │   └── js/app.js
│   │
│   └── templates/
│       ├── base.html
│       ├── _macros.html
│       ├── _flash.html
│       ├── _pagination.html
│       ├── layouts/              # dashboard shell + sidebar
│       ├── main/ auth/ errors/
│       ├── student/ placements/ aptitude/ coding/ analytics/
│       ├── tpo/ admin/ manage/
│       └── ...                   # 55 templates in total
│
├── tests/                        # 106 pytest tests + isolated fixtures
├── instance/                     # Generated at runtime; ignored by Git
│   └── uploads/resumes/          # Private resume storage
├── .env.example                  # Safe configuration template
├── .gitignore
├── config.py                     # Development / Testing / Production config
├── pytest.ini
├── requirements.txt
├── run.py                        # Development entry point
├── schema.sql                    # Importable MySQL schema (20 tables)
└── README.md
```

---

## Database design

The schema is normalized and uses foreign keys, unique constraints and indexes. It contains **20 tables**:

| Area | Tables |
| --- | --- |
| Accounts and profile | `users`, `student_profiles`, `student_skills`, `resumes` |
| Companies and drives | `companies`, `placement_drives`, `eligibility_criteria`, `eligible_branches`, `required_skills` |
| Applications | `applications`, `application_status_history` |
| Aptitude | `questions`, `tests`, `test_questions`, `test_attempts`, `student_answers` |
| Coding | `coding_questions`, `bookmarked_questions`, `completed_coding_questions` |
| Notifications | `notifications` |

Key design choices:

- `users` stores authentication and role; student academics live in `student_profiles` (1:1).
- Skills are separate rows in `student_skills`, not comma-separated text.
- A drive has one `eligibility_criteria` row, plus child tables for allowed branches and required skills.
- A student gets at most one application per drive (`UNIQUE(drive_id, student_id)`).
- Application status history is a separate append-only table.
- Tests and questions use `test_questions` as a many-to-many join table.
- Each attempt has its own `student_answers`; answer correctness is stored server-side.
- Coding bookmarks and completions use unique join tables per user/question.
- Notifications are per user with read/unread state.

### ER diagram

```mermaid
erDiagram
    USERS ||--o| STUDENT_PROFILES : "has one"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ PLACEMENT_DRIVES : "creates"
    USERS ||--o{ QUESTIONS : "creates"
    USERS ||--o{ TESTS : "creates"
    USERS ||--o{ CODING_QUESTIONS : "creates"
    USERS ||--o{ APPLICATIONS : "updates"
    USERS ||--o{ APPLICATION_STATUS_HISTORY : "changes"
    USERS ||--o{ BOOKMARKED_QUESTIONS : "bookmarks"
    USERS ||--o{ COMPLETED_CODING_QUESTIONS : "completes"

    STUDENT_PROFILES ||--o{ STUDENT_SKILLS : "has"
    STUDENT_PROFILES ||--o{ RESUMES : "uploads"
    STUDENT_PROFILES ||--o{ APPLICATIONS : "submits"
    STUDENT_PROFILES ||--o{ TEST_ATTEMPTS : "takes"

    COMPANIES ||--o{ PLACEMENT_DRIVES : "offers"
    PLACEMENT_DRIVES ||--o| ELIGIBILITY_CRITERIA : "defines"
    PLACEMENT_DRIVES ||--o{ ELIGIBLE_BRANCHES : "allows"
    PLACEMENT_DRIVES ||--o{ REQUIRED_SKILLS : "requires"
    PLACEMENT_DRIVES ||--o{ APPLICATIONS : "receives"

    APPLICATIONS ||--o{ APPLICATION_STATUS_HISTORY : "logs"

    TESTS ||--o{ TEST_QUESTIONS : "contains"
    QUESTIONS ||--o{ TEST_QUESTIONS : "used in"
    TESTS ||--o{ TEST_ATTEMPTS : "attempted in"
    TEST_ATTEMPTS ||--o{ STUDENT_ANSWERS : "records"
    QUESTIONS ||--o{ STUDENT_ANSWERS : "answered in"

    CODING_QUESTIONS ||--o{ BOOKMARKED_QUESTIONS : "bookmarked in"
    CODING_QUESTIONS ||--o{ COMPLETED_CODING_QUESTIONS : "completed in"

    USERS {
        int id PK
        string full_name
        string email UK
        string password_hash
        string role
        boolean is_active
        datetime last_login_at
    }

    STUDENT_PROFILES {
        int id PK
        int user_id FK,UK
        string usn UK
        string branch
        decimal cgpa
        decimal tenth_percentage
        decimal twelfth_percentage
        int graduation_year
        int active_backlogs
        int previous_backlogs
    }

    COMPANIES {
        int id PK
        string name UK
        string industry
        string website
    }

    PLACEMENT_DRIVES {
        int id PK
        int company_id FK
        int created_by_id FK
        string job_role
        decimal package_lpa
        string status
        date application_open_date
        date application_deadline
    }

    ELIGIBILITY_CRITERIA {
        int id PK
        int drive_id FK,UK
        decimal min_cgpa
        int max_active_backlogs
        int max_previous_backlogs
        decimal min_tenth_percentage
        decimal min_twelfth_percentage
        int graduation_year
    }

    APPLICATIONS {
        int id PK
        int drive_id FK
        int student_id FK
        int updated_by_id FK
        string status
        datetime applied_at
    }

    APPLICATION_STATUS_HISTORY {
        int id PK
        int application_id FK
        int changed_by_id FK
        string status
        string remarks
        datetime changed_at
    }

    TESTS {
        int id PK
        string title
        string category
        int duration_minutes
        boolean is_active
    }

    QUESTIONS {
        int id PK
        string category
        text question_text
        string correct_option
        string difficulty
        boolean is_active
    }

    TEST_ATTEMPTS {
        int id PK
        int test_id FK
        int student_id FK
        datetime started_at
        datetime expires_at
        datetime submitted_at
        int score
        decimal percentage
        string status
    }

    STUDENT_ANSWERS {
        int id PK
        int attempt_id FK
        int question_id FK
        string selected_option
        boolean is_correct
    }

    CODING_QUESTIONS {
        int id PK
        string title
        string topic
        string difficulty
        string practice_url
        boolean is_active
    }

    NOTIFICATIONS {
        int id PK
        int user_id FK
        string title
        string category
        boolean is_read
        datetime created_at
    }
```

The importable version of the final schema is in [`schema.sql`](schema.sql). It contains `CREATE DATABASE`/`USE`, `utf8mb4`, indexes and foreign keys. The app can also create the same tables with `flask init-db`.

---

## Eligibility engine

Eligibility is always evaluated in `app/services/eligibility.py` against database values. The browser never receives a client-side boolean that it can change.

The engine checks, when configured on a drive:

| Criterion | Comparison |
| --- | --- |
| Minimum CGPA | student CGPA ≥ required CGPA |
| Eligible branch | student's branch is in the allowed branch list |
| Active backlogs | student active backlogs ≤ maximum |
| Previous backlogs | student previous backlogs ≤ maximum |
| 10th percentage | student percentage ≥ minimum |
| 12th / diploma percentage | student percentage ≥ minimum |
| Graduation year | exact match |
| Required skills | student has every required skill (normalized aliases included) |

Rules:

- A missing student value **fails** the criterion and is labelled `Not provided`.
- Missing profile fields are collected and shown to the student.
- A drive with no criteria is eligible, but the student still needs core academic fields to apply.
- The apply route re-runs the whole check and also blocks:
  - drafts and unpublished drives;
  - applications before the opening date or after the deadline;
  - duplicate applications.
- The database unique constraint is the final duplicate guard under concurrent requests.

Example result shown to the student:

| Criterion | Required | Student | Result |
| --- | --- | --- | --- |
| Minimum CGPA | 7.5 | 7.9 | Pass |
| Eligible branch | CSE, ISE, ECE | ISE | Pass |
| Active backlogs | Maximum 0 | 1 | Fail |
| Required skills | Python, SQL | Python | Fail |

---

## Readiness score

The weighted formula is:

```
Readiness = Aptitude × 0.25
          + Logical Reasoning × 0.20
          + Technical Knowledge × 0.25
          + Coding × 0.30
```

Where:

- **Aptitude** = average percentage of completed attempts in the *Quantitative Aptitude* category.
- **Logical** = average percentage of completed attempts in *Logical Reasoning*.
- **Technical** = average percentage of completed attempts in *Technical MCQ*.
- **Coding** = completed active coding questions ÷ total active coding questions × 100.

Important behaviour:

- Only completed attempts count. In-progress and expired attempts do not inflate the score.
- The overall readiness score is shown **only when all four components have data**.
- Otherwise the page displays a clear incomplete-data message and the missing components instead of a misleading number.
- The page also shows component scores, weights, strongest and weakest areas, suggestions, a trend chart, attempt counts, coding completion and topic progress.
- Verbal Ability can be practised and appears in category analytics, but it is not one of the four weighted readiness components required by the project specification.

---

## Security implementation

| Area | Implementation |
| --- | --- |
| Passwords | Salted Werkzeug password hashes; plaintext passwords are never stored. |
| Sessions | Flask-Login with `session_protection="strong"`, HTTPOnly cookies and `SameSite=Lax`. Student and staff workspaces use separate signed cookies so both can stay signed in at once. |
| CSRF | Flask-WTF CSRF on all POST forms and state-changing routes. |
| RBAC | Reusable `student_required`, `tpo_required`, `admin_required` and `staff_required` decorators. |
| SQL injection | SQLAlchemy parameterized queries and ORM relationships. |
| Server validation | WTForms validators plus custom uniqueness, range and relationship checks. |
| Resume uploads | Extension allow-list, MIME check, file-signature check, DOCX ZIP/macro validation and size limit. |
| Resume storage | Random filenames under `instance/uploads/resumes/`, outside `static/`; no direct public URL. |
| Resume access | Owner, TPO or admin only. |
| Inactive accounts | Blocked on every request and logged out. |
| Admin account actions | Protected password reset and activate/deactivate routes. |
| Notification links | Restricted to local URLs to avoid open-redirect abuse. |
| Errors | Custom 400/403/404/413/500 pages; database rollback on 500. |
| Headers | `nosniff`, `SAMEORIGIN`, referrer policy and permissions policy. |
| Secrets | `.env` excluded from Git; `.env.example` contains placeholders only. |

Recommended production changes:

- Set a long random `SECRET_KEY`.
- Set `SESSION_COOKIE_SECURE=true` and serve over HTTPS.
- Use a dedicated MySQL user with a strong password instead of `root`.
- Serve with Waitress (Windows) or Gunicorn (Linux), not the Flask development server.
- Add antivirus scanning for uploads and a retention policy.

---

## Local setup on Windows with XAMPP MySQL

The project is developed and tested on Windows with XAMPP MariaDB 10.4.22, Python 3.13 and PyMySQL. The commands below use PowerShell.

### Prerequisites

- Windows 10/11
- Python 3.10 or newer (3.13 recommended)
- XAMPP with MySQL/MariaDB
- A modern browser
- Internet access for the Bootstrap, Bootstrap Icons, Google Fonts and Chart.js CDNs

### 1. Start MySQL and create the database

1. Open the **XAMPP Control Panel** and start **MySQL**.
2. Create the database with phpMyAdmin or the MySQL CLI:

```powershell
& "C:\xampp\mysql\bin\mysql.exe" -u root -e "CREATE DATABASE IF NOT EXISTS placement_portal CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

If your MySQL root account has a password, add `-p` and update `DATABASE_URL` accordingly.

### 2. Open the project and create a virtual environment

```powershell
cd "C:\Users\nairy\Downloads\Placement Prep"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, either allow it for the current process:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

or skip activation and call the interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Create `.env`

```powershell
Copy-Item .env.example .env
notepad .env
```

Minimum local configuration:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret
DATABASE_URL=mysql+pymysql://root:@127.0.0.1:3306/placement_portal?charset=utf8mb4
FLASK_ENV=development
FLASK_DEBUG=1
PORT=5000
MAX_CONTENT_LENGTH_MB=5
SESSION_LIFETIME_HOURS=8
SESSION_COOKIE_SECURE=false
```

Generate a strong secret with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

If the MySQL password contains special characters, URL-encode it in `DATABASE_URL` (for example `@` becomes `%40`).

### 4. Create the tables

Use either the Flask CLI:

```powershell
.\.venv\Scripts\python.exe -m flask --app run.py init-db
```

or import the supplied SQL schema:

```powershell
cmd /c '"C:\xampp\mysql\bin\mysql.exe" -u root < schema.sql'
```

`schema.sql` creates the `placement_portal` database if needed and creates all 20 tables. It contains `DROP TABLE IF EXISTS` statements, so do not import it over data you want to keep.

### 5. Create the first administrator

The portal starts empty. Create an administrator account with:

```powershell
.\.venv\Scripts\python.exe -m flask --app run.py create-admin
```

You will be prompted for a full name, email address and password. The password must be at least 8 characters. This is the only account that has to be created outside the app: after signing in, the administrator can create TPO accounts, and students can register themselves from the sign-in page. No default passwords or sample records are inserted.

### 6. Run the application

```powershell
.\.venv\Scripts\python.exe run.py
```

Open **http://127.0.0.1:5000**.

Alternative Flask CLI command:

```powershell
.\.venv\Scripts\python.exe -m flask --app run.py run --debug
```

### 7. Optional useful CLI commands

```powershell
# Create an additional admin account interactively
.\.venv\Scripts\python.exe -m flask --app run.py create-admin

# Create in-app deadline reminders for drives closing in the next 3 days
.\.venv\Scripts\python.exe -m flask --app run.py send-deadline-reminders --days 3
```

### Optional: use SQLite for a quick local check

The app is designed for MySQL. The automated tests use an in-memory SQLite database through `TestingConfig`; the setup instructions assume MySQL. If you want a temporary SQLite database, set:

```dotenv
DATABASE_URL=sqlite:///placement_portal.db
```

and run `flask init-db` followed by `flask create-admin`. This is only a convenience fallback; MySQL is the intended database for the submission.

---

## Creating accounts

The database starts with no users, companies, drives, questions, applications or notifications.

| Account type | How it is created |
| --- | --- |
| Administrator | `flask create-admin` (command line) |
| TPO | Admin dashboard → **TPO Accounts** → **New TPO** |
| Student | Self-registration at `/auth/register` |

There are no default credentials and no sample records. Choose a strong password when creating the first administrator. After that, sign in and use the administrator or TPO workspace to add companies, placement drives, eligibility criteria, aptitude questions, tests and coding questions. Students can then register and complete their profiles.

### First-run checklist

1. Start MySQL and create the `placement_portal` database.
2. Create the tables with `flask init-db` or import `schema.sql`.
3. Run `flask create-admin` and choose your own email and password.
4. Start the app and sign in at `/auth/login` (choose the **Staff** tab for the administrator account).
5. Create TPO accounts, then add the placement content you need.
6. Share the student registration link with students.

**Presentation tip:** student and staff sign-in use independent sessions. You can sign in as the administrator in one tab, open `/auth/login?portal=student` in another tab, sign in as a student, and use both dashboards at the same time without one login replacing the other.

---

## Testing

The project has an automated test suite of **106 tests**. Tests use an isolated in-memory SQLite database, a temporary upload folder and CSRF disabled only in the test environment.

Run the suite:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Expected result:

```text
106 passed
```

### Test coverage

| Test file | What it verifies |
| --- | --- |
| `tests/test_auth_rbac.py` | Login redirects, wrong passwords, inactive accounts, case-insensitive email, registration rules, logout POST, safe `next` URL, anonymous redirects, role isolation, admin restrictions. |
| `tests/test_profile_resume.py` | Profile/skills update, unique email/USN, academic validation, valid PDF/DOCX upload, fake PDF rejection, macro DOCX rejection, active-resume replacement, owner-only delete and authorised download. |
| `tests/test_eligibility_applications.py` | Every eligibility criterion, missing values, no-criteria drives, profile prerequisite, pass/fail pages, apply flow, duplicate/expired/too-early/ineligible blocking, draft visibility, ownership, eligible-student listing. |
| `tests/test_notifications_status.py` | Status history, notifications on status change, unchanged-status handling, invalid status, student restrictions, read/mark-all ownership, deadline reminder deduplication, drive-publish targeting, broadcasts, local-link validation, admin-only delete. |
| `tests/test_aptitude.py` | Answer-key secrecy, server-side scoring, invalid answers, duplicate submit idempotency, attempt resume, expiry auto-finalization, history and staff access, empty-test guard. |
| `tests/test_readiness_coding.py` | Incomplete-data readiness, 25/20/25/30 weights, in-progress exclusion, coding completion capping, bookmark/complete toggles, filters and inactive visibility, analytics pages. |
| `tests/test_admin_manage.py` | Deletion safeguards, drive creation/edit validation, category-consistent tests, coding creation + notification, CSV export, TPO creation/login, deactivation, password reset, student edit, results/statistics pages, TPO directory. |
| `tests/test_pages_smoke.py` | Public pages, every student page, every TPO page, every admin page, missing-row 404s and the health endpoint. |

The tests also cover business safeguards such as refusing to delete referenced companies/drives/tests/questions and ensuring notifications are owner-scoped.

---

## Troubleshooting

### `Can't connect to MySQL server on '127.0.0.1'`

- Start **MySQL** from the XAMPP Control Panel.
- Confirm the service is listening on port 3306.
- Check the host/port in `DATABASE_URL`.

### `Unknown database 'placement_portal'`

Create it:

```powershell
& "C:\xampp\mysql\bin\mysql.exe" -u root -e "CREATE DATABASE IF NOT EXISTS placement_portal CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

Then run `flask init-db` or import `schema.sql`.

### `Access denied for user 'root'@'localhost'`

Your MySQL root password does not match `DATABASE_URL`. Update the URL, for example:

```dotenv
DATABASE_URL=mysql+pymysql://root:yourpassword@127.0.0.1:3306/placement_portal?charset=utf8mb4
```

URL-encode special characters in the password.

### No accounts exist yet

The database is intentionally empty after setup. Create the first administrator:

```powershell
.\.venv\Scripts\python.exe -m flask --app run.py create-admin
```

Then sign in, create TPO accounts and let students register from `/auth/register`. There are no default credentials.

### Sign-in fails

- Check that the account was created and is active.
- Emails are case-insensitive, but passwords are case-sensitive.
- If you cannot access the administrator account, create a new administrator with `flask create-admin` or reset the database deliberately.

### `400 Bad Request` / CSRF token expired

- Refresh the page and submit the form again.
- Ensure cookies are enabled.
- Do not keep a stale form open for a very long time (for example, an old login or application tab).

### Resume upload is rejected

The upload must:

- be a real PDF (starts with `%PDF-`) or a valid DOCX ZIP structure;
- have a `.pdf` or `.docx` extension;
- be at most 5 MB by default;
- not be macro-enabled or corrupted.

A file renamed from another format to `.pdf` is rejected because the signature is checked.

### `413 Request Entity Too Large`

Increase `MAX_CONTENT_LENGTH_MB` in `.env`, restart the app, and verify the file is within the new limit. The default is 5 MB.

### Charts or icons do not load

Bootstrap, Bootstrap Icons, Google Fonts and Chart.js are loaded from CDNs. On an offline machine, the page content still works but chart rendering and some icons may be missing. For fully offline use, download those assets into `app/static/` and update `base.html`.

### PowerShell will not activate the virtual environment

Use a process-scoped policy bypass:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Or call `.\.venv\Scripts\python.exe` directly for every command.

### Port 5000 is already in use

Change `PORT` in `.env` and restart, or stop the process using port 5000.

### Tables exist but the schema is out of date

This project uses `flask init-db` / `schema.sql` for the mini-project setup. For iterative development you can also initialize Flask-Migrate:

```powershell
.\.venv\Scripts\python.exe -m flask --app run.py db init
.\.venv\Scripts\python.exe -m flask --app run.py db migrate -m "initial schema"
.\.venv\Scripts\python.exe -m flask --app run.py db upgrade
```

For a clean reset, drop and recreate the database with `schema.sql`, then run `flask create-admin` again. Back up any data you want to keep first.

---

## UI tour and report screenshots

Sign in with the accounts you create to capture report screenshots. The following screens are implemented and covered by the automated test suite:

| Screen | URL | Suggested report caption |
| --- | --- | --- |
| Landing page | `/` | Portal overview and featured drives |
| Login | `/auth/login` | Student and staff sign-in with independent sessions |
| Student dashboard | `/student/dashboard` | Student placement overview |
| Profile and skills | `/student/profile` | Academic profile and profile completion |
| Resume management | `/student/resume` | Validated resume upload |
| Drive listing | `/placements/` | Searchable placement drives |
| Eligibility checker | `/placements/eligibility-checker` | Criterion-by-criterion eligibility |
| Drive eligibility detail | `/placements/<id>/eligibility` | Pass/fail breakdown before applying |
| Application tracking | `/student/applications` | Application status and history |
| Aptitude tests | `/aptitude/` | Timed test catalogue |
| Aptitude result | `/aptitude/result/<id>` | Server-evaluated score and review |
| Coding practice | `/coding/` | Easy/Medium/Hard coding bank |
| Readiness analytics | `/analytics/` | Weighted readiness score and charts |
| Notifications | `/student/notifications` | Read/unread placement notifications |
| TPO dashboard | `/tpo/dashboard` | Placement statistics and drive activity |
| Manage drives | `/manage/drives` | Drive CRUD and publication workflow |
| Eligible students | `/manage/drives/<id>/eligible-students` | Server-side eligible student list |
| Manage applications | `/manage/applications` | Status updates and CSV export |
| Admin dashboard | `/admin/dashboard` | Platform-wide administration |
| Admin statistics | `/admin/statistics` | System statistics and charts |

For a clean screenshot set, use a desktop viewport around 1440 × 900. The layout is responsive and also supports a collapsed sidebar on smaller screens.

---

## Limitations and future work

This is a complete academic mini project, not a production SaaS. Current limitations are deliberate:

- **In-app notifications only.** Email, SMS and push delivery are not configured.
- **No online compiler or judge.** Coding practice tracks bookmarks and self-reported completion; it does not execute student code.
- **No resume parsing or ranking.** Resume text is not extracted or scored.
- **No external company submission.** Applications are internal placement-office records; the portal does not post to company career sites.
- **No interview scheduling/calendar integration.** Status tracking is supported, but room/panel scheduling is not.
- **No automated recommendations or machine learning.** Eligibility and readiness are transparent rule-based calculations.
- **No email verification or self-service password reset.** Admin can reset passwords; students cannot recover passwords by email.
- **Coding completion is student-reported.** There is no automated verification of external practice.
- **Aptitude retakes are unlimited.** Readiness uses completed attempts, so repeated practice is allowed by design.
- **CDN front-end assets.** Full offline use requires vendoring Bootstrap, Bootstrap Icons, fonts and Chart.js.
- **Development server by default.** `run.py` starts Flask's development server; production should use Waitress/Gunicorn, HTTPS and secure cookies.
- **Basic upload validation, no antivirus scan.** Signature and archive checks reject common fakes but do not replace malware scanning.
- **No multi-college tenancy.** The schema models one placement cell/college context.

Possible extensions:

- Email/SMS notification workers and calendar invites.
- A code execution service or integration with an online judge.
- Resume parsing and keyword matching against drive skills.
- Interview scheduling with panels and feedback forms.
- Company self-service accounts.
- Exportable PDF reports and placement offers analytics.
- Two-factor authentication and audit logs.
- Role-specific dashboards with more granular permissions.

---

## Academic notes

- The repository contains both a runtime table creator (`flask init-db`) and a portable SQL schema (`schema.sql`), so the database can be demonstrated from either a Python workflow or phpMyAdmin.
- Server-side eligibility and aptitude scoring are the core technical contributions; the UI is intentionally thin and only renders server results.
- The test suite uses SQLite only for speed and isolation; the delivered application is intended to run on MySQL/MariaDB as required.

---

**PlacementPro** — built with Flask, MySQL, Bootstrap and Chart.js.
