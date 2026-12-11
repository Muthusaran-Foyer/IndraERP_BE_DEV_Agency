# Use an official Python runtime as a parent image
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DJANGO_SETTINGS_MODULE=core.settings

# Set work directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . /app/

# Create logs directory
RUN mkdir -p /app/logs

# Collect static files (optional, depending on your setup)
# RUN python manage.py collectstatic --noinput

# Expose port 8005
EXPOSE 8005

# Run Gunicorn with ASGI application for Django Channels & WebSockets
CMD ["gunicorn", "-c", "gunicorn.conf.py", "core.asgi:application"]


# 1, Build the Docker Image=> docker build -t indra-erp-api .
# 2. Run the Container => docker run -d -p 8005:8005 --env-file .env --name erp-production indra-erp-api
# python run_waitress.py
