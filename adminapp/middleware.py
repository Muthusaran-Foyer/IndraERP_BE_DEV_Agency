import logging
import time

logger = logging.getLogger('adminapp')

class APILoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith('/api/'):
            return self.get_response(request)

        start_time = time.time()
        
        response = self.get_response(request)
        
        user = getattr(request, 'user', None)
        user_id = user.id if user and user.is_authenticated else 'Anonymous'
        
        execution_time = round((time.time() - start_time) * 1000, 2)
        
        msg = f"User:{user_id} - Method:{request.method} - EndPoint:{request.path} - Status:{response.status_code} - Time:{execution_time}ms"
        
        if response.status_code >= 400:
            logger.error(msg)
        else:
            logger.info(msg)
            
        return response
