FROM python:3.9-slim

WORKDIR /app

COPY sensor_publisher/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY sensor_publisher/ .

CMD ["python", "publisher.py"]
