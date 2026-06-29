#!/bin/bash
set -e

echo "Setting up Ride Aggregator Agent..."

if ! command -v python3 &> /dev/null; then
    echo "Python 3 is required but not installed."
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
if [[ $(echo "$PYTHON_VERSION < 3.10" | bc -l) -eq 1 ]]; then
    echo "Python 3.10+ is required. Found: $PYTHON_VERSION"
    exit 1
fi

echo "Creating virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

echo "Installing package in development mode..."
pip install --upgrade pip
pip install -e ".[dev]"

echo "Installing Playwright browsers..."
playwright install chromium

if [ ! -f .env ]; then
    echo "Creating .env file from template..."
    cp .env.example .env
    echo "Please edit .env and add your OPENAI_API_KEY"
fi

echo ""
echo "Setup complete!"
echo ""
echo "To activate the environment:"
echo "  source .venv/bin/activate"
echo ""
echo "To run the agent:"
echo "  ride-agent --interactive"
echo "  ride-agent \"Get me a ride from Connaught Place to the airport\""
echo ""
