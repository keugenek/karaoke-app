"""
Lyrics Synchronization Module
Fetches synchronized lyrics and manages timing for karaoke display.
"""

import os
import re
import json
import time
from typing import Optional, Dict, List, Any

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


class LyricsEngine:
    """
    Lyrics fetching and synchronization engine.
    Supports multiple lyrics sources and time-synced formats.
    """

    def __init__(self):
        """Initialize the lyrics engine."""
        # API keys for lyrics services
        self.genius_api_key = os.environ.get('GENIUS_API_KEY', '')
        self.musixmatch_api_key = os.environ.get('MUSIXMATCH_API_KEY', '')

        # Cache for fetched lyrics
        self.lyrics_cache = {}

        # Demo lyrics database for testing
        self.demo_lyrics = self._load_demo_lyrics()

    def get_lyrics(self, title: str, artist: str) -> Optional[Dict]:
        """
        Get synchronized lyrics for a song.

        Args:
            title: Song title
            artist: Artist name

        Returns:
            Dict with lyrics data including time-synced lines, or None
        """
        cache_key = f"{artist.lower()}_{title.lower()}"

        # Check cache first
        if cache_key in self.lyrics_cache:
            return self.lyrics_cache[cache_key]

        # Try to fetch synchronized lyrics
        lyrics = None

        # Try Musixmatch (has sync data)
        if self.musixmatch_api_key:
            lyrics = self._fetch_musixmatch(title, artist)

        # Try Genius (usually unsynced)
        if not lyrics and self.genius_api_key:
            lyrics = self._fetch_genius(title, artist)

        # Try free APIs
        if not lyrics:
            lyrics = self._fetch_free_lyrics(title, artist)

        # Fall back to demo lyrics
        if not lyrics:
            lyrics = self._get_demo_lyrics(title, artist)

        # Cache result
        if lyrics:
            self.lyrics_cache[cache_key] = lyrics

        return lyrics

    def _fetch_musixmatch(self, title: str, artist: str) -> Optional[Dict]:
        """Fetch lyrics from Musixmatch API."""
        if not REQUESTS_AVAILABLE:
            return None

        try:
            # Search for track
            search_url = "https://api.musixmatch.com/ws/1.1/track.search"
            response = requests.get(search_url, params={
                'q_track': title,
                'q_artist': artist,
                'f_has_lyrics': 1,
                'page_size': 1,
                'apikey': self.musixmatch_api_key
            }, timeout=10)

            if response.status_code != 200:
                return None

            data = response.json()
            tracks = data.get('message', {}).get('body', {}).get('track_list', [])

            if not tracks:
                return None

            track_id = tracks[0]['track']['track_id']

            # Get synchronized lyrics (subtitles)
            subtitle_url = "https://api.musixmatch.com/ws/1.1/track.subtitle.get"
            response = requests.get(subtitle_url, params={
                'track_id': track_id,
                'subtitle_format': 'lrc',
                'apikey': self.musixmatch_api_key
            }, timeout=10)

            if response.status_code == 200:
                subtitle_data = response.json()
                subtitle_body = subtitle_data.get('message', {}).get('body', {})

                if subtitle_body.get('subtitle'):
                    subtitle = subtitle_body['subtitle']['subtitle_body']
                    return self._parse_lrc(subtitle, title, artist)

            # Fall back to non-synced lyrics
            lyrics_url = "https://api.musixmatch.com/ws/1.1/track.lyrics.get"
            response = requests.get(lyrics_url, params={
                'track_id': track_id,
                'apikey': self.musixmatch_api_key
            }, timeout=10)

            if response.status_code == 200:
                lyrics_data = response.json()
                lyrics_body = lyrics_data.get('message', {}).get('body', {})

                if lyrics_body.get('lyrics'):
                    lyrics_text = lyrics_body['lyrics']['lyrics_body']
                    return self._create_estimated_sync(lyrics_text, title, artist)

        except Exception as e:
            print(f"Musixmatch API error: {e}")

        return None

    def _fetch_genius(self, title: str, artist: str) -> Optional[Dict]:
        """Fetch lyrics from Genius API."""
        if not REQUESTS_AVAILABLE:
            return None

        try:
            # Search for song
            search_url = "https://api.genius.com/search"
            headers = {'Authorization': f'Bearer {self.genius_api_key}'}

            response = requests.get(search_url, headers=headers, params={
                'q': f"{title} {artist}"
            }, timeout=10)

            if response.status_code != 200:
                return None

            data = response.json()
            hits = data.get('response', {}).get('hits', [])

            if not hits:
                return None

            # Get song URL and scrape lyrics
            song_url = hits[0]['result']['url']
            # Note: Would need to scrape the page for actual lyrics
            # Genius doesn't provide lyrics directly via API

        except Exception as e:
            print(f"Genius API error: {e}")

        return None

    def _fetch_free_lyrics(self, title: str, artist: str) -> Optional[Dict]:
        """Try free lyrics APIs."""
        if not REQUESTS_AVAILABLE:
            return None

        # Try lyrics.ovh
        try:
            url = f"https://api.lyrics.ovh/v1/{artist}/{title}"
            response = requests.get(url, timeout=10)

            if response.status_code == 200:
                data = response.json()
                if data.get('lyrics'):
                    return self._create_estimated_sync(
                        data['lyrics'], title, artist
                    )
        except Exception as e:
            print(f"lyrics.ovh error: {e}")

        return None

    def _parse_lrc(self, lrc_content: str, title: str, artist: str) -> Dict:
        """
        Parse LRC format lyrics into structured format.

        LRC format example:
        [00:12.34]First line of lyrics
        [00:17.56]Second line of lyrics
        """
        lines = []
        pattern = r'\[(\d{2}):(\d{2})\.(\d{2,3})\](.*)'

        for line in lrc_content.strip().split('\n'):
            match = re.match(pattern, line)
            if match:
                minutes = int(match.group(1))
                seconds = int(match.group(2))
                milliseconds = int(match.group(3))

                # Handle both 2 and 3 digit milliseconds
                if len(match.group(3)) == 2:
                    milliseconds *= 10

                timestamp = minutes * 60 + seconds + milliseconds / 1000
                text = match.group(4).strip()

                if text:  # Skip empty lines
                    lines.append({
                        'timestamp': timestamp,
                        'text': text,
                        'duration': 0  # Will be calculated
                    })

        # Calculate durations
        for i in range(len(lines) - 1):
            lines[i]['duration'] = lines[i + 1]['timestamp'] - lines[i]['timestamp']

        if lines:
            lines[-1]['duration'] = 5.0  # Default duration for last line

        return {
            'title': title,
            'artist': artist,
            'synced': True,
            'lines': lines,
            'total_duration': lines[-1]['timestamp'] + lines[-1]['duration'] if lines else 0
        }

    def _create_estimated_sync(self, lyrics_text: str, title: str, artist: str,
                                avg_line_duration: float = 3.5) -> Dict:
        """
        Create estimated time sync for unsynced lyrics.

        Args:
            lyrics_text: Raw lyrics text
            title: Song title
            artist: Artist name
            avg_line_duration: Average duration per line in seconds
        """
        # Clean and split lyrics
        lines = []
        raw_lines = lyrics_text.strip().split('\n')

        current_time = 0.0

        for raw_line in raw_lines:
            text = raw_line.strip()

            if not text:
                # Empty line = short pause
                current_time += 1.0
                continue

            # Estimate duration based on word count
            word_count = len(text.split())
            duration = max(2.0, min(6.0, word_count * 0.4 + 1.5))

            lines.append({
                'timestamp': current_time,
                'text': text,
                'duration': duration
            })

            current_time += duration

        return {
            'title': title,
            'artist': artist,
            'synced': False,  # Estimated sync
            'lines': lines,
            'total_duration': current_time
        }

    def _get_demo_lyrics(self, title: str, artist: str) -> Optional[Dict]:
        """Get demo lyrics for testing."""
        key = title.lower().replace(' ', '_')

        if key in self.demo_lyrics:
            return self.demo_lyrics[key]

        # Return generic demo lyrics
        return self._create_generic_demo(title, artist)

    def _create_generic_demo(self, title: str, artist: str) -> Dict:
        """Create generic demo lyrics for any song."""
        return {
            'title': title,
            'artist': artist,
            'synced': True,
            'lines': [
                {'timestamp': 0.0, 'text': f'♪ {title} ♪', 'duration': 3.0, 'pitch': 'C4'},
                {'timestamp': 3.0, 'text': f'by {artist}', 'duration': 2.5, 'pitch': 'D4'},
                {'timestamp': 5.5, 'text': '♪ ♪ ♪', 'duration': 2.0, 'pitch': 'E4'},
                {'timestamp': 7.5, 'text': 'Verse one begins here', 'duration': 3.0, 'pitch': 'F4'},
                {'timestamp': 10.5, 'text': 'Singing along with the beat', 'duration': 3.0, 'pitch': 'G4'},
                {'timestamp': 13.5, 'text': 'Every word comes alive', 'duration': 3.0, 'pitch': 'A4'},
                {'timestamp': 16.5, 'text': 'In this moment so sweet', 'duration': 3.0, 'pitch': 'B4'},
                {'timestamp': 19.5, 'text': '♪ Chorus time ♪', 'duration': 2.5, 'pitch': 'C5'},
                {'timestamp': 22.0, 'text': 'Sing it loud, sing it proud', 'duration': 3.0, 'pitch': 'D5'},
                {'timestamp': 25.0, 'text': 'Let your voice be heard', 'duration': 3.0, 'pitch': 'E5'},
                {'timestamp': 28.0, 'text': 'Through the music and the crowd', 'duration': 3.0, 'pitch': 'F5'},
                {'timestamp': 31.0, 'text': 'Every single word', 'duration': 3.5, 'pitch': 'G5'},
                {'timestamp': 34.5, 'text': '♪ ♪ ♪', 'duration': 3.0, 'pitch': 'C4'},
            ],
            'total_duration': 37.5
        }

    def _load_demo_lyrics(self) -> Dict:
        """Load demo lyrics database."""
        return {
            'bohemian_rhapsody': {
                'title': 'Bohemian Rhapsody',
                'artist': 'Queen',
                'synced': True,
                'lines': [
                    {'timestamp': 0.0, 'text': 'Is this the real life?', 'duration': 2.5, 'pitch': 'Bb3'},
                    {'timestamp': 2.5, 'text': 'Is this just fantasy?', 'duration': 2.5, 'pitch': 'C4'},
                    {'timestamp': 5.0, 'text': 'Caught in a landslide', 'duration': 2.0, 'pitch': 'D4'},
                    {'timestamp': 7.0, 'text': 'No escape from reality', 'duration': 3.0, 'pitch': 'Eb4'},
                    {'timestamp': 10.0, 'text': 'Open your eyes', 'duration': 2.5, 'pitch': 'F4'},
                    {'timestamp': 12.5, 'text': 'Look up to the skies and see', 'duration': 3.5, 'pitch': 'G4'},
                    {'timestamp': 16.0, 'text': 'I\'m just a poor boy', 'duration': 2.5, 'pitch': 'Ab4'},
                    {'timestamp': 18.5, 'text': 'I need no sympathy', 'duration': 3.0, 'pitch': 'Bb4'},
                    {'timestamp': 21.5, 'text': 'Because I\'m easy come, easy go', 'duration': 3.5, 'pitch': 'C5'},
                    {'timestamp': 25.0, 'text': 'Little high, little low', 'duration': 3.0, 'pitch': 'D5'},
                    {'timestamp': 28.0, 'text': 'Any way the wind blows', 'duration': 4.0, 'pitch': 'Eb5'},
                    {'timestamp': 32.0, 'text': 'Doesn\'t really matter to me', 'duration': 4.0, 'pitch': 'F5'},
                    {'timestamp': 36.0, 'text': 'To me...', 'duration': 5.0, 'pitch': 'G5'},
                ],
                'total_duration': 41.0
            },
            'hotel_california': {
                'title': 'Hotel California',
                'artist': 'Eagles',
                'synced': True,
                'lines': [
                    {'timestamp': 0.0, 'text': 'On a dark desert highway', 'duration': 3.5, 'pitch': 'B3'},
                    {'timestamp': 3.5, 'text': 'Cool wind in my hair', 'duration': 3.0, 'pitch': 'C#4'},
                    {'timestamp': 6.5, 'text': 'Warm smell of colitas', 'duration': 3.0, 'pitch': 'D4'},
                    {'timestamp': 9.5, 'text': 'Rising up through the air', 'duration': 3.5, 'pitch': 'E4'},
                    {'timestamp': 13.0, 'text': 'Up ahead in the distance', 'duration': 3.0, 'pitch': 'F#4'},
                    {'timestamp': 16.0, 'text': 'I saw a shimmering light', 'duration': 3.5, 'pitch': 'G#4'},
                    {'timestamp': 19.5, 'text': 'My head grew heavy', 'duration': 2.5, 'pitch': 'A4'},
                    {'timestamp': 22.0, 'text': 'And my sight grew dim', 'duration': 3.0, 'pitch': 'B4'},
                    {'timestamp': 25.0, 'text': 'I had to stop for the night', 'duration': 4.0, 'pitch': 'C#5'},
                ],
                'total_duration': 29.0
            },
            "don't_stop_believin'": {
                'title': "Don't Stop Believin'",
                'artist': 'Journey',
                'synced': True,
                'lines': [
                    {'timestamp': 0.0, 'text': 'Just a small town girl', 'duration': 3.0, 'pitch': 'E4'},
                    {'timestamp': 3.0, 'text': 'Livin\' in a lonely world', 'duration': 3.5, 'pitch': 'F#4'},
                    {'timestamp': 6.5, 'text': 'She took the midnight train', 'duration': 3.0, 'pitch': 'G#4'},
                    {'timestamp': 9.5, 'text': 'Goin\' anywhere', 'duration': 3.5, 'pitch': 'A4'},
                    {'timestamp': 13.0, 'text': 'Just a city boy', 'duration': 3.0, 'pitch': 'B4'},
                    {'timestamp': 16.0, 'text': 'Born and raised in South Detroit', 'duration': 4.0, 'pitch': 'C#5'},
                    {'timestamp': 20.0, 'text': 'He took the midnight train', 'duration': 3.0, 'pitch': 'D5'},
                    {'timestamp': 23.0, 'text': 'Goin\' anywhere', 'duration': 4.0, 'pitch': 'E5'},
                    {'timestamp': 27.0, 'text': '♪ ♪ ♪', 'duration': 3.0, 'pitch': 'E4'},
                    {'timestamp': 30.0, 'text': 'Don\'t stop believin\'', 'duration': 3.5, 'pitch': 'F#4'},
                    {'timestamp': 33.5, 'text': 'Hold on to that feelin\'', 'duration': 4.0, 'pitch': 'G#4'},
                ],
                'total_duration': 37.5
            }
        }

    def adjust_sync_offset(self, lyrics: Dict, offset_seconds: float) -> Dict:
        """
        Adjust timing offset for lyrics synchronization.

        Args:
            lyrics: Lyrics dict with lines
            offset_seconds: Offset to add (positive = delay, negative = advance)

        Returns:
            Adjusted lyrics dict
        """
        adjusted = lyrics.copy()
        adjusted['lines'] = []

        for line in lyrics.get('lines', []):
            adjusted_line = line.copy()
            adjusted_line['timestamp'] = max(0, line['timestamp'] + offset_seconds)
            adjusted['lines'].append(adjusted_line)

        return adjusted

    def get_current_line(self, lyrics: Dict, current_time: float) -> Optional[Dict]:
        """
        Get the current lyric line based on playback time.

        Args:
            lyrics: Lyrics dict
            current_time: Current playback time in seconds

        Returns:
            Current line dict or None
        """
        lines = lyrics.get('lines', [])

        for i, line in enumerate(lines):
            line_end = line['timestamp'] + line['duration']
            if line['timestamp'] <= current_time < line_end:
                return {
                    'index': i,
                    'line': line,
                    'progress': (current_time - line['timestamp']) / line['duration']
                }

        return None

    def get_upcoming_lines(self, lyrics: Dict, current_time: float,
                          count: int = 3) -> List[Dict]:
        """
        Get upcoming lyric lines for preview.

        Args:
            lyrics: Lyrics dict
            current_time: Current playback time
            count: Number of upcoming lines to return

        Returns:
            List of upcoming line dicts
        """
        lines = lyrics.get('lines', [])
        upcoming = []

        for line in lines:
            if line['timestamp'] > current_time:
                upcoming.append(line)
                if len(upcoming) >= count:
                    break

        return upcoming
