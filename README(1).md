# Load-test Flask backend

## Run locally
```bash
pip install -r requirements.txt
SERVER_NAME=backend-1 python app.py          # http://localhost:5000
# production-like:
SERVER_NAME=backend-1 gunicorn -w 2 --threads 4 -b 0.0.0.0:5000 app:app
```

## Run 3 backends with Docker
```bash
docker build -t lb-backend .
docker run -d -p 5001:5000 -e SERVER_NAME=backend-1 lb-backend
docker run -d -p 5002:5000 -e SERVER_NAME=backend-2 lb-backend
docker run -d -p 5003:5000 -e SERVER_NAME=backend-3 lb-backend
```

## Endpoints
| Endpoint | Purpose |
|---|---|
| `GET /` | Dynamic HTML page showing the responding server |
| `GET /info` | Identity as JSON (also in `X-Backend-Server` header) |
| `GET /cpu?n=500000` | CPU load: prime sieve + loop up to n |
| `GET /cpu?ms=800` | CPU burn for a fixed time |
| `GET /memory?mb=100&hold=3` | Allocate 100 MB, hold 3 s |
| `GET /health` | 200 OK / 503 unhealthy |
| `POST /health/toggle` | Flip health state to test failover |

## Safety limits (env vars)
`MAX_CPU_N` (5 000 000), `MAX_CPU_MS` (10 000), `MAX_MEMORY_MB` (1024), `MAX_HOLD_S` (30), `WORKERS` (2), `PORT` (5000).

## Quick tests
```bash
for i in $(seq 6); do curl -s http://LB_IP/info | grep server; done   # round-robin check
ab -n 500 -c 20 "http://LB_IP/cpu?n=300000"                            # CPU stress
hey -n 200 -c 10 "http://LB_IP/memory?mb=50&hold=1"                    # memory stress
curl -X POST http://localhost:5001/health/toggle                       # simulate failure
```
