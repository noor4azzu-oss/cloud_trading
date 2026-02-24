#!/bin/bash

echo "💠 Noor Bridge VPS Setup"
echo "═══════════════════════"

# Update system
sudo apt update && sudo apt install -y python3-pip python3-venv

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Create mt5_files directory
mkdir -p mt5_files

echo "✅ Setup Complete!"
echo "Run the bot with: source venv/bin/activate && python3 noor_bridge.py"
