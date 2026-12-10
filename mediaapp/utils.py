import os
import mimetypes

def detect_file_metadata(file_name):
    """
    Detects MIME type, extension, and media type from filename.
    Returns: (mime_type, extension, media_type)
    """
    mime_type, _ = mimetypes.guess_type(file_name)
    if not mime_type:
        mime_type = 'application/octet-stream'

    extension = os.path.splitext(file_name)[1].lower().replace('.', '')

    # Categorize type
    if mime_type.startswith('image/'):
        media_type = 'IMAGE'
    elif mime_type.startswith('video/'):
        media_type = 'VIDEO'
    elif mime_type.startswith('audio/'):
        media_type = 'AUDIO'
    else:
        # Fallback to extension check if mime type is generic
        video_exts = ['mp4', 'mov', 'avi', 'mkv', 'webm', 'flv']
        image_exts = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff']
        audio_exts = ['mp3', 'wav', 'ogg', 'm4a', 'aac', 'flac']
        
        if extension in video_exts:
            media_type = 'VIDEO'
        elif extension in image_exts:
            media_type = 'IMAGE'
        elif extension in audio_exts:
            media_type = 'AUDIO'
        else:
            media_type = 'DOCUMENT'

    return mime_type, extension, media_type
