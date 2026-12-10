from django.core.exceptions import ValidationError
from mediaapp.utils import detect_file_metadata

MAX_FILE_SIZE = 100 * 1024 * 1024  # 100 MB

ALLOWED_EXTENSIONS = {
    'jpg', 'jpeg', 'png', 'webp', 'gif',
    'mp4', 'mov', 'avi',
    'pdf', 'doc', 'docx', 'xls', 'xlsx', 'csv', 'txt'
}

def validate_file_size(value):
    if value.size > MAX_FILE_SIZE:
        raise ValidationError(f"File size exceeds the limit of 100 MB. Actual size: {value.size / (1024*1024):.2f} MB.")

def validate_file_extension(value):
    _, ext, _ = detect_file_metadata(value.name)
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"File extension '.{ext}' is not supported. Supported extensions: {', '.join(sorted(ALLOWED_EXTENSIONS))}.")
