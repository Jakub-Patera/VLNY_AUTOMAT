import moviepy as mp
import os
import uuid

def convert_video_to_mp3(video_path, output_dir="uploads"):
    """
    Converts a video file to MP3 and deletes the original video.
    Returns the path to the MP3 file.
    """
    os.makedirs(output_dir, exist_ok=True)
    mp3_filename = f"{uuid.uuid4()}.mp3"
    mp3_path = os.path.join(output_dir, mp3_filename)
    
    try:
        print(f"Converting {video_path} to {mp3_path}...")
        video = mp.VideoFileClip(video_path)
        if video.audio is None:
            raise ValueError("Video file has no audio track.")
        
        video.audio.write_audiofile(mp3_path, codec='mp3')
        video.close()
        
        # Delete original video to save space as requested
        if os.path.exists(video_path):
            os.remove(video_path)
            print(f"Deleted original video: {video_path}")
            
        return mp3_path
    except Exception as e:
        print(f"Error during video conversion: {e}")
        if os.path.exists(mp3_path):
            os.remove(mp3_path)
        raise e
