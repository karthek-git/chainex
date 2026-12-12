# Chainex: rules in plain language -> a purchase plan.
# Built and started as described in challenge/INTERFACE.md, section 1. The OpenAI key comes only from OPENAI_API_KEY.
# Stage 1: build the web app. Node is only a build tool; the final image has none.
FROM docker.io/library/node:24-slim AS web
WORKDIR /web
COPY src/web/package.json src/web/package-lock.json ./
RUN npm ci
COPY src/web ./
RUN npm run build

# Stage 2: the service, which also serves the built app.
FROM docker.io/library/python:3.12-slim

WORKDIR /app
COPY requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
# challenge/ is the starter kit, unchanged (checker, data); src/ is our application, including its own planner.py.
COPY challenge/tests challenge/tests
COPY challenge/data challenge/data
COPY challenge/bonus challenge/bonus
COPY src src
COPY --from=web /web/dist src/web/dist

ENV PYTHONPATH=/app/src
# The final test sets DB_PATH and PORT and mounts the database folder.
ENV DB_PATH=/app/challenge/data/db.sqlite
ENV PORT=8000

# The plan without rules is always the same for the same data: calculate it now, at build time,
# so that the container is ready within seconds even on 4 CPUs. The cache is keyed by a hash of
# the data, so a different database is recalculated at start.
RUN python -m chainex.precompute

EXPOSE 8000
CMD ["python", "-m", "chainex.server"]
