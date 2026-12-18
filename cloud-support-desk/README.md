# CloudDesk — Three-Tier Support Desk

A portfolio project showing how a browser frontend, Python API, and PostgreSQL database work together. It also demonstrates cloud support habits: checking service health, following logs, validating configuration, and troubleshooting service dependencies.

## Features

- Searchable and filterable support ticket queue with create and status update actions.
- PostgreSQL storage that survives container restarts.
- API liveness and database readiness endpoints.
- API startup retry and useful service logs.
- Three Docker Compose services: `frontend`, `backend`, and `db`.

## Architecture

```mermaid
flowchart LR
    User[Browser] -->|HTTP :8080| Frontend[Frontend: Nginx + HTML/CSS/JS]
    Frontend -->|/api requests| API[Backend: Flask REST API]
    API -->|SQL via psycopg| DB[(PostgreSQL 16)]
    DB -->|Persistent volume| Volume[(postgres_data)]
```

The browser talks to Nginx. Nginx serves the page and forwards `/api/...` requests to Flask over the private Compose network. Flask reads and writes records in PostgreSQL. The database port is not published to the host.

## Run locally

### Prerequisites

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and start it.
2. Install Git if you want to publish the project.
3. Open a terminal in this project folder.

### Start the application

```bash
docker compose up --build -d
```

Compose builds the frontend and API images, starts PostgreSQL, waits for its health check, then starts the API and frontend. The first API startup creates a demo schema and sample tickets.

Open **http://localhost:8080**. Create a ticket or change its status, then refresh the page. PostgreSQL keeps the ticket on the named `postgres_data` volume.

Useful commands:

```bash
docker compose ps                 # service state and health
docker compose logs -f            # logs from all tiers
docker compose logs -f backend    # API and database-connection messages
docker compose down               # stop containers; keep database data
docker compose down -v            # stop and delete database data
```

## Understand one request, step by step

1. Your browser opens `http://localhost:8080`. The **frontend tier** is an Nginx container serving `frontend/index.html`, `styles.css`, and `app.js`.
2. The page's JavaScript requests `/api/tickets` and `/api/stats`. It does not need to know the API container's address.
3. Nginx sees the `/api/` path and forwards it to the `backend` service. Compose provides private DNS, so the name `backend` resolves inside the Compose network.
4. Flask matches the URL to a route in `backend/app.py`. For example, `GET /api/tickets` queries the `Ticket` model.
5. SQLAlchemy reads `DATABASE_URL` and uses `psycopg` to connect to the `db` service.
6. PostgreSQL returns rows. Flask converts them to JSON, Nginx passes the response through, and the browser renders the tickets.
7. To create a ticket, the browser sends JSON, Flask validates it, and PostgreSQL stores the new row on the persistent volume.

## Health checks and support practice

- `GET /api/health` is a **liveness** check: is the API process responding?
- `GET /api/ready` is a **readiness** check: can the API run `SELECT 1` against PostgreSQL? It returns HTTP `503` if the database cannot be reached.
- Compose waits for the database health check before starting the API, and for API readiness before starting Nginx.
- The API retries its initial database connection and logs each retry. Ticket creation and status changes are also logged.

Try these troubleshooting exercises:

1. Run `docker compose ps` and identify whether a service is unhealthy.
2. Run `docker compose logs backend` and locate the startup or readiness message.
3. Open `http://localhost:8080/api/ready` to see the readiness response through Nginx.
4. Stop PostgreSQL with `docker compose stop db`, refresh the health status, and inspect API logs. Restore it with `docker compose start db`.
5. Restart the API with `docker compose restart backend`; confirm the sample tickets remain.

A useful support workflow is: state the symptom, identify the failing layer, check health and logs, test the dependency, make one change, then verify recovery.

## API reference

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | API liveness |
| `GET` | `/api/ready` | API and database readiness |
| `GET` | `/api/tickets` | List tickets |
| `POST` | `/api/tickets` | Create a ticket (`title`, `description`, `category`, `priority`) |
| `PATCH` | `/api/tickets/<id>` | Change ticket `status` or `priority` |
| `GET` | `/api/stats` | Dashboard ticket counts |

Valid priorities: `Low`, `Medium`, `High`, `Critical`. Valid statuses: `Open`, `In Progress`, `Resolved`.

Example:

```bash
curl -X POST http://localhost:8080/api/tickets \
  -H "Content-Type: application/json" \
  -d '{"title":"Cannot reach internal DNS","description":"VPN is connected but internal hostnames fail.","category":"Networking","priority":"High"}'
```

## Repository map

```text
cloud-support-desk/
├── backend/
│   ├── app.py              # Flask routes, model, validation, checks, logs
│   ├── requirements.txt    # Python dependencies
│   └── Dockerfile          # Backend container image
├── frontend/
│   ├── index.html          # Dashboard structure
│   ├── styles.css          # Responsive styling
│   ├── app.js              # Browser behavior and API calls
│   ├── nginx.conf          # Static hosting and API reverse proxy
│   └── Dockerfile          # Frontend container image
├── compose.yaml            # Local three-service deployment
├── .env.example            # Local configuration example
└── .gitignore
```

## Publish on GitHub

1. Create a new empty GitHub repository, such as `cloud-support-desk`.
2. In this project folder, run:

   ```bash
   git init
   git add .
   git commit -m "Build three-tier cloud support desk"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/cloud-support-desk.git
   git push -u origin main
   ```

3. After launching the app, add a screenshot of the dashboard to this README.
4. Replace `YOUR-USERNAME` with your GitHub username. Do not commit real passwords or cloud credentials. `.env` is ignored by Git; `.env.example` contains local-only demo defaults.

## AWS deployment path

This project runs locally and does not create cloud resources. A good next learning milestone is to deploy the same tiers on AWS:

1. Push the frontend and API container images to **Amazon ECR**.
2. Run the frontend and API as separate **ECS Fargate** services in private subnets.
3. Put an **Application Load Balancer** in public subnets and route browser traffic to the frontend service.
4. Use **Amazon RDS for PostgreSQL** in private subnets. Allow database port 5432 only from the API task security group.
5. Store the database URL/password in **AWS Secrets Manager**. Grant the API task a least-privilege IAM task role to read that secret.
6. Send container logs to **CloudWatch Logs** and create alarms for unhealthy tasks or high resource use.
7. Add HTTPS using **ACM** on the load balancer and a DNS name in **Route 53**.

Before a public production deployment, plan network access, IAM, secret rotation, backups, TLS, and cost controls. The local Compose password is for learning only.

## Current scope and next improvements

This is a learning/demo app. It uses Flask's development server and `db.create_all()` to create the schema for a fresh database. Before production, replace the development server with a production WSGI server such as Gunicorn, use versioned migrations (for example, Alembic), add authentication and authorization, automated tests, stricter request schemas, and a managed secret store.

Suggested roadmap:

- Add unit and API integration tests.
- Add versioned database migrations.
- Add GitHub Actions to build the images and run checks.
- Add login and role-based access.
- Deploy with ECS and RDS using infrastructure as code.
- Add a CloudWatch dashboard, alarms, and a short incident runbook.

## Interview explanation

> “I built a three-tier support dashboard. Nginx serves the frontend and reverse-proxies API requests, a Flask service validates requests and exposes liveness/readiness endpoints, and PostgreSQL stores tickets on a persistent volume. I containerized each tier with Docker Compose and used health checks, dependency ordering, environment-based configuration, and logs to make troubleshooting easier. My next step is deploying the containers on ECS Fargate with RDS, Secrets Manager, and CloudWatch.”

Be ready to draw the request path and demonstrate one troubleshooting case. Explain what you observed in the logs and which layer you isolated as the cause.
