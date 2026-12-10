from rest_framework.views import exception_handler

def custom_exception_handler(exc, context):
    """
    Global exception handler for the API.
    Formats exceptions into the standard error format.
    """
    response = exception_handler(exc, context)

    if response is not None:
        errors = []
        if isinstance(response.data, dict):
            for field, value in response.data.items():
                if isinstance(value, list):
                    for err in value:
                        errors.append(f"{field}: {err}")
                else:
                    errors.append(f"{field}: {value}")
        elif isinstance(response.data, list):
            for err in response.data:
                errors.append(str(err))
        else:
            errors.append(str(response.data))
            
        # Format the response data for the renderer
        response.data = {
            'success': False,
            'message': 'A validation or processing error occurred.',
            'errors': errors
        }
    return response
