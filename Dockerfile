FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

COPY warehouse_optimizer.c server.py ./
COPY public ./public

RUN gcc -Wall -Wextra -O2 warehouse_optimizer.c -o warehouse_optimizer

ENV HOST=0.0.0.0
ENV PORT=8000
ENV SEED_PRESET=1

EXPOSE 8000

CMD ["python", "-u", "server.py"]
