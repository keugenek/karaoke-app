#!/bin/bash

# Karaoke App Launcher

echo "🎤 Karaoke App"
echo "=============="

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install -q flask flask-socketio eventlet numpy scipy requests python-dotenv

# Check for optional audio dependencies
echo "Checking audio dependencies..."
pip install -q sounddevice 2>/dev/null || echo "Note: sounddevice not available (mock audio will be used)"
pip install -q aubio 2>/dev/null || echo "Note: aubio not available (basic pitch detection will be used)"

# Start the app
echo ""
echo "Starting Karaoke App..."
echo "Open http://localhost:5000 in your browser"
echo ""
python app.py
