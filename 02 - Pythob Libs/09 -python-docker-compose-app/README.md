# Student Management — Streamlit + MySQL + Docker Compose

A simple CRUD application to add, view, search, update and delete student records.

## Architecture

- `frontend.py`: Streamlit user interface.
- `backend.py`: MySQL connection pool and CRUD functions.
- `mysql`: MySQL 8 database service.
- `docker-compose.yml`: starts the database and Streamlit app.

## Run

Install Docker Desktop and start it. Open a terminal in this folder:

```bash
docker compose up --build
```

Open the app at http://localhost:8501.

MySQL is exposed to your Windows host on port `3307` (inside Docker, the app connects to `mysql:3306`).

## Stop

```bash
docker compose down
```

Stop and delete the database volume (this permanently deletes saved student data):

```bash
docker compose down -v
```

## Useful commands

```bash
docker compose ps
docker compose logs -f streamlit
docker compose logs -f mysql
docker compose restart streamlit
```

## Demo database credentials

- Database: `student_db`
- User: `appuser`
- Password: `apppassword`
- Host port: `3307`

Change the demo passwords before using this outside a local learning environment. For production, use Docker secrets or environment variables and do not commit credentials.
