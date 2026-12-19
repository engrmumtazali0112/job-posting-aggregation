# Deploying JobBoard to Railway

Project **dynamic-simplicity / production**. Two services from the same GitHub repo:

| Service | Root Directory | Railway Config File | Public URL (example) |
|---|---|---|---|
| `job-posting-aggregation` (backend) | `backend` | `/backend/railway.toml` | `https://job-posting-aggregation-production.up.railway.app` |
| `frontend` | `frontend` | `/frontend/railway.toml` | `https://frontend-production-xxxx.up.railway.app` |

Plus a `Postgres` database service (your canvas has none yet) or a Neon URL.

> **Important:** Railway does not look for `railway.toml` inside the Root Directory. Until you set **Railway Config File** to the absolute path, the toml is ignored and only the Procfile start command is used (no pre-deploy migration, no health check).

---

## 1. What I found and what changed

| File | Finding | Change |
|---|---|---|
| `backend/railway.toml` | Start command OK (`0.0.0.0:$PORT`), but no migration step, no health check, no proxy headers. Also not applied, because the config path was never set. | Added `preDeployCommand = ["python -m app.migrate"]`, `--proxy-headers`, `healthcheckPath = "/api/health"`. |
| `backend/Procfile` | Same command, no proxy headers. Railpack's fallback if the toml is not linked. | Added `--proxy-headers`. |
| `backend/.python-version` | `3.12`. Matches the CI workflow (`python-version: "3.12"`) and every pin in requirements. | None. (Your PC runs 3.14; that's fine locally.) |
| `backend/requirements.txt` | `groq==1.7.0` plus a second unpinned `groq` line at the end. | Removed the duplicate. |
| `backend/app/database.py` | Already converts `postgres://` and `postgresql://` to `postgresql+psycopg://`, keeps `postgresql+psycopg://`, keeps `?sslmode=require`, has `pool_pre_ping` and `connect_timeout=30`. | None. |
| `backend/app/migrate.py` | Idempotent: `create_all`, adds only missing columns, `DROP NOT NULL` is a no-op the second time, the backfill only touches jobs with no company. It also waits/retries for a sleeping DB and exits 1 on failure (blocks a bad deploy). | None. |
| `backend/app/config.py` | Raises `SECRET_KEY must be set in production` when `ENVIRONMENT=production` and the key is the default. | None. |
| `backend/app/create_admin.py` | Crashed with a unique-violation if the email already existed; no usage message. | Now idempotent: creates the admin, or resets that user's password and sets `role=admin`. |
| `backend/app/scheduler.py` | `RUN_SCHEDULER=false` is supported (read with `os.getenv`, not in `config.py`). No `__main__`, so `python -m app.scheduler` would just exit. | None (worker not needed, see section 6). |
| `backend/package.json` | Supabase JS packages inside the Python backend; nothing in Python uses them. | Not changed. Optional cleanup below. |
| `frontend/src/api.js` | No hardcoded localhost. Uses `VITE_API_URL`, empty means same-origin `/api`, which goes to the Vite dev proxy locally. | Also accepts `VITE_API_BASE_URL` as an alias. |
| `frontend/vite.config.js` | Dev proxy `/api` to `127.0.0.1:8000`. | None. Dev keeps working with no env var. |
| `frontend/railway.toml` | Missing. | New: build `npm run build`, start `npx serve -s dist -l tcp://0.0.0.0:$PORT` (SPA fallback for React Router). |
| `frontend/vercel.json`, `frontend/api/job-meta.js` | Vercel-only: `/api` rewrite to Railway and server-rendered social preview tags. `job-meta.js` still defaults to the old `onrender.com` URL. | None. Unused on Railway. |
| `.github/workflows/main.yml` | Runs `python -m app.ingest` against the production DB **every 30 minutes**, in addition to the in-app scheduler. | None. See troubleshooting, "scheduler duplicate". |
| root `vite.config.js` | Stray copy outside `frontend/`. | Optional cleanup below. |

---

## 2. Frontend option: A (second Railway service)

| | Verdict |
|---|---|
| **A. Second Railway service, `serve -s dist`** | **Chosen.** Independent deploys, Railway-native, `$PORT` binding, SPA fallback. Costs one small always-on service. |
| B. FastAPI serves `dist` | Needs Node inside the Python image, couples frontend to backend deploys, and the catch-all route collides with `/api` and `/docs`. Not worth it. |
| C. Vercel | Already wired in your repo (`vercel.json` rewrites `/api` to the Railway backend, so there's no CORS at all) and keeps WhatsApp/LinkedIn link previews via `api/job-meta.js`. Valid and free, just not Railway-native. |

With A you lose the server-rendered link previews for `/jobs/:id` (crawlers see the default `index.html` tags). If those matter, keep the frontend on Vercel.

`vite preview` was not chosen: Vite says it's not meant for production, and newer Vite rejects unknown hosts in preview unless you set `preview.allowedHosts`.

---

## 3. Railway dashboard clicks

### 3a. Database (your canvas only has the backend)
1. Canvas → **+ Create** → **Database** → **PostgreSQL**. Keep the name `Postgres` (the variable reference below uses it).
2. If you use Neon instead, skip this and paste the Neon URL as `DATABASE_URL` (with `?sslmode=require`).

> Your 324 jobs live in whatever DB your local `backend/.env` points at. A new Railway Postgres starts empty. Either point `DATABASE_URL` at that same database, or copy the data with `pg_dump`/`pg_restore`.

### 3b. Backend service `job-posting-aggregation`
1. **Settings → Source → Root Directory**: `backend`
2. **Settings → Config-as-code → Railway Config File**: `/backend/railway.toml`
3. **Settings → Build**: builder **Railpack** (leave Build Command empty).
4. **Settings → Deploy**: leave Start Command / Pre-deploy Command empty in the UI (the toml sets them; UI values would override).
5. **Settings → Deploy → Replicas**: `1` (scheduler and volume both need a single replica).
6. **Settings → Networking → Public Networking → Generate Domain** (port: let Railway detect; if asked, use the value of `$PORT`, usually `8080`).
7. **Variables → Raw Editor**: paste block 4a → **Update Variables** → **Deploy**.
8. **Volume** (resumes): right-click the service on the canvas (or **+ Create → Volume**) → attach to `job-posting-aggregation` → **Mount path** `/app/uploads`.
   Railpack puts the `backend/` contents at `/app`, and `UPLOAD_DIR=uploads` resolves against the backend folder, so files land in `/app/uploads/resumes/`.

### 3c. Frontend service
1. Canvas → **+ Create** → **GitHub Repo** → same repo. Rename the service to `frontend` (**Settings → Service Name**). The CORS reference in 4a uses this name.
2. **Settings → Source → Root Directory**: `frontend`
3. **Settings → Config-as-code → Railway Config File**: `/frontend/railway.toml`
4. **Settings → Networking → Generate Domain**.
5. **Variables → Raw Editor**: paste block 4b → **Deploy**.
6. **Watch Paths** (optional, avoids rebuilding both on every push): backend `/backend/**`, frontend `/frontend/**`.

---

## 4. Raw Editor blocks (no real secrets in here)

### 4a. Backend (`job-posting-aggregation`)

Generate the secret key on your PC first and paste it over the placeholder:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

```env
DATABASE_URL=${{Postgres.DATABASE_URL}}
SECRET_KEY=PASTE_THE_64_CHAR_VALUE_FROM_THE_COMMAND_ABOVE
ENVIRONMENT=production
REQUIRE_APPROVAL=true
CORS_ORIGINS=https://${{frontend.RAILWAY_PUBLIC_DOMAIN}},http://localhost:5173
SITE_URL=https://${{frontend.RAILWAY_PUBLIC_DOMAIN}}
PUBLIC_BASE_URL=https://${{RAILWAY_PUBLIC_DOMAIN}}
FORWARDED_ALLOW_IPS=*
STALE_JOB_DAYS=30
UPLOAD_DIR=uploads
MAX_UPLOAD_MB=5
RUN_SCHEDULER=true
INGEST_INTERVAL_MINUTES=1440
TELEGRAM_SHARE_AGGREGATED=false
GROQ_API_KEY=
OPENROUTER_API_KEY=
LINKEDIN_ACCESS_TOKEN=
LINKEDIN_COMPANY_ID=
JOOBLE_API_KEY=
GITHUB_TOKEN=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Notes:
- **`ENVIRONMENT=production` makes the app refuse to boot with the default `SECRET_KEY`** (`RuntimeError: SECRET_KEY must be set in production`, see CHANGES.md step 4). Never leave `dev-secret-change-me`.
- `${{Postgres.DATABASE_URL}}` is the private URL (`postgres.railway.internal`, no egress fees, no `sslmode` needed). Only use `${{Postgres.DATABASE_PUBLIC_URL}}` when connecting from outside Railway (your PC, GitHub Actions).
- Neon instead: `DATABASE_URL=postgresql://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/neondb?sslmode=require` (URL-encode special characters in the password: `@`→`%40`, `#`→`%23`, `,`→`%2C`).
- If the frontend stays on Vercel, use `CORS_ORIGINS=https://your-app.vercel.app` and `SITE_URL=https://your-app.vercel.app` instead of the `${{frontend...}}` references. `PUBLIC_BASE_URL` can then be empty (resume links go through the Vercel `/api` rewrite).
- Don't set `PORT`; Railway injects it.
- Empty keys just disable that feature (AI articles, LinkedIn posting, Jooble, email).

### 4b. Frontend (`frontend`)

```env
VITE_API_URL=https://${{job-posting-aggregation.RAILWAY_PUBLIC_DOMAIN}}
VITE_SITE_URL=https://${{RAILWAY_PUBLIC_DOMAIN}}
VITE_GOOGLE_CLIENT_ID=
```

`VITE_*` values are compiled into the JS at build time. Railway passes service variables into the Railpack build, so they're picked up automatically, but **any change needs a redeploy** of the frontend.

---

## 5. Commands (PowerShell)

### 5a. Push the changes
```powershell
# from the repo root
cd frontend
npm install serve@^14
cd ..
git add backend/railway.toml backend/Procfile backend/requirements.txt backend/app/create_admin.py frontend/railway.toml frontend/src/api.js frontend/package.json frontend/package-lock.json DEPLOY-RAILWAY.md
git commit -m "Prepare Railway deploy: pre-deploy migration, proxy headers, frontend service"
git push
```
`npm install serve` is required: it adds `serve` to `package.json` **and** `package-lock.json`. Without the lock update, Railpack's `npm ci` fails.

Optional cleanup (unused files that can confuse builders):
```powershell
git rm backend/package.json backend/package-lock.json vite.config.js
git commit -m "Remove unused Node files from backend and stray root vite config"
git push
```

### 5b. Railway CLI
```powershell
npm install -g @railway/cli
railway login
# from the repo root
railway link            # pick: dynamic-simplicity -> production -> job-posting-aggregation
```

Migration (also runs automatically before every deploy). To run it by hand:
```powershell
railway ssh --service job-posting-aggregation -- python -m app.migrate --dry-run
railway ssh --service job-posting-aggregation -- python -m app.migrate
```

Create the first admin. Open an interactive shell **inside** the container, then type the command there:
```powershell
railway ssh --service job-posting-aggregation
```
```bash
python -m app.create_admin admin@example.com 'YOUR-STRONG-PASSWORD'
exit
```
Use the interactive shell for this. Passing a password with `#`, `@` or spaces through PowerShell's `railway ssh -- ...` strips the quotes, and the remote shell treats `#` as the start of a comment. The script is safe to rerun: if the email exists it resets the password and sets `role=admin`.

Run an ingest now:
```powershell
railway ssh --service job-posting-aggregation -- python -m app.ingest
```

Logs:
```powershell
railway logs --service job-posting-aggregation
railway logs --service frontend
```

---

## 6. Uploads and scheduler

**Uploads.** Without a volume, `/app/uploads` is wiped on every redeploy and every resume link 404s. Attach the volume (3b step 8). Caveats: a service with a volume can only have 1 replica, redeploys have a few seconds of downtime, and the pre-deploy container does **not** see the volume (migrations don't need it). If you skip the volume for the MVP, the limitation is already documented in `backend/app/storage.py` (header comment) and README's `UPLOAD_DIR` row. The longer-term fix is S3/R2 behind `save_resume()`/`delete_file()`.

**Scheduler.** With 1 replica, **keep `RUN_SCHEDULER=true` on the web service**. No worker. A separate worker only makes sense with 2+ web replicas, and then needs a small `__main__` runner in `scheduler.py` (there isn't one today, so `python -m app.scheduler` would exit immediately). The real duplicate today is the GitHub Action (`.github/workflows/main.yml`) that runs `python -m app.ingest` every 30 min against the same DB. Pick one:
- keep the in-app scheduler and change the workflow cron to something rare or remove the `schedule:` trigger, or
- keep the Action and set `RUN_SCHEDULER=false` on Railway (this also turns off job-alert emails and the AI scraper, which only the scheduler runs).

Also note: the scheduler runs an ingest at **every start**, so each deploy triggers one ingest.

---

## 7. Post-deploy checklist

Set these once in PowerShell (replace with your domains):
```powershell
$B = "https://job-posting-aggregation-production.up.railway.app"
$F = "https://frontend-production-xxxx.up.railway.app"
```

1. Health: `Invoke-RestMethod "$B/api/health"` returns `status : ok`
2. Docs: open `$B/docs` in the browser.
3. Admin login and job count:
   ```powershell
   $t = (Invoke-RestMethod -Method Post "$B/api/auth/login" -Body @{ username = "admin@example.com"; password = Read-Host "Admin password" }).access_token
   Invoke-RestMethod "$B/api/admin/stats" -Headers @{ Authorization = "Bearer $t" } | ConvertTo-Json -Depth 5
   (Invoke-WebRequest "$B/api/jobs?limit=1").Headers["X-Total-Count"]
   ```
4. Ingest:
   ```powershell
   Invoke-RestMethod -Method Post "$B/api/admin/ingest/run" -Headers @{ Authorization = "Bearer $t" } | ConvertTo-Json -Depth 5
   ```
   or `railway ssh --service job-posting-aggregation -- python -m app.ingest`
5. Frontend: open `$F`, then `$F/jobs` and `$F/admin` (direct load must not 404). DevTools → Network: requests go to `$B/api/...`, status 200, no CORS error in Console. CORS preflight check:
   ```powershell
   (Invoke-WebRequest "$B/api/health" -Headers @{ Origin = $F }).Headers["Access-Control-Allow-Origin"]
   ```
   must print `$F`.
6. Deploy logs (`railway logs --service job-posting-aggregation`, or the Deployments tab → View logs) should show:
   - Pre-deploy: `Connected.` and `Migration finished.`
   - `Uvicorn running on http://0.0.0.0:8080` (whatever `$PORT` is, **not** `127.0.0.1:8000`)
   - `[startup] email: ...` and `[ingest] ...`
   - **No** `SECRET_KEY must be set in production`, `Invalid DATABASE_URL`, `SSL`, or `Database is sleeping`.
7. Upload a resume, redeploy, and confirm the link still opens (proves the volume works).

---

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Railpack could not determine how to build the app` | Root Directory is `/` (no manifest at repo root) | Settings → Root Directory = `backend` (or `frontend`). |
| No pre-deploy step and no health check, even though `railway.toml` has them | Config file path not set; it doesn't follow Root Directory | Settings → Railway Config File = `/backend/railway.toml` (frontend: `/frontend/railway.toml`). |
| `Application failed to respond` / 502, logs show `127.0.0.1:8000` | Start command not using `$PORT` / `0.0.0.0`, or a UI Start Command overriding the toml | Clear the UI Start Command; the toml binds `0.0.0.0:$PORT`. Don't set `PORT` yourself. |
| Health check fails after ~2 min | App crashed at import (see next rows) or wrong domain port | Read deploy logs; Networking → domain port must equal the port in the `Uvicorn running on` line. |
| `RuntimeError: SECRET_KEY must be set in production` | `ENVIRONMENT=production` with the default key | Set a real `SECRET_KEY` (section 4a). |
| `Invalid DATABASE_URL ... it is empty` | Variable missing or `${{Postgres...}}` points at a service name that doesn't exist | Service must be named `Postgres` exactly, or edit the reference. |
| `could not translate host name "postgres.railway.internal"` | Private URL used from your PC / GitHub Actions | Use `DATABASE_PUBLIC_URL` outside Railway. |
| `SSL connection is required` / `sslmode` errors | Neon URL without `?sslmode=require` | Append `?sslmode=require`. |
| `password authentication failed` / `port must be a number` | Special characters in the password not URL-encoded | `@`→`%40`, `#`→`%23`, `,`→`%2C`. |
| Pre-deploy fails with `Database is sleeping` | Neon still waking up | Redeploy; or open the Neon console first. |
| Browser: `blocked by CORS policy` | Frontend domain missing from `CORS_ORIGINS`, trailing slash, or `http` vs `https` | `CORS_ORIGINS=https://<frontend-domain>` exactly; redeploy backend. |
| Frontend calls `https://<frontend>/api/...` and gets 404/HTML | `VITE_API_URL` was empty at build time | Set it on the frontend service, then **redeploy** (build-time var). |
| `/jobs/12` or `/admin` 404 on hard refresh | Static server without SPA fallback | Start command must use `serve -s dist`. |
| Frontend build: `npm ci` lockfile mismatch | `serve` added to package.json without updating the lock | Run `npm install serve@^14` in `frontend/` and commit `package-lock.json`. |
| Resume links 404 after a deploy | No volume; `/app/uploads` wiped | Attach a volume at `/app/uploads`. |
| Resume links point to the frontend domain | `PUBLIC_BASE_URL` empty while the frontend is on another domain | `PUBLIC_BASE_URL=https://${{RAILWAY_PUBLIC_DOMAIN}}`. |
| Duplicate jobs / ingest running too often | In-app scheduler **and** the GitHub Action every 30 min (or 2+ replicas each running the scheduler) | Keep 1 replica; disable one of the two ingest sources (section 6). |
| Emailed verify/reset links open `localhost:5173` | `SITE_URL` not set | `SITE_URL=https://<frontend-domain>`. |
| `create_admin` errors with `#` in password | PowerShell stripped the quotes | Run it inside `railway ssh` interactively. |
