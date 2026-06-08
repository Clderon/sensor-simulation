FROM python:3.9-slim

WORKDIR /app

COPY ./ .

RUN pip install --no-cache-dir spyne lxml pymongo

EXPOSE 8001

CMD ["python", "soap_service.py"]
