# YouTube Transcript Downloader

Automated tool to download video transcripts and metadata for an entire YouTube playlist.

## Features
- Downloads transcripts (manual and auto-generated) for a playlist
- Captures timestamps for each transcript line
- Saves metadata (title, URL, duration, upload date) to CSV
- Compresses everything into a single ZIP file
- Skips videos without transcripts instead of stopping
- Shows a progress bar
- Continues after network failures
- Resumes partially completed downloads

## Setup
1. Create a virtual environment: `python3 -m venv venv`
2. Activate it: `source venv/bin/activate`
3. Install dependencies: `pip install -r requirements.txt`

## Usage
Run the script and provide the playlist URL when prompted:
```bash
python download_playlist.py
```
You can also pass the URL directly as an argument:
```bash
python download_playlist.py "https://youtube.com/playlist?list=..."
```
