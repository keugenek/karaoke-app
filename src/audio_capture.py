"""
Audio Capture Module
Handles real-time audio input from microphone and system audio.
"""

import numpy as np
import threading
import time
from collections import deque

try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except ImportError:
    SOUNDDEVICE_AVAILABLE = False
    print("Warning: sounddevice not available, using mock audio")

try:
    import aubio
    AUBIO_AVAILABLE = True
except ImportError:
    AUBIO_AVAILABLE = False
    print("Warning: aubio not available, pitch detection limited")


class AudioCapture:
    """
    Real-time audio capture and processing.
    Captures both music (for recognition) and voice (for analysis).
    """

    def __init__(self, on_audio_chunk=None, on_voice_detected=None,
                 sample_rate=44100, chunk_size=4096, buffer_seconds=5):
        """
        Initialize audio capture.

        Args:
            on_audio_chunk: Callback for audio chunks (for song recognition)
            on_voice_detected: Callback when voice is detected (pitch, amplitude, timestamp)
            sample_rate: Audio sample rate
            chunk_size: Size of audio chunks to process
            buffer_seconds: Seconds of audio to buffer for recognition
        """
        self.sample_rate = sample_rate
        self.chunk_size = chunk_size
        self.buffer_seconds = buffer_seconds

        self.on_audio_chunk = on_audio_chunk
        self.on_voice_detected = on_voice_detected

        self.is_running = False
        self.stream = None
        self.capture_thread = None

        # Audio buffer for song recognition
        buffer_size = int(sample_rate * buffer_seconds)
        self.audio_buffer = deque(maxlen=buffer_size)

        # Pitch detection setup
        if AUBIO_AVAILABLE:
            self.pitch_detector = aubio.pitch("yin", chunk_size, chunk_size, sample_rate)
            self.pitch_detector.set_unit("Hz")
            self.pitch_detector.set_tolerance(0.8)
        else:
            self.pitch_detector = None

        # Voice detection parameters
        self.voice_threshold = 0.02  # Minimum amplitude for voice detection
        self.min_voice_freq = 80     # Hz - minimum voice frequency
        self.max_voice_freq = 1100   # Hz - maximum voice frequency

        # Recognition timing
        self.last_recognition_time = 0
        self.recognition_interval = 3.0  # Seconds between recognition attempts
        self.start_time = None

    def start(self):
        """Start audio capture."""
        if self.is_running:
            return

        self.is_running = True
        self.start_time = time.time()

        if SOUNDDEVICE_AVAILABLE:
            self._start_real_capture()
        else:
            self._start_mock_capture()

    def _start_real_capture(self):
        """Start real audio capture using sounddevice."""
        def audio_callback(indata, frames, time_info, status):
            if status:
                print(f"Audio status: {status}")

            # Get mono audio
            audio = indata[:, 0] if len(indata.shape) > 1 else indata
            audio = audio.astype(np.float32)

            # Add to buffer
            self.audio_buffer.extend(audio)

            # Process for voice/pitch
            self._process_audio_chunk(audio)

        try:
            self.stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype=np.float32,
                blocksize=self.chunk_size,
                callback=audio_callback
            )
            self.stream.start()
            print("Audio capture started")
        except Exception as e:
            print(f"Error starting audio capture: {e}")
            self._start_mock_capture()

    def _start_mock_capture(self):
        """Start mock audio capture for testing."""
        def mock_capture():
            while self.is_running:
                # Generate mock audio data
                t = np.linspace(0, self.chunk_size / self.sample_rate,
                               self.chunk_size, dtype=np.float32)
                # Simulate some noise with occasional tone
                audio = np.random.randn(self.chunk_size).astype(np.float32) * 0.01

                if np.random.random() > 0.7:
                    # Add a tone to simulate voice
                    freq = np.random.uniform(200, 500)
                    audio += 0.1 * np.sin(2 * np.pi * freq * t)

                self.audio_buffer.extend(audio)
                self._process_audio_chunk(audio)
                time.sleep(self.chunk_size / self.sample_rate)

        self.capture_thread = threading.Thread(target=mock_capture, daemon=True)
        self.capture_thread.start()
        print("Mock audio capture started")

    def _process_audio_chunk(self, audio):
        """Process an audio chunk for voice detection and pitch analysis."""
        amplitude = np.sqrt(np.mean(audio ** 2))

        # Check if there's enough signal
        if amplitude < self.voice_threshold:
            return

        # Pitch detection
        pitch = 0
        if self.pitch_detector is not None:
            pitch = float(self.pitch_detector(audio)[0])
        else:
            # Simple FFT-based pitch detection fallback
            pitch = self._fft_pitch_detect(audio)

        # Check if pitch is in voice range
        if self.min_voice_freq <= pitch <= self.max_voice_freq:
            timestamp = time.time() - self.start_time if self.start_time else 0
            if self.on_voice_detected:
                self.on_voice_detected(pitch, amplitude, timestamp)

        # Periodic song recognition callback
        current_time = time.time()
        if current_time - self.last_recognition_time >= self.recognition_interval:
            self.last_recognition_time = current_time
            if self.on_audio_chunk and len(self.audio_buffer) > self.sample_rate:
                buffer_array = np.array(list(self.audio_buffer))
                self.on_audio_chunk(buffer_array, self.sample_rate)

    def _fft_pitch_detect(self, audio):
        """Simple FFT-based pitch detection fallback."""
        if len(audio) < 256:
            return 0

        # Apply window
        windowed = audio * np.hanning(len(audio))

        # FFT
        fft = np.fft.rfft(windowed)
        magnitude = np.abs(fft)

        # Find peak
        peak_idx = np.argmax(magnitude[1:]) + 1  # Skip DC
        freq = peak_idx * self.sample_rate / len(audio)

        return freq if freq > self.min_voice_freq else 0

    def get_buffer(self):
        """Get current audio buffer as numpy array."""
        return np.array(list(self.audio_buffer))

    def stop(self):
        """Stop audio capture."""
        self.is_running = False

        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None

        if self.capture_thread:
            self.capture_thread.join(timeout=1.0)
            self.capture_thread = None

        self.audio_buffer.clear()
        print("Audio capture stopped")


class AudioAnalyzer:
    """
    Utility class for audio analysis functions.
    """

    @staticmethod
    def calculate_rms(audio):
        """Calculate root mean square amplitude."""
        return np.sqrt(np.mean(audio ** 2))

    @staticmethod
    def calculate_zcr(audio):
        """Calculate zero crossing rate."""
        signs = np.sign(audio)
        signs[signs == 0] = 1
        return np.sum(np.abs(np.diff(signs))) / (2 * len(audio))

    @staticmethod
    def calculate_spectral_centroid(audio, sample_rate):
        """Calculate spectral centroid (brightness)."""
        fft = np.fft.rfft(audio)
        magnitude = np.abs(fft)
        freqs = np.fft.rfftfreq(len(audio), 1/sample_rate)

        if np.sum(magnitude) == 0:
            return 0

        centroid = np.sum(freqs * magnitude) / np.sum(magnitude)
        return centroid

    @staticmethod
    def detect_onset(audio, threshold=0.1):
        """Detect if there's a note onset in the audio."""
        energy = np.sum(audio ** 2)
        return energy > threshold

    @staticmethod
    def hz_to_midi(freq):
        """Convert frequency in Hz to MIDI note number."""
        if freq <= 0:
            return 0
        return 69 + 12 * np.log2(freq / 440.0)

    @staticmethod
    def midi_to_hz(midi):
        """Convert MIDI note number to frequency in Hz."""
        return 440.0 * (2 ** ((midi - 69) / 12.0))

    @staticmethod
    def hz_to_note_name(freq):
        """Convert frequency to note name (e.g., 'A4', 'C#5')."""
        if freq <= 0:
            return "N/A"

        note_names = ['C', 'C#', 'D', 'D#', 'E', 'F',
                     'F#', 'G', 'G#', 'A', 'A#', 'B']

        midi = AudioAnalyzer.hz_to_midi(freq)
        note_idx = int(round(midi)) % 12
        octave = int(round(midi)) // 12 - 1

        return f"{note_names[note_idx]}{octave}"

    @staticmethod
    def cents_difference(freq1, freq2):
        """Calculate the difference in cents between two frequencies."""
        if freq1 <= 0 or freq2 <= 0:
            return 0
        return 1200 * np.log2(freq2 / freq1)
