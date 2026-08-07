FROM python:3.13-slim

WORKDIR /app
COPY server.py /app/server.py
COPY app /app/app

ENV PYTHONDONTWRITEBYTECODE=1
ENV DONDEQUEDA_HOST=0.0.0.0
ENV DONDEQUEDA_PORT=8080
ENV DONDEQUEDA_DB=/data/dondequeda.db

VOLUME ["/data"]
EXPOSE 8080

CMD ["python", "server.py"]
