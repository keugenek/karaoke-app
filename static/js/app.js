/**
 * Karaoke App - Frontend JavaScript
 * Handles WebSocket communication, UI updates, and pitch visualization
 */

class KaraokeApp {
    constructor() {
        // Socket.IO connection
        this.socket = io();

        // DOM Elements
        this.elements = {
            status: document.getElementById('status'),
            statusText: document.querySelector('.status-text'),
            startBtn: document.getElementById('start-btn'),
            stopBtn: document.getElementById('stop-btn'),
            songPanel: document.getElementById('song-panel'),
            songInfo: document.getElementById('song-info'),
            listening: document.getElementById('listening'),
            songTitle: document.getElementById('song-title'),
            songArtist: document.getElementById('song-artist'),
            songAlbum: document.getElementById('song-album'),
            albumArt: document.getElementById('album-art'),
            lyricsPrev: document.getElementById('lyrics-prev'),
            lyricsCurrent: document.getElementById('lyrics-current'),
            lyricsNext: document.getElementById('lyrics-next'),
            lyricsUpcoming: document.getElementById('lyrics-upcoming'),
            lyricsProgressBar: document.getElementById('lyrics-progress-bar'),
            pitchCanvas: document.getElementById('pitch-canvas'),
            detectedNote: document.getElementById('detected-note'),
            targetNote: document.getElementById('target-note'),
            pitchFeedback: document.getElementById('pitch-feedback'),
            targetPitch: document.getElementById('target-pitch'),
            currentPitch: document.getElementById('current-pitch'),
            scoreValue: document.getElementById('score-value'),
            scoreProgress: document.getElementById('score-progress'),
            pitchBar: document.getElementById('pitch-bar'),
            timingBar: document.getElementById('timing-bar'),
            pitchAccuracy: document.getElementById('pitch-accuracy'),
            timingAccuracy: document.getElementById('timing-accuracy'),
            streakValue: document.getElementById('streak-value'),
            resultsModal: document.getElementById('results-modal'),
            finalScore: document.getElementById('final-score'),
            resultsStats: document.getElementById('results-stats'),
            resultsGrade: document.getElementById('results-grade'),
            closeResults: document.getElementById('close-results'),
            volumeSlider: document.getElementById('volume-slider'),
            volumeValue: document.getElementById('volume-value')
        };

        // App state
        this.state = {
            isActive: false,
            currentSong: null,
            lyrics: null,
            currentLineIndex: 0,
            score: 0,
            pitchHistory: []
        };

        // Pitch visualization
        this.pitchCtx = this.elements.pitchCanvas.getContext('2d');
        this.pitchData = [];

        // Initialize
        this.setupEventListeners();
        this.setupSocketHandlers();
        this.initPitchCanvas();
    }

    setupEventListeners() {
        // Start/Stop buttons
        this.elements.startBtn.addEventListener('click', () => this.startSession());
        this.elements.stopBtn.addEventListener('click', () => this.stopSession());

        // Close results modal
        this.elements.closeResults.addEventListener('click', () => {
            this.elements.resultsModal.classList.add('hidden');
            this.resetUI();
        });

        // Volume slider
        this.elements.volumeSlider.addEventListener('input', (e) => {
            this.elements.volumeValue.textContent = `${e.target.value}%`;
        });

        // Window resize
        window.addEventListener('resize', () => this.resizePitchCanvas());
    }

    setupSocketHandlers() {
        // Connection events
        this.socket.on('connect', () => {
            console.log('Connected to server');
            this.updateStatus('Ready', 'ready');
        });

        this.socket.on('disconnect', () => {
            console.log('Disconnected from server');
            this.updateStatus('Disconnected', 'error');
        });

        // Session events
        this.socket.on('session_started', (data) => {
            console.log('Session started:', data);
            this.state.isActive = true;
            this.updateStatus('Listening...', 'listening');
            this.showListening();
        });

        this.socket.on('session_ended', (data) => {
            console.log('Session ended:', data);
            this.state.isActive = false;
            this.showResults(data);
        });

        // Song recognition
        this.socket.on('song_recognized', (data) => {
            console.log('Song recognized:', data);
            this.state.currentSong = data.song;
            this.state.lyrics = data.lyrics;
            this.showSongInfo(data.song);
            this.updateStatus('Playing', 'active');
        });

        // Lyrics updates
        this.socket.on('lyrics_update', (data) => {
            this.updateLyrics(data);
        });

        // Pitch updates
        this.socket.on('pitch_update', (data) => {
            this.updatePitch(data);
        });

        // Analysis updates
        this.socket.on('analysis_update', (data) => {
            this.updateAnalysis(data);
        });

        // Score updates
        this.socket.on('score_update', (data) => {
            this.updateScore(data);
        });

        // Status updates
        this.socket.on('status', (data) => {
            this.state = { ...this.state, ...data };
        });
    }

    startSession() {
        this.socket.emit('start_session');
        this.elements.startBtn.classList.add('hidden');
        this.elements.stopBtn.classList.remove('hidden');
        this.resetUI();
    }

    stopSession() {
        this.socket.emit('stop_session');
        this.elements.startBtn.classList.remove('hidden');
        this.elements.stopBtn.classList.add('hidden');
    }

    updateStatus(text, state) {
        this.elements.statusText.textContent = text;
        this.elements.status.className = 'status-indicator ' + state;
    }

    showListening() {
        this.elements.songInfo.classList.add('hidden');
        this.elements.listening.classList.remove('hidden');
    }

    showSongInfo(song) {
        this.elements.listening.classList.add('hidden');
        this.elements.songInfo.classList.remove('hidden');

        this.elements.songTitle.textContent = song.title || 'Unknown Song';
        this.elements.songArtist.textContent = song.artist || 'Unknown Artist';
        this.elements.songAlbum.textContent = song.album || '';
        this.elements.albumArt.textContent = '🎵';
    }

    updateLyrics(data) {
        const { current_line, line, total_lines } = data;
        const lyrics = this.state.lyrics;

        if (!lyrics || !lyrics.lines) return;

        const lines = lyrics.lines;

        // Update previous line
        if (current_line > 0) {
            this.elements.lyricsPrev.textContent = lines[current_line - 1].text;
        } else {
            this.elements.lyricsPrev.textContent = '';
        }

        // Update current line
        this.elements.lyricsCurrent.innerHTML = `<span class="lyrics-text">${line.text}</span>`;

        // Update next line
        if (current_line < lines.length - 1) {
            this.elements.lyricsNext.textContent = lines[current_line + 1].text;
        } else {
            this.elements.lyricsNext.textContent = '';
        }

        // Update upcoming lines
        let upcoming = '';
        for (let i = current_line + 2; i < Math.min(current_line + 4, lines.length); i++) {
            upcoming += `<div>${lines[i].text}</div>`;
        }
        this.elements.lyricsUpcoming.innerHTML = upcoming;

        // Update progress bar
        const progress = ((current_line + 1) / total_lines) * 100;
        this.elements.lyricsProgressBar.style.width = `${progress}%`;

        // Update target note
        if (line.pitch) {
            this.elements.targetNote.textContent = line.pitch;
        }
    }

    updatePitch(data) {
        const { pitch, amplitude, is_on_pitch } = data;

        // Add to pitch history for visualization
        this.pitchData.push({
            pitch,
            amplitude,
            isOnPitch: is_on_pitch,
            timestamp: Date.now()
        });

        // Keep only last 100 points
        if (this.pitchData.length > 100) {
            this.pitchData.shift();
        }

        // Update pitch indicator
        this.updatePitchIndicator(pitch);

        // Render pitch visualization
        this.renderPitchGraph();
    }

    updatePitchIndicator(pitch) {
        // Map pitch to vertical position (80-800 Hz range)
        const minFreq = 80;
        const maxFreq = 800;
        const logMin = Math.log2(minFreq);
        const logMax = Math.log2(maxFreq);
        const logPitch = Math.log2(Math.max(minFreq, Math.min(maxFreq, pitch)));

        const position = ((logPitch - logMin) / (logMax - logMin)) * 100;
        const invertedPosition = 100 - position; // Invert so high pitch is at top

        this.elements.currentPitch.style.top = `${invertedPosition}%`;
    }

    updateAnalysis(data) {
        // Update detected note
        this.elements.detectedNote.textContent = data.detected_note || '--';

        // Update target note
        if (data.expected_note) {
            this.elements.targetNote.textContent = data.expected_note;
        }

        // Update feedback
        this.elements.pitchFeedback.textContent = data.feedback || 'Keep singing!';
        this.elements.pitchFeedback.className = 'feedback ' + this.getFeedbackClass(data.pitch_accuracy);

        // Update streak
        this.elements.streakValue.textContent = data.current_streak || 0;
    }

    getFeedbackClass(accuracy) {
        if (accuracy >= 90) return 'perfect';
        if (accuracy >= 75) return 'good';
        if (accuracy >= 60) return 'okay';
        return 'poor';
    }

    updateScore(data) {
        const { current_score, pitch_accuracy, timing_accuracy } = data;

        // Update main score
        this.state.score = current_score;
        this.elements.scoreValue.textContent = Math.round(current_score);

        // Update score circle
        const circumference = 283; // 2 * PI * 45
        const offset = circumference - (current_score / 100) * circumference;
        this.elements.scoreProgress.style.strokeDashoffset = offset;

        // Update stat bars
        this.elements.pitchBar.style.width = `${pitch_accuracy}%`;
        this.elements.timingBar.style.width = `${timing_accuracy}%`;
        this.elements.pitchAccuracy.textContent = `${Math.round(pitch_accuracy)}%`;
        this.elements.timingAccuracy.textContent = `${Math.round(timing_accuracy)}%`;
    }

    showResults(data) {
        const { final_score, stats } = data;

        // Show modal
        this.elements.resultsModal.classList.remove('hidden');

        // Update final score
        this.elements.finalScore.textContent = final_score;

        // Update stats
        if (stats) {
            this.elements.resultsStats.innerHTML = `
                <div class="stat">
                    <div class="stat-name">Total Notes</div>
                    <div class="stat-val">${stats.total_notes || 0}</div>
                </div>
                <div class="stat">
                    <div class="stat-name">Pitch Accuracy</div>
                    <div class="stat-val">${stats.avg_pitch_accuracy || 0}%</div>
                </div>
                <div class="stat">
                    <div class="stat-name">Timing Accuracy</div>
                    <div class="stat-val">${stats.avg_timing_accuracy || 0}%</div>
                </div>
                <div class="stat">
                    <div class="stat-name">Best Streak</div>
                    <div class="stat-val">${stats.best_streak || 0}</div>
                </div>
            `;
        }

        // Show grade
        const grade = this.calculateGrade(final_score);
        this.elements.resultsGrade.innerHTML = `<div class="grade-badge">${grade}</div>`;
    }

    calculateGrade(score) {
        if (score >= 95) return 'S+';
        if (score >= 90) return 'S';
        if (score >= 85) return 'A+';
        if (score >= 80) return 'A';
        if (score >= 75) return 'B+';
        if (score >= 70) return 'B';
        if (score >= 65) return 'C+';
        if (score >= 60) return 'C';
        if (score >= 50) return 'D';
        return 'F';
    }

    resetUI() {
        this.state = {
            isActive: false,
            currentSong: null,
            lyrics: null,
            currentLineIndex: 0,
            score: 0,
            pitchHistory: []
        };

        this.pitchData = [];

        this.elements.songInfo.classList.add('hidden');
        this.elements.listening.classList.add('hidden');
        this.elements.lyricsCurrent.innerHTML = '<span class="lyrics-text">Press Start to begin your karaoke session</span>';
        this.elements.lyricsPrev.textContent = '';
        this.elements.lyricsNext.textContent = '';
        this.elements.lyricsUpcoming.innerHTML = '';
        this.elements.lyricsProgressBar.style.width = '0%';
        this.elements.scoreValue.textContent = '0';
        this.elements.scoreProgress.style.strokeDashoffset = 283;
        this.elements.pitchBar.style.width = '0%';
        this.elements.timingBar.style.width = '0%';
        this.elements.pitchAccuracy.textContent = '0%';
        this.elements.timingAccuracy.textContent = '0%';
        this.elements.streakValue.textContent = '0';
        this.elements.detectedNote.textContent = '--';
        this.elements.targetNote.textContent = '--';
        this.elements.pitchFeedback.textContent = 'Start singing!';
        this.elements.pitchFeedback.className = 'feedback';

        this.clearPitchCanvas();
        this.updateStatus('Ready', 'ready');
    }

    // Pitch Canvas Methods
    initPitchCanvas() {
        this.resizePitchCanvas();

        // Add SVG gradient for score circle
        const svg = document.querySelector('.score-circle svg');
        const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
        defs.innerHTML = `
            <linearGradient id="scoreGradient" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" style="stop-color:#e94560"/>
                <stop offset="100%" style="stop-color:#0f3460"/>
            </linearGradient>
        `;
        svg.insertBefore(defs, svg.firstChild);
    }

    resizePitchCanvas() {
        const canvas = this.elements.pitchCanvas;
        const rect = canvas.parentElement.getBoundingClientRect();
        canvas.width = rect.width;
        canvas.height = 150;
    }

    clearPitchCanvas() {
        const ctx = this.pitchCtx;
        const canvas = this.elements.pitchCanvas;
        ctx.fillStyle = '#16213e';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
    }

    renderPitchGraph() {
        const ctx = this.pitchCtx;
        const canvas = this.elements.pitchCanvas;
        const width = canvas.width;
        const height = canvas.height;

        // Clear canvas
        ctx.fillStyle = '#16213e';
        ctx.fillRect(0, 0, width, height);

        if (this.pitchData.length < 2) return;

        // Draw grid lines
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.1)';
        ctx.lineWidth = 1;
        for (let i = 0; i < 5; i++) {
            const y = (height / 5) * i;
            ctx.beginPath();
            ctx.moveTo(0, y);
            ctx.lineTo(width, y);
            ctx.stroke();
        }

        // Draw target pitch line if available
        // (Would need to track expected pitch from lyrics)

        // Draw pitch curve
        const minFreq = 80;
        const maxFreq = 800;
        const logMin = Math.log2(minFreq);
        const logMax = Math.log2(maxFreq);

        ctx.beginPath();
        ctx.strokeStyle = '#e94560';
        ctx.lineWidth = 3;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';

        this.pitchData.forEach((point, i) => {
            const x = (i / (this.pitchData.length - 1)) * width;
            const logPitch = Math.log2(Math.max(minFreq, Math.min(maxFreq, point.pitch)));
            const normalizedPitch = (logPitch - logMin) / (logMax - logMin);
            const y = height - (normalizedPitch * height);

            if (i === 0) {
                ctx.moveTo(x, y);
            } else {
                ctx.lineTo(x, y);
            }
        });

        ctx.stroke();

        // Draw points with color based on accuracy
        this.pitchData.forEach((point, i) => {
            const x = (i / (this.pitchData.length - 1)) * width;
            const logPitch = Math.log2(Math.max(minFreq, Math.min(maxFreq, point.pitch)));
            const normalizedPitch = (logPitch - logMin) / (logMax - logMin);
            const y = height - (normalizedPitch * height);

            ctx.beginPath();
            ctx.fillStyle = point.isOnPitch ? '#00ff88' : '#ff4444';
            ctx.arc(x, y, 3, 0, Math.PI * 2);
            ctx.fill();
        });
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.karaokeApp = new KaraokeApp();
});
