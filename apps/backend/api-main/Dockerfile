FROM python:3.9-slim

WORKDIR /app

COPY fastapi_app/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY fastapi_app/ .

EXPOSE 80

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "80"]
