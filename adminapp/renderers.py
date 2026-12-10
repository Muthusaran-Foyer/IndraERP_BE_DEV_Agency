from rest_framework.renderers import JSONRenderer

class CustomRenderer(JSONRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = renderer_context.get('response') if renderer_context else None
        
        status_code = response.status_code if response else 200
        is_success = 200 <= status_code < 400
        
        # If the view is returning a Response but it's empty, data is None
        if data is None:
            data = {}
            
        custom_data = {
            'success': is_success,
            'message': 'Success' if is_success else 'An error occurred',
            'data': {},
            'errors': []
        }
        
        # If it's already properly formatted (e.g., from an exception handler or a custom view)
        if isinstance(data, dict) and 'success' in data and ('data' in data or 'errors' in data):
            # Fill in missing fields to ensure standard format
            custom_data['success'] = data.get('success', is_success)
            custom_data['message'] = data.get('message', custom_data['message'])
            custom_data['data'] = data.get('data', {})
            custom_data['errors'] = data.get('errors', [])
            return super().render(custom_data, accepted_media_type, renderer_context)
            
        if not is_success:
            # If it's an error and not formatted, it's generic error data
            custom_data['errors'] = data if isinstance(data, list) else [data]
        else:
            # Success payload
            custom_data['data'] = data
        
        return super().render(custom_data, accepted_media_type, renderer_context)
