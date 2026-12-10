import io
import sys
from PIL import Image
from django.core.files.uploadedfile import InMemoryUploadedFile

class ImageProcessor:
    @staticmethod
    def process_image(image_file, max_width=1920, quality=85):
        """
        Resizes if width > max_width, compresses the image, and generates a thumbnail.
        Returns:
            processed_file (InMemoryUploadedFile),
            thumbnail_file (InMemoryUploadedFile),
            width (int),
            height (int)
        """
        image_file.seek(0)
        img = Image.open(image_file)
        original_format = img.format or 'JPEG'
        
        # Resolve to standard color modes
        if img.mode in ('RGBA', 'LA') and original_format == 'JPEG':
            # Convert to RGB to support JPEG format
            background = Image.new('RGB', img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[-1])
            img = background
        elif img.mode not in ('RGB', 'RGBA', 'L'):
            img = img.convert('RGB')

        width, height = img.size

        # Resize if width exceeds max_width
        if width > max_width:
            ratio = max_width / float(width)
            new_height = int(float(height) * float(ratio))
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
            width, height = img.size

        # Compress processed image
        buffer = io.BytesIO()
        save_format = original_format if original_format in ('JPEG', 'PNG', 'WEBP', 'GIF') else 'JPEG'
        
        if save_format == 'JPEG':
            img.save(buffer, format=save_format, quality=quality, optimize=True)
        else:
            img.save(buffer, format=save_format, optimize=True)
            
        buffer.seek(0)
        processed_file = InMemoryUploadedFile(
            buffer,
            'ImageField',
            image_file.name,
            image_file.content_type,
            sys.getsizeof(buffer),
            None
        )

        # Generate thumbnail (bounding box 200x200)
        thumb_img = img.copy()
        thumb_img.thumbnail((200, 200), Image.Resampling.LANCZOS)
        
        thumb_buffer = io.BytesIO()
        thumb_img.save(thumb_buffer, format='JPEG', quality=75, optimize=True)
        thumb_buffer.seek(0)
        
        thumb_name = f"thumb_{image_file.name}"
        if '.' in thumb_name:
            thumb_name = '.'.join(thumb_name.split('.')[:-1]) + '.jpg'
        else:
            thumb_name += '.jpg'
            
        thumbnail_file = InMemoryUploadedFile(
            thumb_buffer,
            'ImageField',
            thumb_name,
            'image/jpeg',
            sys.getsizeof(thumb_buffer),
            None
        )

        return processed_file, thumbnail_file, width, height
