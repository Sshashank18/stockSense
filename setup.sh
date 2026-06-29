#!/bin/bash
# ═══════════════════════════════════════════════════════════
#  StockSense Setup Script
#  Run: bash setup.sh
# ═══════════════════════════════════════════════════════════

set -e

echo ""
echo "  ██████  ████████  ██████   ██████ ██   ██"
echo " ██          ██    ██    ██ ██      ██  ██ "
echo "  ██████     ██    ██    ██ ██      █████  "
echo "       ██    ██    ██    ██ ██      ██  ██ "
echo "  ██████     ██     ██████   ██████ ██   ██"
echo ""
echo "  StockSense — AI Portfolio Intelligence v2"
echo "═══════════════════════════════════════════"
echo ""

# Check Python
if ! command -v python3 &>/dev/null; then
  echo "❌ Python 3 not found. Install from https://python.org"
  exit 1
fi

echo "✅ Python found: $(python3 --version)"

# Check for API key
if [ -z "$ANTHROPIC_API_KEY" ]; then
  echo ""
  echo "⚠️  ANTHROPIC_API_KEY not set."
  read -p "   Enter your Anthropic API key (sk-ant-...): " KEY
  export ANTHROPIC_API_KEY="$KEY"
  echo "   (Add 'export ANTHROPIC_API_KEY=$KEY' to your ~/.bashrc to persist)"
fi

echo ""
echo "📦 Installing dependencies..."
cd backend
pip install -r requirements.txt -q

echo ""
echo "🚀 Starting StockSense..."
echo "   → App:     http://localhost:8000"
echo "   → API docs: http://localhost:8000/docs"
echo ""
echo "   Press Ctrl+C to stop"
echo ""

# Copy frontend into backend serving location
cp -r ../frontend/* . 2>/dev/null || true
mkdir -p data

python main.py
