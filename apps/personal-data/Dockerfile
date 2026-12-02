FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY personal_data ./personal_data

EXPOSE 8080

# Single process on purpose: the nightly retention job runs inside the app, so more
# workers would run it several times.
CMD ["uvicorn", "personal_data.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
