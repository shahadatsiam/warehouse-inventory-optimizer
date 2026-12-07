# Warehouse Inventory Optimizer (0/1 Knapsack)

Interactive warehouse inventory manager and optimizer powered by a C 0/1 Knapsack Dynamic Programming & Greedy solver (`warehouse_optimizer.c`), a zero-dependency Python HTTP server (`server.py`), and a web dashboard (`public/`).

## Run Locally (Windows)
- Double-click `start_dashboard.bat`, **or** run:
  ```powershell
  python "server.py"
  ```
- Open `http://127.0.0.1:8000`.

## Run Terminal C CLI
```powershell
gcc -Wall -Wextra warehouse_optimizer.c -o warehouse_optimizer.exe
.\warehouse_optimizer.exe
```

## Deploy a Permanent 24/7 Public Link (Free on Render)
This repo includes `Dockerfile` and `render.yaml` so the C solver compiles on Linux automatically:
1. Push this folder to a GitHub repository.
2. Sign in to [Render](https://render.com) with GitHub.
3. Click **New + → Blueprint** (or **Web Service**), select your GitHub repository, and deploy.
4. Render builds the Docker container (`gcc` + `python -u server.py`) and gives you a permanent `https://<your-app>.onrender.com` link you can share with anyone.
