import os
import tempfile
import logging
import ffmpeg
from django.core.files.uploadedfile import SimpleUploadedFile

logger = logging.getLogger('mediaapp')

class VideoProcessor:
    @staticmethod
    def process_video(video_path):
        """
        Extracts video metadata (duration, width, height) and generates a thumbnail frame.
        Fails gracefully if ffmpeg/ffprobe is not found in system PATH.
        Returns:
            thumbnail_file (SimpleUploadedFile or None),
            width (int or None),
            height (int or None),
            duration (float or None)
        """
        width = None
        height = None
        duration = None
        thumbnail_file = None

        try:
            # Probe metadata
            probe = ffmpeg.probe(video_path)
            video_stream = next((stream for stream in probe['streams'] if stream['codec_type'] == 'video'), None)
            if video_stream:
                width = int(video_stream.get('width', 0)) or None
                height = int(video_stream.get('height', 0)) or None
                
            duration = float(probe.get('format', {}).get('duration', 0.0)) or None
            
            # Generate thumbnail frame at 1.0 second or middle of the video
            ss_time = min(1.0, (duration or 2.0) / 2.0)
            
            # Temporary file for the output frame
            with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_thumb:
                temp_thumb_path = temp_thumb.name
            
            try:
                # Capture frame
                (
                    ffmpeg
                    .input(video_path, ss=ss_time)
                    .filter('scale', 200, -1)
                    .output(temp_thumb_path, vframes=1)
                    .overwrite_output()
                    .run(quiet=True)
                )
                
                # Read frame back
                if os.path.exists(temp_thumb_path) and os.path.getsize(temp_thumb_path) > 0:
                    with open(temp_thumb_path, 'rb') as f:
                        thumb_data = f.read()
                    
                    thumb_name = f"thumb_{os.path.basename(video_path)}.jpg"
                    thumbnail_file = SimpleUploadedFile(
                        thumb_name,
                        thumb_data,
                        content_type='image/jpeg'
                    )
            finally:
                if os.path.exists(temp_thumb_path):
                    os.remove(temp_thumb_path)

        except FileNotFoundError:
            logger.warning("ffmpeg or ffprobe was not found in the system PATH. Skipping video metadata/thumbnail extraction.")
        except Exception as e:
            logger.warning(f"Error processing video file with ffmpeg: {str(e)}")

        return thumbnail_file, width, height, duration
