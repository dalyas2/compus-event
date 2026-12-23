# AGENTS.md: Campus Events

Instructions for AI coding agents working in this repository.
Read this file fully before writing or changing any code.

## Project
s
Campus Events is a web app where organizers create university events and
students register for them. Events have limited capacity, so the system
supports a waiting list with automatic promotion.

Roles (every user has exactly ONE role): Student, Organizer, Admin.
Core entities: User, Event, Registration.

## Stack

- Python 3.11+, Django (server-side templates, Bootstrap 5, mobile-friendly)
- Database: SQLite for quick local work, PostgreSQL for tests in CI and production
- Tests: Django TestCase (`python manage.py test`)
- Config via environment variables only (never commit `.env`)

## Architecture

Pattern: MVC (Django MTV) plus a dedicated service layer.

| Layer | Location | Responsibility |
|---|---|---|
| Models | `models.py` | Data structure and DB constraints only. No business rules. |
| Services | `services/` | ALL business rules R1-R10 live here and nowhere else. |
| Views | `views.py` | Parse request, check permissions, call a service, return a response. |
| Forms | `forms.py` | Input validation (format only). |
| Templates | `templates/` | Display only. No business logic. |

Rules for layers:

- Views must call services. Views must not contain business rules
  and must not run ORM queries that change registrations.
- Services are plain Python functions/classes. They do not touch `request`.
- Templates only display values prepared by views/services. No `if`
  chains that decide capacity, waitlist or permission logic.

## Suggested structure

```
campus_events/          # Django project settings
accounts/               # custom User model with a single `role` field
events/
  models.py
  services/
    event_service.py        # create/edit/cancel events (R6, R7)
    registration_service.py # register/cancel (R1-R5)
  views.py
  forms.py
  permissions.py            # role-check decorators/mixins
  templates/events/
  tests/
templates/              # base layout
```

## Business rules (implement ONLY in services/)

- R1 Capacity: confirmed registrations of an event never exceed its capacity.
- R2 Waiting list: if the event is full, a new registration becomes Waitlisted
  at the end of the list.
- R3 Automatic promotion: when a Confirmed registration is cancelled, the first
  Waitlisted registration (by registration order) becomes Confirmed automatically.
- R4 No duplicates: one registration per student per event (Confirmed or
  Waitlisted). Also enforce with a database unique constraint on (user, event).
- R5 Started events: once the event start time has passed, register and
  cancel-registration are rejected.
- R6 Reducing capacity: an organizer cannot set capacity below the current
  number of Confirmed registrations.
- R7 Cancelled events: hidden from the public event list, but still shown on the
  My Events page of students already registered, with the status "Cancelled".

- R8 Registration deadline: an optional deadline, never after the start time, closes
  new registrations. Cancelling stays possible until the event starts.
- R9 Attendance: only the owning organizer can check in, only Confirmed
  registrations, and only from two hours before the start.
- R10 Feedback: only Confirmed registrants, only after the event has ended, one
  editable feedback per registration. Comments are shown without names.

Notifications are created only by services (promotion, cancellation, schedule change,
announcement, organizer request). Emails are sent after commit and never undo the work.
Show dates through the filters in `events/templatetags/jalali_tags.py`.

Registration status values: `CONFIRMED`, `WAITLISTED`.
Waitlist position = order of `created_at` (then `id`) among WAITLISTED
registrations of the same event.
Cancelling a registration deletes it (or marks it cancelled) and runs R3.

## Concurrency

- Register and cancel operations MUST run inside `transaction.atomic()`.
- Lock the Event row with `select_for_update()` before counting
  confirmed registrations or promoting from the waiting list.
- Never check capacity in a view or a template.
- Concurrency tests must run against PostgreSQL (SQLite ignores row locks).

## Access control (enforced on the server)
- Student: list/search/filter events, register, cancel own registration, see own
  registrations and waitlist position.
- Organizer: create events, edit/cancel ONLY events they own, see attendee list and waiting list (in order) of their own events.
- Admin: manage users, decide organizer requests, edit/cancel any event, delete events
  without registrations, all in the custom panel at `/management/`.
- Hiding a button in a template is NOT access control. Every view must check the
  role and ownership on the server and return 403/404 when not allowed.

## Database access

- Services are the only place allowed to create, change or delete
  `Registration` rows.
- Views may use simple read-only queries for listing and detail pages.
- No raw SQL unless explained in a comment.

## Testing requirements

- Every business rule R1-R10 needs at least one automated test, with a test
  name that mentions the rule (e.g. `test_r3_promotes_first_waitlisted`).
- Also test: login/logout, role restrictions (student, organizer, admin),
  organizer cannot edit another organizer's event, duplicate registration blocked,
  capacity respected under concurrent registrations, auto-promotion after cancel.
- All tests must pass before any task is considered done.
- Run tests with: `python manage.py test`
- GitHub Actions runs the tests on every push (`.github/workflows/tests.yml`).

## Coding standards

- Follow PEP 8. Use clear names. Keep functions small.
- Add a short docstring to each service function stating which rule(s) it enforces.
- Raise custom exceptions from services (e.g. `EventFullError`,
  `AlreadyRegisteredError`, `EventStartedError`); views catch them and show a
  friendly message.
- No secrets, passwords or database URLs in code. Use environment variables.
- `.env` and `db.sqlite3` must be in `.gitignore`.

## Seed data

Provide a management command (`python manage.py seed_demo`) that creates:
one admin, one organizer, two students, and several sample events
(including a full event and a past event). Demo passwords are non-sensitive.

## Working style for the agent

- Work in small steps: one feature per task. Explain what you changed.
- Do not change files unrelated to the current task.
- If a requirement is unclear, ask before guessing.
- After code changes, run the tests and report the result.