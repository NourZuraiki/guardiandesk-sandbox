FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY orchestrator/requirements.txt /tmp/guardiandesk-requirements.txt
RUN pip install --no-cache-dir -r /tmp/guardiandesk-requirements.txt

COPY orchestrator/ /app/orchestrator/
COPY dashboard/ /app/dashboard/
RUN mkdir /app/data && chown 10001:10001 /app/data

USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn orchestrator.app:app --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1"]
