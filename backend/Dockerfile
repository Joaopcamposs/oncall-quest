FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/app ./app
ENV PATH="/app/.venv/bin:$PATH" \
    SCENARIOS_DIR=/scenarios \
    DATABASE_URL=sqlite:////data/oncall.db
COPY scenarios /scenarios
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
