FROM python:3.12-slim
WORKDIR /app
COPY . /app
ENV PORT=8000 DB_PATH=/data/uniqlo_plus.sqlite3
RUN mkdir -p /data
EXPOSE 8000
CMD ["python", "server.py"]
