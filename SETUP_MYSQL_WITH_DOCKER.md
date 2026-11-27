# Set up MySQL in Docker for Bulk API Runner

> **Context for an AI assistant.** Use this file as the full brief. Your job: start a MySQL 8.4 container with `docker compose`, then fill in the `.env` file in the project root so the app can connect. Follow the steps in order. Ask the user before doing anything outside this project folder.

## What the project expects

- `docker-compose.yml` in the project root defines two MySQL 8.4 services:
  - `db`: the main database, exposed on `127.0.0.1:${MYSQL_PORT}` (default `3307`).
  - `db-test`: a throw-away database for pytest, only started with `--profile test`, on `127.0.0.1:${MYSQL_TEST_PORT}` (default `3308`).
- The app itself runs on the host with `python run.py`. Only MySQL runs in Docker.
- `.env` is read by Docker Compose and by the app. It is git-ignored. Never commit it, and never print its secret values in chat or logs.
- `.env.example` lists every key. Copy it to `.env` if `.env` does not exist yet.

## Variables to fill in `.env`

| Key | What to put | Notes |
|---|---|---|
| `MYSQL_ROOT_PASSWORD` | A strong random password | Required by compose. Used for admin tasks only. |
| `MYSQL_DATABASE` | `bulk_runner` | Name of the main database. Keep the default unless the user asks otherwise. |
| `MYSQL_USER` | A non-root name, for example `bulk_runner` | Required by compose. The app must use this user, not root. |
| `MYSQL_PASSWORD` | A strong random password | Required by compose. |
| `MYSQL_PORT` | `3307` | Host port. Change it only if 3307 is taken. |
| `DATABASE_URL` | `mysql+pymysql://<MYSQL_USER>:<MYSQL_PASSWORD>@127.0.0.1:<MYSQL_PORT>/<MYSQL_DATABASE>?charset=utf8mb4` | Must match the values above exactly. |
| `MYSQL_TEST_DATABASE` | `bulk_runner_test` | Optional. Only for tests. |
| `MYSQL_TEST_PORT` | `3308` | Optional. Only for tests. |
| `TEST_DATABASE_URL` | `mysql+pymysql://<MYSQL_USER>:<MYSQL_PASSWORD>@127.0.0.1:<MYSQL_TEST_PORT>/bulk_runner_test?charset=utf8mb4` | Optional. Only for tests. The user must be the same `MYSQL_USER`, because compose grants it on the test database too. |

Leave the optional app settings (`APP_PORT`, `SCRIPT_TIMEOUT_SECONDS`, and the others) as they are in `.env.example`.

### Password rules

- Use only letters and digits (for example, 32 random characters). This avoids URL-encoding problems in `DATABASE_URL`.
- If the user insists on special characters, percent-encode them in `DATABASE_URL` (for example `@` becomes `%40`, `#` becomes `%23`, `/` becomes `%2F`). Compose reads the raw value from `MYSQL_PASSWORD`.
- Generate passwords with a command such as `openssl rand -hex 24`. Write them straight into `.env` and do not echo them back to the user.

## Steps

1. **Check Docker.** Run `docker --version` and `docker compose version`. If either fails, tell the user to install and start Docker Desktop, then stop.

2. **Prepare `.env`.**
   - If `.env` does not exist, copy `.env.example` to `.env`.
   - If `.env` exists, keep its existing values unless the user asks to change them.
   - Fill `MYSQL_ROOT_PASSWORD`, `MYSQL_USER`, `MYSQL_PASSWORD`, `DATABASE_URL`, and (optionally) the test values, following the table above.

3. **Start MySQL.** From the project root, run:
   ```bash
   docker compose up -d db
   ```

4. **Wait until it is healthy.** Run `docker compose ps db` and wait for `healthy` (this can take up to about 30 seconds on first start). If it stays `unhealthy` or exits, run `docker compose logs db --tail 50` and report the error.

5. **Check the login.** Run:
   ```bash
   docker compose exec db mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" -e "SELECT 1;" bulk_runner
   ```
   Run it so that the shell reads the values from `.env` (for example `set -a; . ./.env; set +a` first). Do not print the password. If you see `Access denied`, see the troubleshooting section.

6. **Start the app.** Run `python run.py`. The app applies the migrations (`alembic upgrade head`) and loads the seed collection on first start. It then prints the address it runs on, normally `http://127.0.0.1:8765`.

7. **Optional: test database.** Run `docker compose --profile test up -d db-test`, then `pytest`.

8. **Report back.** Tell the user the container is healthy, the app is running, and which port is used. Do not repeat any password.

## Troubleshooting

- **`Access denied` when the app starts.** The MySQL container keeps the credentials it was first created with. If `MYSQL_USER` or `MYSQL_PASSWORD` changed after the first start, either change them back, or delete the volume and start again. Deleting the volume erases all data, so ask the user first:
  ```bash
  docker compose down
  docker volume rm bulk_runner_mysql_data
  docker compose up -d db
  ```
- **`Unknown database`.** `MYSQL_DATABASE` in `.env` does not match the database name in `DATABASE_URL`.
- **`Cannot reach MySQL`.** The container is not running or not healthy. Check `docker compose ps`. Also check that `MYSQL_PORT` in `.env` matches the port in `DATABASE_URL`.
- **Required variable missing.** Compose stops with `Set ... in .env`. Fill in the named key.
- **Port already in use.** Change `MYSQL_PORT` to another free port (for example `3317`) and update `DATABASE_URL` to match.

## Rules

- Do not commit `.env`.
- Do not expose MySQL beyond `127.0.0.1`. The compose file already binds it there; keep it that way.
- Do not run the app with the root user. Use `MYSQL_USER`.
- Do not delete the Docker volume without asking the user first.
