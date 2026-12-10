import os
import uuid
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from mediaapp.models import MediaAsset
from mediaapp.utils import detect_file_metadata
from mediaapp.services.image_processor import ImageProcessor
from mediaapp.services.video_processor import VideoProcessor

class FileService:
    @staticmethod
    def handle_upload(uploaded_file, category, uploaded_by, description=""):
        """
        Coordinates the file classification, image resizing/compression,
        video metadata probing/thumbnail extraction, and database persistence.
        """
        original_name = uploaded_file.name
        size = uploaded_file.size
        mime_type, extension, media_type = detect_file_metadata(original_name)

        # Generate unique stored filename
        unique_id = uuid.uuid4()
        stored_name = f"{unique_id}_{original_name}"

        # Initialize instance attributes
        width = None
        height = None
        duration = None
        thumbnail_file = None
        file_to_save = uploaded_file

        # Process image
        if media_type == 'IMAGE':
            try:
                processed_image, thumb_file, img_w, img_h = ImageProcessor.process_image(uploaded_file)
                file_to_save = processed_image
                thumbnail_file = thumb_file
                width = img_w
                height = img_h
            except Exception:
                # Fallback to saving original file if Pillow fails
                pass

        # Create MediaAsset instance
        asset = MediaAsset(
            media_type=media_type,
            category=category,
            file_type=mime_type,
            original_name=original_name,
            stored_name=stored_name,
            mime_type=mime_type,
            extension=extension,
            size=size,
            width=width,
            height=height,
            duration=duration,
            description=description,
            uploaded_by=uploaded_by,
            status='ACTIVE'
        )

        # Assign file with unique stored name
        asset.file.save(stored_name, file_to_save, save=False)

        # Assign thumbnail if generated (for IMAGE)
        if thumbnail_file:
            asset.thumbnail.save(thumbnail_file.name, thumbnail_file, save=False)

        # Save to database to write file to disk
        asset.save()

        # Process video (requires local path on disk)
        if media_type == 'VIDEO':
            try:
                video_path = asset.file.path
                if os.path.exists(video_path):
                    vid_thumb, vid_w, vid_h, vid_dur = VideoProcessor.process_video(video_path)
                    
                    # Update metadata
                    asset.width = vid_w
                    asset.height = vid_h
                    asset.duration = vid_dur
                    
                    if vid_thumb:
                        asset.thumbnail.save(vid_thumb.name, vid_thumb, save=False)
                    
                    asset.save()
            except Exception:
                # Graceful fallback on video processing exception
                pass

        return asset
