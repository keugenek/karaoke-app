"""
Karaoke App - Main Flask Application
Features:
- Song recognition via audio fingerprinting
- Real-time lyrics synchronization
- Singing analysis and scoring
"""

import os
import json
import threading
from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO, emit
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'karaoke-secret-key')
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

# Import our modules
from src.audio_capture import AudioCapture
from src.song_recognition import SongRecognizer
from src.lyrics_sync import LyricsEngine
from src.singing_analyzer import SingingAnalyzer

# Global instances
audio_capture = None
song_recognizer = SongRecognizer()
lyrics_engine = LyricsEngine()
singing_analyzer = SingingAnalyzer()

# Session state
session_state = {
    'is_active': False,
    'current_song': None,
    'lyrics': None,
    'current_line_index': 0,
    'score': 0,
    'pitch_history': [],
    'timing_history': []
}


@app.route('/')
def index():
    """Render the main karaoke interface."""
    return render_template('index.html')


@app.route('/api/status')
def get_status():
    """Get current session status."""
    return jsonify(session_state)


@socketio.on('connect')
def handle_connect():
    """Handle client connection."""
    print('Client connected')
    emit('status', session_state)


@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection."""
    print('Client disconnected')


@socketio.on('start_session')
def handle_start_session():
    """Start a new karaoke session."""
    global audio_capture

    session_state['is_active'] = True
    session_state['score'] = 0
    session_state['pitch_history'] = []
    session_state['timing_history'] = []

    # Initialize audio capture with callbacks
    audio_capture = AudioCapture(
        on_audio_chunk=process_audio_chunk,
        on_voice_detected=process_voice
    )

    # Start listening
    audio_capture.start()

    emit('session_started', {'message': 'Listening for music...'})
    print('Karaoke session started')


@socketio.on('stop_session')
def handle_stop_session():
    """Stop the current karaoke session."""
    global audio_capture

    if audio_capture:
        audio_capture.stop()
        audio_capture = None

    final_score = calculate_final_score()

    session_state['is_active'] = False
    session_state['current_song'] = None
    session_state['lyrics'] = None

    emit('session_ended', {
        'final_score': final_score,
        'stats': get_session_stats()
    })
    print('Karaoke session ended')


def process_audio_chunk(audio_data, sample_rate):
    """Process incoming audio chunk for song recognition and analysis."""
    if not session_state['is_active']:
        return

    # If no song recognized yet, try to identify
    if session_state['current_song'] is None:
        song_info = song_recognizer.recognize(audio_data, sample_rate)
        if song_info:
            handle_song_recognized(song_info)
    else:
        # Analyze singing
        analysis = singing_analyzer.analyze_chunk(
            audio_data,
            sample_rate,
            session_state['lyrics'],
            session_state['current_line_index']
        )

        if analysis:
            update_score(analysis)
            socketio.emit('analysis_update', analysis)


def process_voice(pitch, amplitude, timestamp):
    """Process detected voice for pitch analysis."""
    if not session_state['is_active'] or session_state['lyrics'] is None:
        return

    session_state['pitch_history'].append({
        'pitch': pitch,
        'amplitude': amplitude,
        'timestamp': timestamp
    })

    # Emit real-time pitch feedback
    socketio.emit('pitch_update', {
        'pitch': pitch,
        'amplitude': amplitude,
        'is_on_pitch': singing_analyzer.is_on_pitch(pitch)
    })


def handle_song_recognized(song_info):
    """Handle when a song is recognized."""
    session_state['current_song'] = song_info

    # Fetch synchronized lyrics
    lyrics = lyrics_engine.get_lyrics(
        song_info['title'],
        song_info['artist']
    )

    if lyrics:
        session_state['lyrics'] = lyrics
        session_state['current_line_index'] = 0

        # Set expected pitch for the first line
        if lyrics['lines']:
            singing_analyzer.set_expected_pitch(lyrics['lines'][0].get('pitch'))

    socketio.emit('song_recognized', {
        'song': song_info,
        'lyrics': lyrics
    })

    # Start lyrics sync timer
    if lyrics:
        start_lyrics_sync(lyrics)


def start_lyrics_sync(lyrics):
    """Start the lyrics synchronization timer."""
    def sync_lyrics():
        if not session_state['is_active'] or session_state['lyrics'] is None:
            return

        lines = lyrics.get('lines', [])
        for i, line in enumerate(lines):
            if not session_state['is_active']:
                break

            session_state['current_line_index'] = i

            # Update expected pitch for this line
            singing_analyzer.set_expected_pitch(line.get('pitch'))

            socketio.emit('lyrics_update', {
                'current_line': i,
                'line': line,
                'total_lines': len(lines)
            })

            # Wait for line duration
            duration = line.get('duration', 3.0)
            socketio.sleep(duration)

    socketio.start_background_task(sync_lyrics)


def update_score(analysis):
    """Update the session score based on analysis."""
    pitch_score = analysis.get('pitch_accuracy', 0)
    timing_score = analysis.get('timing_accuracy', 0)

    # Weighted scoring
    chunk_score = (pitch_score * 0.6) + (timing_score * 0.4)

    session_state['score'] = (session_state['score'] + chunk_score) / 2
    session_state['timing_history'].append(timing_score)

    socketio.emit('score_update', {
        'current_score': round(session_state['score']),
        'pitch_accuracy': pitch_score,
        'timing_accuracy': timing_score
    })


def calculate_final_score():
    """Calculate the final session score."""
    if not session_state['pitch_history']:
        return 0

    pitch_scores = [p.get('pitch', 0) for p in session_state['pitch_history']]
    avg_pitch_accuracy = sum(pitch_scores) / len(pitch_scores) if pitch_scores else 0

    timing_accuracy = sum(session_state['timing_history']) / len(session_state['timing_history']) if session_state['timing_history'] else 0

    final = (avg_pitch_accuracy * 0.6 + timing_accuracy * 0.4) * 100
    return round(final)


def get_session_stats():
    """Get detailed session statistics."""
    return {
        'total_notes': len(session_state['pitch_history']),
        'avg_pitch_accuracy': calculate_avg_pitch_accuracy(),
        'avg_timing_accuracy': calculate_avg_timing_accuracy(),
        'best_streak': calculate_best_streak(),
        'song': session_state['current_song']
    }


def calculate_avg_pitch_accuracy():
    """Calculate average pitch accuracy."""
    if not session_state['pitch_history']:
        return 0
    pitches = [p.get('pitch', 0) for p in session_state['pitch_history']]
    return round(sum(pitches) / len(pitches), 1)


def calculate_avg_timing_accuracy():
    """Calculate average timing accuracy."""
    if not session_state['timing_history']:
        return 0
    return round(sum(session_state['timing_history']) / len(session_state['timing_history']), 1)


def calculate_best_streak():
    """Calculate best consecutive on-pitch notes."""
    if not session_state['pitch_history']:
        return 0

    best = 0
    current = 0
    for p in session_state['pitch_history']:
        if p.get('pitch', 0) > 70:  # 70% accuracy threshold
            current += 1
            best = max(best, current)
        else:
            current = 0
    return best


if __name__ == '__main__':
    print("Starting Karaoke App...")
    print("Open http://localhost:5000 in your browser")
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
