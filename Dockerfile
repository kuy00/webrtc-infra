FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt requirements.txt
RUN apt-get update \
    && python3 -m pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

ADD . .

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

CMD ["python", "server.py"]