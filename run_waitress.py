import os
from waitress import serve
from core.wsgi import application

# Waitress is a production-quality pure-Python WSGI server with very acceptable performance.
# It is the recommended way to run Django in production on Windows.

if __name__ == '__main__':
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
    
    print("Starting Waitress server on http://0.0.0.0:8000")
    print("This is a production-grade multi-threaded server for Windows.")
    
    # Run the server with 6 threads (adjust based on your CPU cores)
    serve(application, host='0.0.0.0', port=8000, threads=6)
