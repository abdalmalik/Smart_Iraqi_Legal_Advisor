FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY scripts ./scripts
COPY data ./data
COPY sql ./sql
COPY .env.example ./.env.example

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e ".[rag]"

EXPOSE 8080

CMD ["uvicorn", "iraqi_law_rag.interfaces.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]

