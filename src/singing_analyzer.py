"""
Singing Analysis Module
Analyzes singing quality including pitch accuracy, timing, and vibrato.
"""

import numpy as np
from typing import Optional, Dict, List, Tuple
from collections import deque

try:
    from scipy import signal
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False


class SingingAnalyzer:
    """
    Real-time singing analysis for karaoke scoring.
    Analyzes pitch accuracy, timing, volume dynamics, and vibrato.
    """

    # Note frequency reference (A4 = 440 Hz)
    NOTE_FREQUENCIES = {
        'C': [16.35, 32.70, 65.41, 130.81, 261.63, 523.25, 1046.50],
        'C#': [17.32, 34.65, 69.30, 138.59, 277.18, 554.37, 1108.73],
        'D': [18.35, 36.71, 73.42, 146.83, 293.66, 587.33, 1174.66],
        'D#': [19.45, 38.89, 77.78, 155.56, 311.13, 622.25, 1244.51],
        'E': [20.60, 41.20, 82.41, 164.81, 329.63, 659.25, 1318.51],
        'F': [21.83, 43.65, 87.31, 174.61, 349.23, 698.46, 1396.91],
        'F#': [23.12, 46.25, 92.50, 185.00, 369.99, 739.99, 1479.98],
        'G': [24.50, 49.00, 98.00, 196.00, 392.00, 783.99, 1567.98],
        'G#': [25.96, 51.91, 103.83, 207.65, 415.30, 830.61, 1661.22],
        'A': [27.50, 55.00, 110.00, 220.00, 440.00, 880.00, 1760.00],
        'A#': [29.14, 58.27, 116.54, 233.08, 466.16, 932.33, 1864.66],
        'B': [30.87, 61.74, 123.47, 246.94, 493.88, 987.77, 1975.53],
        'Bb': [29.14, 58.27, 116.54, 233.08, 466.16, 932.33, 1864.66],
        'Db': [17.32, 34.65, 69.30, 138.59, 277.18, 554.37, 1108.73],
        'Eb': [19.45, 38.89, 77.78, 155.56, 311.13, 622.25, 1244.51],
        'Gb': [23.12, 46.25, 92.50, 185.00, 369.99, 739.99, 1479.98],
        'Ab': [25.96, 51.91, 103.83, 207.65, 415.30, 830.61, 1661.22],
    }

    def __init__(self, tolerance_cents: float = 50.0):
        """
        Initialize the singing analyzer.

        Args:
            tolerance_cents: Pitch tolerance in cents (100 cents = 1 semitone)
        """
        self.tolerance_cents = tolerance_cents

        # Current expected pitch (from lyrics)
        self.expected_pitch_hz = None
        self.expected_note_name = None

        # Analysis history
        self.pitch_history = deque(maxlen=100)
        self.timing_history = deque(maxlen=100)
        self.amplitude_history = deque(maxlen=100)

        # Vibrato detection
        self.vibrato_buffer = deque(maxlen=50)

        # Scoring weights
        self.weights = {
            'pitch': 0.5,
            'timing': 0.25,
            'dynamics': 0.15,
            'vibrato': 0.10
        }

        # Running statistics
        self.total_samples = 0
        self.on_pitch_samples = 0
        self.current_streak = 0
        self.best_streak = 0

    def set_expected_pitch(self, note_name: Optional[str]):
        """
        Set the expected pitch for the current lyric line.

        Args:
            note_name: Note name like 'C4', 'A#5', etc.
        """
        if not note_name:
            self.expected_pitch_hz = None
            self.expected_note_name = None
            return

        self.expected_note_name = note_name

        # Parse note name and octave
        if len(note_name) >= 2:
            if note_name[1] in '#b':
                note = note_name[:2]
                octave = int(note_name[2:]) if len(note_name) > 2 else 4
            else:
                note = note_name[0]
                octave = int(note_name[1:]) if len(note_name) > 1 else 4

            # Get frequency
            if note.upper() in self.NOTE_FREQUENCIES:
                freqs = self.NOTE_FREQUENCIES[note.upper()]
                if 0 <= octave < len(freqs):
                    self.expected_pitch_hz = freqs[octave]

    def analyze_chunk(self, audio_data: np.ndarray, sample_rate: int,
                     lyrics: Optional[Dict] = None,
                     current_line_idx: int = 0) -> Optional[Dict]:
        """
        Analyze an audio chunk and return scoring data.

        Args:
            audio_data: Audio samples as numpy array
            sample_rate: Sample rate of audio
            lyrics: Lyrics dict (optional)
            current_line_idx: Current line index in lyrics

        Returns:
            Analysis dict with scores and feedback
        """
        if len(audio_data) < 256:
            return None

        # Calculate basic metrics
        amplitude = np.sqrt(np.mean(audio_data ** 2))

        # Skip if too quiet
        if amplitude < 0.01:
            return None

        # Detect pitch
        pitch_hz = self._detect_pitch(audio_data, sample_rate)

        if pitch_hz <= 0:
            return None

        # Store in history
        self.pitch_history.append(pitch_hz)
        self.amplitude_history.append(amplitude)

        # Calculate pitch accuracy
        pitch_accuracy = self._calculate_pitch_accuracy(pitch_hz)

        # Update streak
        self.total_samples += 1
        if pitch_accuracy > 70:
            self.on_pitch_samples += 1
            self.current_streak += 1
            self.best_streak = max(self.best_streak, self.current_streak)
        else:
            self.current_streak = 0

        # Detect vibrato
        self.vibrato_buffer.append(pitch_hz)
        vibrato_quality = self._analyze_vibrato()

        # Calculate timing accuracy (based on amplitude/onset)
        timing_accuracy = self._calculate_timing_accuracy(amplitude, lyrics, current_line_idx)

        # Calculate dynamics score
        dynamics_score = self._calculate_dynamics_score(amplitude)

        # Calculate overall score
        overall_score = (
            pitch_accuracy * self.weights['pitch'] +
            timing_accuracy * self.weights['timing'] +
            dynamics_score * self.weights['dynamics'] +
            vibrato_quality * self.weights['vibrato']
        )

        # Get feedback text
        feedback = self._generate_feedback(pitch_accuracy, timing_accuracy,
                                          pitch_hz, vibrato_quality)

        return {
            'pitch_hz': pitch_hz,
            'pitch_accuracy': round(pitch_accuracy, 1),
            'timing_accuracy': round(timing_accuracy, 1),
            'dynamics_score': round(dynamics_score, 1),
            'vibrato_quality': round(vibrato_quality, 1),
            'overall_score': round(overall_score, 1),
            'expected_note': self.expected_note_name,
            'detected_note': self._hz_to_note_name(pitch_hz),
            'cents_off': self._calculate_cents_off(pitch_hz),
            'current_streak': self.current_streak,
            'best_streak': self.best_streak,
            'feedback': feedback,
            'amplitude': amplitude
        }

    def _detect_pitch(self, audio: np.ndarray, sample_rate: int) -> float:
        """Detect fundamental pitch using autocorrelation."""
        # Apply window
        windowed = audio * np.hanning(len(audio))

        # Autocorrelation
        corr = np.correlate(windowed, windowed, mode='full')
        corr = corr[len(corr) // 2:]

        # Find peaks
        min_period = int(sample_rate / 1000)  # 1000 Hz max
        max_period = int(sample_rate / 60)    # 60 Hz min

        if max_period > len(corr):
            max_period = len(corr) - 1

        # Find first significant peak after min_period
        threshold = corr[0] * 0.5

        for i in range(min_period, max_period):
            if corr[i] > threshold:
                # Check if it's a local maximum
                if corr[i] > corr[i-1] and corr[i] > corr[i+1]:
                    # Parabolic interpolation for better precision
                    if i > 0 and i < len(corr) - 1:
                        delta = (corr[i-1] - corr[i+1]) / (2 * (corr[i-1] - 2*corr[i] + corr[i+1]) + 1e-10)
                        period = i + delta
                    else:
                        period = i

                    return sample_rate / period

        return 0

    def _calculate_pitch_accuracy(self, detected_hz: float) -> float:
        """Calculate pitch accuracy as percentage."""
        if self.expected_pitch_hz is None or detected_hz <= 0:
            # No expected pitch - return moderate score for participation
            return 60.0

        # Calculate cents difference
        cents_off = abs(self._calculate_cents_off(detected_hz))

        # Convert to accuracy percentage
        # 0 cents off = 100%, tolerance_cents off = 70%, 2*tolerance = 40%
        if cents_off <= self.tolerance_cents:
            accuracy = 100 - (cents_off / self.tolerance_cents) * 30
        elif cents_off <= self.tolerance_cents * 2:
            excess = cents_off - self.tolerance_cents
            accuracy = 70 - (excess / self.tolerance_cents) * 30
        else:
            # Very off pitch
            accuracy = max(0, 40 - (cents_off - self.tolerance_cents * 2) / 10)

        return max(0, min(100, accuracy))

    def _calculate_cents_off(self, detected_hz: float) -> float:
        """Calculate how many cents off the detected pitch is."""
        if self.expected_pitch_hz is None or detected_hz <= 0:
            return 0

        return 1200 * np.log2(detected_hz / self.expected_pitch_hz)

    def _calculate_timing_accuracy(self, amplitude: float,
                                   lyrics: Optional[Dict],
                                   line_idx: int) -> float:
        """Calculate timing accuracy based on when notes are sung."""
        # Base timing score on amplitude consistency
        if len(self.amplitude_history) < 5:
            return 70.0

        recent_amps = list(self.amplitude_history)[-10:]
        amp_variance = np.var(recent_amps)

        # Lower variance = better timing consistency
        timing_score = max(0, 100 - amp_variance * 1000)

        return min(100, timing_score)

    def _calculate_dynamics_score(self, amplitude: float) -> float:
        """Score based on appropriate vocal dynamics."""
        # Ideal amplitude range
        ideal_min = 0.05
        ideal_max = 0.5

        if ideal_min <= amplitude <= ideal_max:
            # In ideal range
            return 100.0
        elif amplitude < ideal_min:
            # Too quiet
            return max(0, amplitude / ideal_min * 100)
        else:
            # Too loud (clipping risk)
            excess = amplitude - ideal_max
            return max(0, 100 - excess * 200)

    def _analyze_vibrato(self) -> float:
        """Analyze vibrato quality (rate and depth)."""
        if len(self.vibrato_buffer) < 20:
            return 50.0  # Neutral score

        pitches = list(self.vibrato_buffer)

        # Calculate pitch variation
        pitch_std = np.std(pitches)

        # Good vibrato: 5-8 Hz rate, 20-50 cents depth
        # Convert std to approximate cents
        mean_pitch = np.mean(pitches)
        if mean_pitch > 0:
            vibrato_cents = (pitch_std / mean_pitch) * 1200
        else:
            vibrato_cents = 0

        # Score based on vibrato characteristics
        if 10 <= vibrato_cents <= 60:
            # Good vibrato range
            return 80 + (20 * (1 - abs(vibrato_cents - 35) / 35))
        elif vibrato_cents < 10:
            # Little to no vibrato (not necessarily bad)
            return 50 + vibrato_cents * 3
        else:
            # Excessive wobble
            return max(0, 80 - (vibrato_cents - 60))

    def _hz_to_note_name(self, freq: float) -> str:
        """Convert frequency to note name."""
        if freq <= 0:
            return "N/A"

        note_names = ['C', 'C#', 'D', 'D#', 'E', 'F',
                     'F#', 'G', 'G#', 'A', 'A#', 'B']

        # Calculate MIDI note number
        midi = 69 + 12 * np.log2(freq / 440.0)
        midi_rounded = int(round(midi))

        note_idx = midi_rounded % 12
        octave = midi_rounded // 12 - 1

        return f"{note_names[note_idx]}{octave}"

    def _generate_feedback(self, pitch_accuracy: float, timing_accuracy: float,
                          pitch_hz: float, vibrato: float) -> str:
        """Generate human-readable feedback."""
        feedback_parts = []

        # Pitch feedback
        if pitch_accuracy >= 90:
            feedback_parts.append("Perfect pitch!")
        elif pitch_accuracy >= 75:
            feedback_parts.append("Good pitch")
        elif pitch_accuracy >= 60:
            cents_off = self._calculate_cents_off(pitch_hz)
            if cents_off > 0:
                feedback_parts.append("Slightly sharp")
            else:
                feedback_parts.append("Slightly flat")
        else:
            cents_off = self._calculate_cents_off(pitch_hz)
            if cents_off > 0:
                feedback_parts.append("Too high!")
            else:
                feedback_parts.append("Too low!")

        # Timing feedback
        if timing_accuracy < 60:
            feedback_parts.append("Watch your timing")

        # Vibrato feedback
        if vibrato >= 80:
            feedback_parts.append("Nice vibrato!")

        return " | ".join(feedback_parts) if feedback_parts else "Keep singing!"

    def is_on_pitch(self, pitch_hz: float) -> bool:
        """Check if the given pitch is within tolerance."""
        if self.expected_pitch_hz is None:
            return True

        cents_off = abs(self._calculate_cents_off(pitch_hz))
        return cents_off <= self.tolerance_cents

    def get_statistics(self) -> Dict:
        """Get overall session statistics."""
        accuracy_rate = (self.on_pitch_samples / self.total_samples * 100
                        if self.total_samples > 0 else 0)

        return {
            'total_samples': self.total_samples,
            'on_pitch_samples': self.on_pitch_samples,
            'accuracy_rate': round(accuracy_rate, 1),
            'current_streak': self.current_streak,
            'best_streak': self.best_streak,
            'avg_pitch': np.mean(self.pitch_history) if self.pitch_history else 0,
            'pitch_stability': 100 - np.std(self.pitch_history) if self.pitch_history else 0
        }

    def reset(self):
        """Reset analyzer state for new session."""
        self.pitch_history.clear()
        self.timing_history.clear()
        self.amplitude_history.clear()
        self.vibrato_buffer.clear()
        self.total_samples = 0
        self.on_pitch_samples = 0
        self.current_streak = 0
        self.best_streak = 0
        self.expected_pitch_hz = None
        self.expected_note_name = None


class PitchVisualizer:
    """Helper class for pitch visualization data."""

    @staticmethod
    def get_piano_roll_position(freq: float, min_freq: float = 80,
                                max_freq: float = 1000) -> float:
        """
        Convert frequency to a 0-1 position for piano roll display.

        Args:
            freq: Frequency in Hz
            min_freq: Minimum displayable frequency
            max_freq: Maximum displayable frequency

        Returns:
            Position from 0 (low) to 1 (high)
        """
        if freq <= 0 or freq < min_freq:
            return 0

        if freq > max_freq:
            return 1

        # Logarithmic scale for natural pitch perception
        log_min = np.log2(min_freq)
        log_max = np.log2(max_freq)
        log_freq = np.log2(freq)

        return (log_freq - log_min) / (log_max - log_min)

    @staticmethod
    def get_pitch_color(accuracy: float) -> Tuple[int, int, int]:
        """
        Get RGB color based on pitch accuracy.

        Args:
            accuracy: Pitch accuracy 0-100

        Returns:
            Tuple of (R, G, B) values 0-255
        """
        if accuracy >= 90:
            return (0, 255, 100)     # Green - perfect
        elif accuracy >= 75:
            return (150, 255, 0)     # Yellow-green - good
        elif accuracy >= 60:
            return (255, 200, 0)     # Yellow - okay
        elif accuracy >= 40:
            return (255, 100, 0)     # Orange - needs work
        else:
            return (255, 50, 50)     # Red - off pitch

    @staticmethod
    def generate_pitch_graph_data(pitch_history: List[float],
                                  expected_pitch: Optional[float] = None,
                                  window_size: int = 50) -> Dict:
        """
        Generate data for pitch graph visualization.

        Args:
            pitch_history: List of detected pitches
            expected_pitch: Expected pitch frequency
            window_size: Number of points to display

        Returns:
            Dict with graph data
        """
        # Get recent pitches
        recent = pitch_history[-window_size:] if len(pitch_history) > window_size else pitch_history

        if not recent:
            return {'points': [], 'expected': None}

        # Normalize to display range
        min_pitch = min(recent) * 0.8
        max_pitch = max(recent) * 1.2

        points = []
        for i, pitch in enumerate(recent):
            x = i / len(recent)
            y = (pitch - min_pitch) / (max_pitch - min_pitch) if max_pitch > min_pitch else 0.5
            points.append({'x': x, 'y': y, 'pitch': pitch})

        expected_y = None
        if expected_pitch and min_pitch < expected_pitch < max_pitch:
            expected_y = (expected_pitch - min_pitch) / (max_pitch - min_pitch)

        return {
            'points': points,
            'expected': expected_y,
            'min_pitch': min_pitch,
            'max_pitch': max_pitch
        }
