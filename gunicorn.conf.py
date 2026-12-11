import multiprocessing

# Gunicorn Configuration File
# https://docs.gunicorn.org/en/stable/configure.html

# Bind to 0.0.0.0 on port 8005
bind = "0.0.0.0:8005"

# The number of worker processes for handling requests.
# A positive integer generally in the 2-4 x $(NUM_CORES) range.
workers = multiprocessing.cpu_count() * 2 + 1

# The number of worker threads for handling requests (not used by async Uvicorn workers).
# threads = 4

# The type of workers to use. UvicornWorker is required for Django Channels (ASGI + WebSockets + HTTP)
worker_class = "uvicorn.workers.UvicornWorker"

# The maximum number of requests a worker will process before restarting.
# This prevents memory leaks.
max_requests = 1000
max_requests_jitter = 50

# Workers silent for more than this many seconds are killed and restarted.
timeout = 120

# Logging
# accesslog = "logs/gunicorn_access.log"
# errorlog = "logs/gunicorn_error.log"
# loglevel = "info"

# Logging
accesslog = "-"
errorlog = "-"
loglevel = "info"
capture_output = True

# Name of the process
proc_name = "indra_erp"
