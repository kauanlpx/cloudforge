FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
RUN addgroup --system worker && adduser --system --ingroup worker worker

RUN pip install --no-cache-dir redis==5.2.1 httpx==0.28.1 "psycopg[binary]==3.2.3"
COPY worker/ /app/
RUN chown -R worker:worker /app

USER worker
CMD ["python", "main.py"]
