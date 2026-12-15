# Dormitory Management System — Web client

The browser app for students and administrators. It talks only to the monolith's `/api`.

## Stack

- React 19 + TypeScript, built with Vite
- [Mantine](https://mantine.dev) for components: it has a full set of form inputs, tables,
  modals and a responsive app shell, so phones work without extra CSS (NFR-08)
- React Router
- [Tabler icons](https://tabler.io/icons) and the Inter font, bundled with the app (no external requests)

## Run it locally

Start the backend first (from `monolith/`, see [its README](../monolith/README.md)). Its `.env` needs
`COOKIE_SECURE=false`, because the dev server is plain http.

```powershell
uvicorn app.main:app --reload
```

Then, in another terminal:

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:5173. The dev server forwards `/api` to `http://localhost:8000`, so the
page and the API share one address: the session cookie is sent and the backend needs no CORS.

Admins cannot register through the site; create one from the terminal, in `monolith/`:

```powershell
.venv\Scripts\python.exe -m app.modules.identity.cli create-admin admin@example.com "Admin Name"
```

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Dev server with hot reload on port 5173 |
| `npm run typecheck` | Type-check only |
| `npm run build` | Type-check and build to `dist/` |

## Layout

```
src/
  api/client.ts      fetch wrapper: cookies, the X-CSRFToken header, ApiError
  api/types.ts       shapes of the API's JSON (mirror monolith/app/modules/*/schemas.py)
  auth/              who is logged in (checks /api/auth/me on load)
  components/        layout, status badge, error alert, history, applicant form
  pages/             one file per screen
  i18n/              English (en.ts) and Bulgarian (bg.ts) texts, the language switch, date formats
  labels.ts          colours, the admin's next steps, which documents are read automatically
```

**Languages.** Every text is in `i18n/en.ts` and `i18n/bg.ts`; `bg.ts` is typed as `en.ts`, so
`npm run typecheck` fails if a key is missing. Components read them with `const t = useT()`. The
language is chosen with the switch in the sidebar or on the login page, kept in `localStorage`, and on
the first visit follows the browser (`bg*` → Bulgarian, otherwise English).

**Authentication.** Login sets an HttpOnly session cookie that JavaScript cannot read. Login and
`/api/auth/me` also return a CSRF token; the client keeps it in memory and sends it as
`X-CSRFToken` with every POST, PATCH, PUT and DELETE.

**Errors.** The API answers errors as `{"error": {"code", "message", "details"}}`. `ErrorAlert`
words the message from `code` in the chosen language (the server's English `message` if the code is
not in `errors`), plus `details.fields` (422 validation, by each field's `code` and `params`) or
`details.missing` (422 on submit). Notifications are worded from their `status` and `reason`.

**Admin actions.** `ADMIN_ACTIONS` in `labels.ts` mirrors the transitions table in
`monolith/app/modules/applications/service.py`, only to decide which buttons to show. The server checks
every change again, so keep the two in step when the table changes.

## Screens

| Path | Who | State |
|---|---|---|
| `/login`, `/register` | visitors | done |
| `/application` | student | done: create, edit, submit, see status, reasons and history |
| `/admin/dashboard` | admin | done: home page with new, in review and approved applications, free places and occupancy |
| `/admin/applications` | admin | done: list with search, status filter and pages |
| `/admin/applications/:id` | admin | done: applicant's data, history, review actions |
| `/notifications` | student | done: status changes made by an admin, unread count in the menu |
| `/admin/reports` | admin | done: floor plan of a dormitory (who is in which room, by floor), occupancy, applications by status with a date filter |

Until the documents module exists, the backend reports the student status certificate as
missing on every submission, so a student cannot submit yet.

## Production

`npm run build` writes static files to `dist/`. Serve them from the same origin as the API
(the plan in the architecture document: nginx serves `dist/` and forwards `/api` to the
monolith), and route unknown paths to `index.html` so links like `/admin/applications/…` work.
