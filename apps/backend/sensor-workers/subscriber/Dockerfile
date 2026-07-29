FROM python:3.9-slim

WORKDIR /app

COPY sensor_subscriber/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY sensor_subscriber/ .

CMD ["python", "subscriber.py"]
