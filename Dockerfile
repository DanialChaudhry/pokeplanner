FROM python:3.12-slim AS builder
WORKDIR /app
COPY pyproject.toml requirements.lock ./
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir -r requirements.lock
COPY src ./src
RUN pip install --no-cache-dir --no-deps .

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 platinum
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app
COPY alembic.ini ./
COPY migrations ./migrations
COPY examples ./examples
COPY scripts/serve_local.py ./scripts/
RUN mkdir data && chown platinum:platinum data
USER platinum
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn platinum.api:create_app --factory --host 0.0.0.0 --port 8000"]
