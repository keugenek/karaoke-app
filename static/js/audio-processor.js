/**
 * Browser-based Audio Processing
 * Uses Web Audio API for microphone capture and pitch detection
 */

class AudioProcessor {
    constructor(socket) {
        this.socket = socket;
        this.audioContext = null;
        this.analyser = null;
        this.microphone = null;
        this.isRunning = false;

        // Audio processing config
        this.fftSize = 2048;
        this.sampleRate = 44100;
        this.minPitch = 80;   // Hz
        this.maxPitch = 1100; // Hz

        // Pitch detection buffers
        this.timeDataBuffer = null;
        this.frequencyBuffer = null;

        // Callbacks
        this.onPitchDetected = null;
        this.onAudioLevel = null;
    }

    async initialize() {
        try {
            // Get microphone access
            const stream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true
                }
            });

            // Create audio context
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)({
                sampleRate: this.sampleRate
            });

            // Create analyser node
            this.analyser = this.audioContext.createAnalyser();
            this.analyser.fftSize = this.fftSize;
            this.analyser.smoothingTimeConstant = 0.8;

            // Connect microphone to analyser
            this.microphone = this.audioContext.createMediaStreamSource(stream);
            this.microphone.connect(this.analyser);

            // Create buffers
            this.timeDataBuffer = new Float32Array(this.analyser.fftSize);
            this.frequencyBuffer = new Uint8Array(this.analyser.frequencyBinCount);

            console.log('Audio processor initialized');
            return true;

        } catch (error) {
            console.error('Failed to initialize audio:', error);
            return false;
        }
    }

    start() {
        if (!this.analyser) {
            console.error('Audio processor not initialized');
            return;
        }

        this.isRunning = true;
        this.processAudio();
    }

    stop() {
        this.isRunning = false;

        if (this.audioContext) {
            this.audioContext.close();
            this.audioContext = null;
        }
    }

    processAudio() {
        if (!this.isRunning) return;

        // Get time domain data for pitch detection
        this.analyser.getFloatTimeDomainData(this.timeDataBuffer);

        // Get frequency data for visualization
        this.analyser.getByteFrequencyData(this.frequencyBuffer);

        // Calculate RMS amplitude
        const amplitude = this.calculateRMS(this.timeDataBuffer);

        // Detect pitch if there's enough signal
        if (amplitude > 0.01) {
            const pitch = this.detectPitch(this.timeDataBuffer);

            if (pitch > this.minPitch && pitch < this.maxPitch) {
                // Send to server
                this.socket.emit('browser_pitch', {
                    pitch: pitch,
                    amplitude: amplitude,
                    timestamp: Date.now()
                });

                // Local callback
                if (this.onPitchDetected) {
                    this.onPitchDetected(pitch, amplitude);
                }
            }
        }

        // Audio level callback
        if (this.onAudioLevel) {
            this.onAudioLevel(amplitude);
        }

        // Continue processing
        requestAnimationFrame(() => this.processAudio());
    }

    calculateRMS(buffer) {
        let sum = 0;
        for (let i = 0; i < buffer.length; i++) {
            sum += buffer[i] * buffer[i];
        }
        return Math.sqrt(sum / buffer.length);
    }

    /**
     * Autocorrelation-based pitch detection
     * More accurate than FFT for voice
     */
    detectPitch(buffer) {
        const SIZE = buffer.length;
        const MAX_SAMPLES = Math.floor(SIZE / 2);

        // Find first zero crossing
        let r1 = 0;
        for (let i = 0; i < MAX_SAMPLES; i++) {
            if (buffer[i] < 0) {
                r1 = i;
                break;
            }
        }

        // Autocorrelation
        let bestOffset = -1;
        let bestCorrelation = 0;
        let foundGoodCorrelation = false;
        const correlations = new Array(MAX_SAMPLES);

        for (let offset = r1; offset < MAX_SAMPLES; offset++) {
            let correlation = 0;
            for (let i = 0; i < MAX_SAMPLES; i++) {
                correlation += Math.abs(buffer[i] - buffer[i + offset]);
            }
            correlation = 1 - (correlation / MAX_SAMPLES);
            correlations[offset] = correlation;

            if (correlation > 0.9 && correlation > bestCorrelation) {
                bestCorrelation = correlation;
                bestOffset = offset;
                foundGoodCorrelation = true;
            } else if (foundGoodCorrelation) {
                // Found peak, refine using parabolic interpolation
                const shift = (correlations[bestOffset + 1] - correlations[bestOffset - 1]) /
                             (2 * (2 * correlations[bestOffset] - correlations[bestOffset - 1] - correlations[bestOffset + 1]));
                return this.sampleRate / (bestOffset + shift);
            }
        }

        if (bestCorrelation > 0.8) {
            return this.sampleRate / bestOffset;
        }

        return -1; // No pitch detected
    }

    /**
     * Get frequency spectrum for visualization
     */
    getFrequencySpectrum() {
        if (!this.analyser) return null;

        const data = new Uint8Array(this.analyser.frequencyBinCount);
        this.analyser.getByteFrequencyData(data);
        return data;
    }

    /**
     * Convert frequency to note name
     */
    static frequencyToNote(freq) {
        if (freq <= 0) return null;

        const noteNames = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
        const midi = 69 + 12 * Math.log2(freq / 440);
        const noteNum = Math.round(midi);
        const noteName = noteNames[noteNum % 12];
        const octave = Math.floor(noteNum / 12) - 1;
        const cents = Math.round((midi - noteNum) * 100);

        return {
            name: `${noteName}${octave}`,
            midi: noteNum,
            cents: cents,
            frequency: freq
        };
    }

    /**
     * Calculate cents difference from target frequency
     */
    static centsDifference(detected, target) {
        if (detected <= 0 || target <= 0) return 0;
        return 1200 * Math.log2(detected / target);
    }
}

// Pitch visualization helper
class PitchVisualizer {
    constructor(canvas) {
        this.canvas = canvas;
        this.ctx = canvas.getContext('2d');
        this.pitchHistory = [];
        this.maxHistoryLength = 100;

        // Color scheme
        this.colors = {
            background: '#16213e',
            grid: 'rgba(255, 255, 255, 0.1)',
            target: '#00ff88',
            onPitch: '#00ff88',
            offPitch: '#ff4444',
            line: '#e94560'
        };
    }

    addPitch(pitch, isOnPitch) {
        this.pitchHistory.push({ pitch, isOnPitch, time: Date.now() });

        if (this.pitchHistory.length > this.maxHistoryLength) {
            this.pitchHistory.shift();
        }
    }

    clear() {
        this.pitchHistory = [];
        this.render();
    }

    render(targetPitch = null) {
        const ctx = this.ctx;
        const width = this.canvas.width;
        const height = this.canvas.height;

        // Clear background
        ctx.fillStyle = this.colors.background;
        ctx.fillRect(0, 0, width, height);

        // Draw grid
        ctx.strokeStyle = this.colors.grid;
        ctx.lineWidth = 1;
        for (let i = 1; i < 5; i++) {
            const y = (height / 5) * i;
            ctx.beginPath();
            ctx.moveTo(0, y);
            ctx.lineTo(width, y);
            ctx.stroke();
        }

        // Draw target pitch line
        if (targetPitch && targetPitch > 0) {
            const targetY = this.pitchToY(targetPitch, height);
            ctx.strokeStyle = this.colors.target;
            ctx.lineWidth = 2;
            ctx.setLineDash([5, 5]);
            ctx.beginPath();
            ctx.moveTo(0, targetY);
            ctx.lineTo(width, targetY);
            ctx.stroke();
            ctx.setLineDash([]);
        }

        // Draw pitch history
        if (this.pitchHistory.length < 2) return;

        // Draw connecting line
        ctx.beginPath();
        ctx.strokeStyle = this.colors.line;
        ctx.lineWidth = 2;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';

        this.pitchHistory.forEach((point, i) => {
            const x = (i / (this.pitchHistory.length - 1)) * width;
            const y = this.pitchToY(point.pitch, height);

            if (i === 0) {
                ctx.moveTo(x, y);
            } else {
                ctx.lineTo(x, y);
            }
        });
        ctx.stroke();

        // Draw points
        this.pitchHistory.forEach((point, i) => {
            const x = (i / (this.pitchHistory.length - 1)) * width;
            const y = this.pitchToY(point.pitch, height);

            ctx.beginPath();
            ctx.fillStyle = point.isOnPitch ? this.colors.onPitch : this.colors.offPitch;
            ctx.arc(x, y, 3, 0, Math.PI * 2);
            ctx.fill();
        });
    }

    pitchToY(pitch, height) {
        const minPitch = 80;
        const maxPitch = 800;
        const logMin = Math.log2(minPitch);
        const logMax = Math.log2(maxPitch);
        const logPitch = Math.log2(Math.max(minPitch, Math.min(maxPitch, pitch)));
        const normalized = (logPitch - logMin) / (logMax - logMin);
        return height - (normalized * height);
    }
}

// Export for use in main app
window.AudioProcessor = AudioProcessor;
window.PitchVisualizer = PitchVisualizer;
