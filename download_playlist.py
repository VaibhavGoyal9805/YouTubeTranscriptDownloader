import sys
import os
import re
import time
import zipfile
import glob
import pandas as pd
from tqdm import tqdm
from youtube_transcript_api import YouTubeTranscriptApi
import yt_dlp

def sanitize_filename(name):
    """Sanitize string to be used as a filename."""
    name = str(name)
    name = re.sub(r'[\\/*?:"<>|]', "", name)
    name = re.sub(r'\s+', "_", name)
    return name.strip("_")

def get_playlist_info(playlist_url):
    """Extract playlist info using yt-dlp."""
    ydl_opts = {
        'extract_flat': True,
        'quiet': True,
        'no_warnings': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(playlist_url, download=False)
            if 'entries' not in info:
                return [info]
            return info['entries']
        except Exception as e:
            print(f"Error fetching playlist information: {e}")
            return []

def format_transcript_api(transcript):
    """Format transcript from youtube-transcript-api with timestamps."""
    lines = []
    for entry in transcript:
        start = entry['start']
        text = entry['text'].replace('\n', ' ')
        m, s = divmod(start, 60)
        h, m = divmod(m, 60)
        if h > 0:
            timestamp = f"[{int(h):02d}:{int(m):02d}:{int(s):02d}]"
        else:
            timestamp = f"[{int(m):02d}:{int(s):02d}]"
        lines.append(f"{timestamp} {text}")
    return "\n".join(lines)

def parse_vtt(filepath):
    """Parse a downloaded .vtt file and extract clean text with timestamps."""
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
    text_lines = []
    current_timestamp = None
    last_text = None
    
    for line in lines:
        line = line.strip()
        if not line or line == 'WEBVTT' or line.startswith('Kind:') or line.startswith('Language:') or line.startswith('Style:'):
            continue
            
        # Check for timestamp line (e.g. 00:00:01.000 --> 00:00:03.500 or 00:01.000 --> 00:03.500)
        timestamp_match = re.search(r'(\d{2}:\d{2}:\d{2}\.\d{3}|\d{2}:\d{2}\.\d{3})\s*-->', line)
        if timestamp_match:
            ts = timestamp_match.group(1).split('.')[0]
            # Ensure format is [HH:MM:SS] or [MM:SS]
            parts = ts.split(':')
            if len(parts) == 3 and parts[0] == '00':
                # Strip leading 00: if hours are zero to match API format
                ts = f"{parts[1]}:{parts[2]}"
            current_timestamp = f"[{ts}]"
            continue
            
        # It's a text line
        # Strip all HTML/XML tags (like <c>, <i>, etc)
        clean_text = re.sub(r'<[^>]+>', '', line).strip()
        
        # YouTube VTTs often duplicate lines due to scroll. Simple deduplication:
        if clean_text and clean_text != last_text:
            if current_timestamp:
                text_lines.append(f"{current_timestamp} {clean_text}")
            else:
                text_lines.append(clean_text)
            last_text = clean_text
            
    return '\n'.join(text_lines)

def download_vtt_fallback(video_url, out_dir, video_id):
    """Fallback to yt-dlp to download .vtt subtitles if API fails."""
    temp_tmpl = os.path.join(out_dir, f"{video_id}.%(ext)s")
    ydl_opts = {
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['en', 'hi', 'en-US', 'en-GB'], # Try English and Hindi
        'subtitlesformat': 'vtt',
        'outtmpl': temp_tmpl,
        'quiet': True,
        'no_warnings': True,
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])
            
        # Find the downloaded VTT file
        vtt_files = glob.glob(os.path.join(out_dir, f"{video_id}.*.vtt"))
        if vtt_files:
            vtt_file = vtt_files[0]
            formatted_text = parse_vtt(vtt_file)
            os.remove(vtt_file) # Clean up VTT
            return formatted_text
    except Exception as e:
        pass # Ignore yt-dlp errors here as it's a fallback
    
    return None

def download_transcripts(playlist_url):
    print(f"Fetching playlist metadata...")
    videos = get_playlist_info(playlist_url)
    
    if not videos:
        print("No videos found or invalid URL.")
        return

    print(f"Found {len(videos)} videos in the playlist.")
    
    out_dir = "playlist_output"
    os.makedirs(out_dir, exist_ok=True)
    
    metadata = []
    combined_transcript_path = os.path.join(out_dir, "combined_transcript.txt")
    
    existing_files = set(os.listdir(out_dir))
    
    for idx, video in enumerate(tqdm(videos, desc="Processing videos"), start=1):
        video_id = video.get('id')
        title = video.get('title', f'Video_{video_id}')
        url = video.get('url') or f"https://www.youtube.com/watch?v={video_id}"
        duration = video.get('duration')
        upload_date = video.get('upload_date', 'N/A')
        
        safe_title = sanitize_filename(title)
        filename = f"{idx:02d}_{safe_title}.txt"
        filepath = os.path.join(out_dir, filename)
        
        has_transcript = False
        
        if filename in existing_files:
            has_transcript = True
        else:
            # 1. Attempt using youtube-transcript-api
            formatted_text = None
            try:
                ytt_api = YouTubeTranscriptApi()
                transcript_list = ytt_api.list(video_id)
                try:
                    transcript = transcript_list.find_manually_created_transcript(['en'])
                except:
                    try:
                        transcript = transcript_list.find_generated_transcript(['en'])
                    except:
                        # Fallback to other available languages
                        available_langs = [t.language_code for t in transcript_list]
                        if not available_langs:
                            raise Exception("No transcripts available.")
                        base_transcript = transcript_list.find_transcript(available_langs)
                        try:
                            transcript = base_transcript.translate('en')
                        except:
                            transcript = base_transcript
                            
                transcript_data = transcript.fetch()
                formatted_text = format_transcript_api(transcript_data)
            except Exception as e:
                # 2. API failed, fallback to yt-dlp VTT download
                formatted_text = download_vtt_fallback(url, out_dir, video_id)
                
            if formatted_text:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(formatted_text)
                has_transcript = True
        
        metadata.append({
            'Index': idx,
            'Title': title,
            'URL': url,
            'Duration': duration,
            'Upload Date': upload_date,
            'Transcript Downloaded': has_transcript,
            'Filename': filename if has_transcript else ''
        })

    # Save metadata
    df = pd.DataFrame(metadata)
    csv_path = os.path.join(out_dir, "playlist_metadata.csv")
    df.to_csv(csv_path, index=False)
    
    # Generate combined transcript
    print("Generating combined transcript...")
    with open(combined_transcript_path, 'w', encoding='utf-8') as combined_file:
        for m in metadata:
            if m['Transcript Downloaded']:
                fp = os.path.join(out_dir, m['Filename'])
                if os.path.exists(fp):
                    combined_file.write(f"\n{'='*50}\n")
                    combined_file.write(f"Video: {m['Title']} ({m['URL']})\n")
                    combined_file.write(f"{'='*50}\n\n")
                    with open(fp, 'r', encoding='utf-8') as f:
                        combined_file.write(f.read())
                        combined_file.write("\n")

    # Zip everything
    print("Compressing files...")
    zip_filename = "playlist_transcripts.zip"
    with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(out_dir):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = file
                zipf.write(file_path, arcname)

    print(f"\nDone! All files have been saved and compressed into {zip_filename}.")

if __name__ == '__main__':
    if len(sys.argv) > 1:
        url = sys.argv[1]
    else:
        try:
            url = input("Enter YouTube Playlist URL: ").strip()
        except EOFError:
            url = ""
            
    if not url:
        print("No URL provided. Exiting.")
        sys.exit(1)
        
    download_transcripts(url)
