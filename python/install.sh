#!/usr/bin/env bash
# TradeBot Free — One-command Mac installer
# Usage: bash install.sh
set -e
GREEN='\033[0;32m'; BLUE='\033[0;34m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
log()  { echo -e "${GREEN}[✓]${NC} $1"; }
info() { echo -e "${BLUE}[→]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }

echo -e "${BOLD}\n  TradeBot Free — Mac Installer\n${NC}"

# Homebrew
if ! command -v brew &>/dev/null; then
    info "Installing Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    [[ -f /opt/homebrew/bin/brew ]] && eval "$(/opt/homebrew/bin/brew shellenv)" && echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
fi
log "Homebrew ready"

# Python
if ! command -v python3.11 &>/dev/null && ! python3 --version 2>&1 | grep -q "3\.\(11\|12\|13\)"; then
    info "Installing Python 3.11..."; brew install python@3.11 --quiet
fi
PY=$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3)
log "Python: $($PY --version)"

# Ollama
if ! command -v ollama &>/dev/null; then
    info "Installing Ollama (free local AI)..."; brew install ollama --quiet; log "Ollama installed"
fi
if ! curl -s http://localhost:11434/api/tags &>/dev/null; then
    ollama serve &>/tmp/ollama.log & sleep 4; log "Ollama server started"
fi
if ! ollama list 2>/dev/null | grep -q "llama3.2"; then
    warn "Downloading llama3.2 model (~2GB — grab a coffee)..."
    ollama pull llama3.2; log "llama3.2 ready"
fi

# Virtual environment
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [[ ! -d "$SCRIPT_DIR/.venv" ]]; then
    info "Creating virtual environment..."
    $PY -m venv "$SCRIPT_DIR/.venv" 2>/dev/null || $PY -m venv "$SCRIPT_DIR/.venv" --without-pip
    if [[ ! -f "$SCRIPT_DIR/.venv/bin/pip" ]]; then
        curl -s https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
        "$SCRIPT_DIR/.venv/bin/python" /tmp/get-pip.py --quiet 2>/dev/null || true
    fi
fi
VPIP="$SCRIPT_DIR/.venv/bin/pip"
VPYTHON="$SCRIPT_DIR/.venv/bin/python"
info "Installing packages..."
$VPIP install --quiet --upgrade pip
$VPIP install --quiet pandas numpy requests yfinance nltk praw schedule pytz
$VPYTHON -c "import nltk; nltk.download('vader_lexicon', quiet=True)" 2>/dev/null || true
log "Packages installed"

# Sanity check
cd "$SCRIPT_DIR"
$VPYTHON -c "
from config import WATCHLIST
from bot.signals import SignalEngine
from bot.risk import RiskManager
from data.fetcher import fetch_fear_greed
print(f'  Symbols: {len(WATCHLIST)}')
fg = fetch_fear_greed()
print(f'  Fear & Greed: {fg[\"value\"]} ({fg[\"label\"]})')
print('  All imports OK')
" && log "Sanity check passed"

# Control script
cat > "$HOME/tradebot_control.sh" << CTLEOF
#!/usr/bin/env bash
DIR="$SCRIPT_DIR"
VENV="$SCRIPT_DIR/.venv"
cd "\$DIR"
case "\${1:-status}" in
  start)    "\$VENV/bin/python" main.py;;
  backtest) "\$VENV/bin/python" main.py --backtest "\${2:-60}";;
  agent)    "\$VENV/bin/python" main.py --agent-only;;
  logs)     tail -f "\$DIR/logs/bot.log";;
  status)   tail -20 "\$DIR/logs/bot.log" 2>/dev/null || echo "Not started yet";;
  *)        echo "Usage: bash ~/tradebot_control.sh [start|backtest|agent|logs|status]";;
esac
CTLEOF
chmod +x "$HOME/tradebot_control.sh"

echo -e "\n${GREEN}${BOLD}  Installation complete!${NC}"
echo -e "  ${BOLD}Run backtest:${NC}  bash ~/tradebot_control.sh backtest 60"
echo -e "  ${BOLD}Start bot:${NC}     bash ~/tradebot_control.sh start"
echo -e "  ${BOLD}Watch logs:${NC}    bash ~/tradebot_control.sh logs"
echo ""
