FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=40s \
  CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 2100), 3).close()"]
CMD ["python", "-u", "server.py"]
