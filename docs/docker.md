# Running CVere with Docker

`docker-compose.yml` runs the whole system in four containers. Nothing needs to be installed on
the machine except Docker (Docker Desktop on Windows or macOS, Docker Engine with the Compose
plugin on Linux).

| Service    | Image                                   | What it does                                                         |
|------------|-----------------------------------------|----------------------------------------------------------------------|
| `postgres` | `postgres:16`                           | The database, in the `pgdata` volume.                                |
| `ollama`   | `ollama/ollama`                         | The local model server; downloaded models live in `ollama-models`.   |
| `backend`  | built from `Dockerfile.backend`         | The API and its background workers. Runs `alembic upgrade head` on every start, then uvicorn on port 8000. Uploaded CVs and offer letters are in the `cvere-data` volume. |
| `frontend` | built from `Dockerfile.frontend`        | The built web app, served by nginx on port 8080, which forwards `/api` (and `/docs`) to the backend. |

## Start it (CPU only)

```bash
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:3b
```

The second command is needed once: the model is kept in the `ollama-models` volume. Then open
http://localhost:8080 (API documentation: http://localhost:8080/docs).

Create the first admin:

```bash
docker compose exec backend python -m backend.app.cli create-user --email you@example.com --name "Your Name" --role admin
```

Or load the synthetic demo data (see [the demo guide](demo-guide.md)) and read the generated
logins:

```bash
docker compose exec backend python -m scripts.seed_demo --yes
docker compose exec backend cat data/demo_credentials.txt
```

On the CPU, the 3B model takes tens of seconds per call, so a new application can take several
minutes to be assessed. Everything else (the pages, ranking, scheduling, decisions) does not
wait for the model.

## With an NVIDIA GPU

1. Install the NVIDIA driver and the
   [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
   on the host (on Windows, Docker Desktop with the WSL 2 backend and a current NVIDIA driver is
   enough).
2. In `docker-compose.yml`, uncomment the `deploy:` block of the `ollama` service.
3. `docker compose up -d`, then check that the model runs on the GPU:
   `docker compose exec ollama ollama ps` shows `100% GPU` while a request is running.

### Using an Ollama installed on the host instead

If Ollama already runs on the machine (for instance the Windows app, which uses the GPU without
any Docker setup), point the backend at it and leave the `ollama` container out:

```bash
LLM_BASE_URL=http://host.docker.internal:11434 docker compose up -d --build postgres backend frontend
```

`host.docker.internal` reaches the host from the backend container on Windows, macOS and Linux
(the compose file maps it on Linux). On Linux, Ollama must listen on more than 127.0.0.1 for
this: set `OLLAMA_HOST=0.0.0.0` for the Ollama service. The port mapping of the `ollama`
container (11434) also clashes with a host Ollama; remove it, or do not start that container.

## Settings

The compose file reads these from the shell or from a `.env` file next to it (Compose uses that
file only for the `${...}` values; the containers do not see the rest of it):

| Variable            | Default                  | Meaning                                                 |
|---------------------|--------------------------|---------------------------------------------------------|
| `CVERE_PORT`        | `8080`                   | The port the web app is published on.                   |
| `PUBLIC_BASE_URL`   | `http://localhost:8080`  | The address in candidates' status links; set it to the server's address on a lab PC or server. |
| `POSTGRES_PASSWORD` | `cvere`                  | Change it on anything reachable from other machines.    |
| `LLM_BASE_URL`      | `http://ollama:11434`    | Where the model server is.                              |
| `LLM_MODEL`         | `qwen2.5:3b`             | The model; pull it into Ollama first.                   |
| `VERIFICATION_MODE` | `online`                 | `off`, `offline` or `online` (see the README).          |
| `GITHUB_TOKEN`      | empty                    | Optional; raises the GitHub API limit.                  |
| `COOKIE_SECURE`     | `false`                  | The site is plain http; set `true` behind HTTPS.        |

On a server, put HTTPS in front of port 8080 (a reverse proxy such as Caddy or nginx), then set
`COOKIE_SECURE=true` and `PUBLIC_BASE_URL=https://your.host`.

## Everyday commands

```bash
docker compose logs -f backend          # follow the API and worker log
docker compose up -d --build backend    # rebuild after a code change
docker compose down                     # stop; the data stays in the volumes
docker compose down -v                  # stop and delete the database, uploads and models
```

Back up the database with
`docker compose exec postgres pg_dump -U cvere cvere > cvere-backup.sql`.
