from flask import Flask, render_template, request, send_file, jsonify
from yt_dlp import YoutubeDL
from flask_cors import CORS
import os
import tempfile
import threading
import time
import re
from concurrent.futures import ThreadPoolExecutor

app = Flask(__name__)
CORS(app)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-key-123')

# Global progress storage
download_progress = {}
executor = ThreadPoolExecutor(max_workers=4)

# Optimized settings
YDL_FAST_OPTS = {
    'quiet': True,
    'no_warnings': True,
    'socket_timeout': 10,
    'retries': 3,
}

def detect_platform(url):
    url_lower = url.lower()
    platforms = {
        'youtube': ['youtube', 'youtu.be'],
        'tiktok': ['tiktok'],
        'instagram': ['instagram'],
        'twitter': ['twitter', 'x.com'],
        'facebook': ['facebook'],
        'bilibili': ['bilibili'],
        'pinterest': ['pinterest'],
        'reddit': ['reddit'],
        'linkedin': ['linkedin'],
        'vimeo': ['vimeo'],
        'dailymotion': ['dailymotion'],
        'twitch': ['twitch']
    }
    
    for platform, patterns in platforms.items():
        if any(pattern in url_lower for pattern in patterns):
            return platform
    return 'unknown'

def get_platform_icon(platform):
    icons = {
        'youtube': 'fab fa-youtube',
        'tiktok': 'fab fa-tiktok',
        'instagram': 'fab fa-instagram',
        'twitter': 'fab fa-twitter',
        'facebook': 'fab fa-facebook',
        'bilibili': 'fas fa-play-circle',
        'pinterest': 'fab fa-pinterest',
        'reddit': 'fab fa-reddit',
        'linkedin': 'fab fa-linkedin',
        'vimeo': 'fab fa-vimeo',
        'dailymotion': 'fas fa-play',
        'twitch': 'fab fa-twitch',
        'unknown': 'fas fa-globe'
    }
    return icons.get(platform, 'fas fa-globe')

def get_video_info(url):
    start_time = time.time()
    ydl_opts = YDL_FAST_OPTS.copy()
    
    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            platform = detect_platform(url)
            processing_time = round((time.time() - start_time) * 1000, 2)
            
            return {
                'title': info.get('title', 'Unknown'),
                'duration': info.get('duration', 0),
                'thumbnail': info.get('thumbnail', ''),
                'uploader': info.get('uploader', 'Unknown'),
                'view_count': info.get('view_count', 0),
                'platform': platform,
                'platform_icon': get_platform_icon(platform),
                'processing_time': processing_time
            }
    except Exception as e:
        return {'error': str(e)}

def download_media(url, format_type, quality='best', download_id=None):
    def progress_hook(d):
        if d['status'] == 'downloading':
            if '_percent_str' in d:
                percent = d['_percent_str'].strip().replace('%', '')
                try:
                    download_progress[download_id]['progress'] = float(percent)
                    download_progress[download_id]['speed'] = d.get('_speed_str', 'N/A')
                    download_progress[download_id]['eta'] = d.get('_eta_str', 'N/A')
                except:
                    pass
        elif d['status'] == 'finished':
            download_progress[download_id]['status'] = 'completed'
            download_progress[download_id]['progress'] = 100
            download_progress[download_id]['filename'] = d['filename']
            
    def run_download():
        try:
            temp_dir = tempfile.mkdtemp()
            download_progress[download_id]['status'] = 'downloading'
            
            ydl_opts = YDL_FAST_OPTS.copy()
            ydl_opts.update({
                'outtmpl': os.path.join(temp_dir, '%(title).100s.%(ext)s'),
                'progress_hooks': [progress_hook],
            })

            if format_type == 'mp3':
                ydl_opts.update({
                    'format': 'bestaudio/best',
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '192',
                    }],
                })
            else:
                ydl_opts['format'] = f'best[height<={quality}]/best' if quality != 'best' else 'best'
            
            with YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
                
        except Exception as e:
            download_progress[download_id]['status'] = 'error'
            download_progress[download_id]['error'] = str(e)

    executor.submit(run_download)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/get_info', methods=['POST'])
def get_info():
    url = request.json.get('url')
    if not url:
        return jsonify({'error': 'No URL provided'})
    info = get_video_info(url)
    return jsonify(info)

@app.route('/download', methods=['POST'])
def download():
    url = request.json.get('url')
    format_type = request.json.get('format', 'mp4')
    quality = request.json.get('quality', 'best')
    
    if not url:
        return jsonify({'error': 'No URL provided'})
    
    download_id = f"{int(time.time())}_{hash(url)}"
    download_progress[download_id] = {
        'status': 'starting',
        'progress': 0,
        'filename': '',
        'error': None,
        'speed': '0 B/s',
        'eta': '--:--',
        'start_time': time.time(),
    }
    
    download_media(url, format_type, quality, download_id)
    return jsonify({'download_id': download_id})

@app.route('/progress/<download_id>')
def get_progress(download_id):
    progress = download_progress.get(download_id, {'status': 'unknown'})
    if progress.get('start_time'):
        progress['elapsed_time'] = round(time.time() - progress['start_time'], 2)
    return jsonify(progress)

@app.route('/download_file/<download_id>')
def download_file(download_id):
    progress = download_progress.get(download_id)
    if not progress or progress['status'] != 'completed':
        return "File not ready", 404
    
    filename = progress['filename']
    if not os.path.exists(filename):
        return "File not found", 404
    
    return send_file(filename, as_attachment=True, download_name=os.path.basename(filename))

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    app.run(host='0.0.0.0', port=port, debug=False)