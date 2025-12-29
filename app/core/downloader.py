import yt_dlp
import asyncio
import os
import json
from concurrent.futures import ThreadPoolExecutor

class YTDLPService:
    def __init__(self):
        # Check if local ffmpeg exists, otherwise rely on system path (None)
        local_ffmpeg = os.path.abspath("bin/ffmpeg")
        if os.path.exists(local_ffmpeg):
            self.ffmpeg_location = local_ffmpeg
        else:
            self.ffmpeg_location = None

        # Ensure downloads directory exists
        if not os.path.exists("downloads"):
            os.makedirs("downloads")

    def extract_info(self, url: str):
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
        }
        if self.ffmpeg_location:
            ydl_opts['ffmpeg_location'] = self.ffmpeg_location

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return info

    def download_video(self, url: str, format_id: str, output_template: str, progress_hook):
        ydl_opts = {
            'format': format_id + "+bestaudio/best" if format_id != "best" else "bestvideo+bestaudio/best",
            'outtmpl': output_template,
            'ffmpeg_location': self.ffmpeg_location,
            'progress_hooks': [progress_hook],
            'noplaylist': True,
            'quiet': True,
        }
        
        if "audio" in format_id or format_id == "bestaudio":
             ydl_opts['format'] = 'bestaudio/best'

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

downloader = YTDLPService()
