#!/bin/bash

# 🚀 Amanda The Cleaner Bot - Systemd Service Setup Script
# Professional systemd integration for Amanda

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m'

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AMANDA_DIR="$(dirname "$SCRIPT_DIR")"
SERVICE_FILE="$SCRIPT_DIR/amanda.service"
TIMER_FILE="$SCRIPT_DIR/amanda.timer"
SERVICE_NAME="amanda-cleaner"
USER_SERVICE_DIR="$HOME/.config/systemd/user"
SYSTEM_SERVICE_DIR="/etc/systemd/system"

# Banner
print_banner() {
    echo -e "${PURPLE}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                   🚀 Amanda Systemd Setup                    ║"
    echo "║              Professional Service Integration                ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# Detect installation type
detect_install_type() {
    if [[ $EUID -eq 0 ]]; then
        echo "system"
    else
        if systemctl --user --quiet is-active lost 2>/dev/null; then
            echo "user"
        else
            echo "system"
        fi
    fi
}

# Check dependencies
check_dependencies() {
    echo -e "${CYAN}🔍 Checking dependencies...${NC}"
    
    local missing_deps=()
    
    # Check systemd
    if ! command -v systemctl &> /dev/null; then
        missing_deps+=("systemd")
    else
        echo -e "${GREEN}✅ systemd available${NC}"
    fi
    
    # Check Python
    if ! command -v python3 &> /dev/null; then
        missing_deps+=("python3")
    else
        echo -e "${GREEN}✅ Python 3 available${NC}"
    fi
    
    # Check Amanda files
    if [[ ! -f "$AMANDA_DIR/amanda.py" ]]; then
        echo -e "${RED}❌ Amanda main script not found${NC}"
        exit 1
    fi
    
    if [[ ! -f "$AMANDA_DIR/config.json" ]]; then
        echo -e "${YELLOW}⚠️  Config file not found${NC}"
        read -p "Create default config? (y/N): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            create_default_config
        fi
    fi
    
    if [[ ${#missing_deps[@]} -ne 0 ]]; then
        echo -e "${RED}❌ Missing dependencies: ${missing_deps[*]}${NC}"
        exit 1
    fi
}

# Create default config
create_default_config() {
    cat > "$AMANDA_DIR/config.json" << 'EOF'
{
  "telegram_token": "YOUR_BOT_TOKEN",
  "chat_id": "YOUR_CHAT_ID",
  "folders_to_clean": [
    "/home/$USER/Downloads",
    "/home/$USER/Desktop"
  ],
  "sorting_rules": {
    "Documents": [".pdf", ".docx", ".txt"],
    "Images": [".jpg", ".png", ".gif"],
    "Videos": [".mp4", ".avi", ".mkv"]
  },
  "auto_archive_days": 30,
  "notify_telegram": true,
  "night_mode": true
}
EOF
    sed -i "s/\$USER/$USER/g" "$AMANDA_DIR/config.json"
    echo -e "${GREEN}✅ Default config created${NC}"
}

# Create service files with proper paths
create_service_files() {
    local install_type=$1
    local username=$(whoami)
    
    echo -e "${CYAN}📁 Creating systemd service files...${NC}"
    
    # Create service file with actual paths
    cat > "$SERVICE_FILE" << EOF
[Unit]
Description=Amanda The Cleaner Bot - Intelligent File Organization Service
Documentation=https://github.com/yourusername/amanda-cleaner
Wants=network-online.target
After=network-online.target
After=multi-user.target
ConditionPathExists=$AMANDA_DIR/config.json

[Service]
Type=simple
User=$username
Group=$username
WorkingDirectory=$AMANDA_DIR
ExecStart=/usr/bin/python3 $AMANDA_DIR/amanda.py
ExecReload=/bin/kill -HUP \$MAINPID

# Security and isolation
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=$AMANDA_DIR /home/$username/Downloads /home/$username/Desktop /home/$username/Documents
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictRealtime=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
LockPersonality=yes

# Resource management
MemoryMax=512M
CPUQuota=100%
IOWeight=100
Nice=10

# Restart and failure handling
Restart=on-failure
RestartSec=10s
StartLimitInterval=300
StartLimitBurst=5

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=amanda-cleaner

# Environment
Environment=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin
Environment=PYTHONPATH=$AMANDA_DIR
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

    # Create timer file
    cat > "$TIMER_FILE" << EOF
[Unit]
Description=Amanda The Cleaner Bot - Scheduled Cleaning Timer
Documentation=https://github.com/yourusername/amanda-cleaner
Requires=amanda.service
After=network-online.target

[Timer]
OnCalendar=*-*-* 20:00:00
Persistent=true
RandomizedDelaySec=300
AccuracySec=1h

[Install]
WantedBy=timers.target
EOF

    echo -e "${GREEN}✅ Service files created${NC}"
}

# Install service files
install_service_files() {
    local install_type=$1
    
    echo -e "${CYAN}📥 Installing systemd service...${NC}"
    
    if [[ "$install_type" == "user" ]]; then
        # User service installation
        mkdir -p "$USER_SERVICE_DIR"
        cp "$SERVICE_FILE" "$USER_SERVICE_DIR/$SERVICE_NAME.service"
        cp "$TIMER_FILE" "$USER_SERVICE_DIR/$SERVICE_NAME.timer"
        echo -e "${GREEN}✅ User service installed to $USER_SERVICE_DIR${NC}"
    else
        # System service installation
        sudo cp "$SERVICE_FILE" "$SYSTEM_SERVICE_DIR/$SERVICE_NAME.service"
        sudo cp "$TIMER_FILE" "$SYSTEM_SERVICE_DIR/$SERVICE_NAME.timer"
        sudo systemctl daemon-reload
        echo -e "${GREEN}✅ System service installed to $SYSTEM_SERVICE_DIR${NC}"
    fi
}

# Enable and start services
enable_services() {
    local install_type=$1
    
    echo -e "${CYAN}🔧 Enabling and starting services...${NC}"
    
    if [[ "$install_type" == "user" ]]; then
        systemctl --user daemon-reload
        systemctl --user enable "$SERVICE_NAME.timer"
        systemctl --user start "$SERVICE_NAME.timer"
        systemctl --user enable "$SERVICE_NAME.service"
    else
        sudo systemctl daemon-reload
        sudo systemctl enable "$SERVICE_NAME.timer"
        sudo systemctl start "$SERVICE_NAME.timer"
        sudo systemctl enable "$SERVICE_NAME.service"
    fi
    
    echo -e "${GREEN}✅ Services enabled and started${NC}"
}

# Test service
test_service() {
    local install_type=$1
    
    echo -e "${CYAN}🧪 Testing Amanda service...${NC}"
    
    if [[ "$install_type" == "user" ]]; then
        systemctl --user status "$SERVICE_NAME.service" --no-pager -l
    else
        sudo systemctl status "$SERVICE_NAME.service" --no-pager -l
    fi
}

# Show service status
show_status() {
    local install_type=$1
    
    echo -e "${CYAN}📊 Service Status:${NC}"
    
    if [[ "$install_type" == "user" ]]; then
        echo -e "${BLUE}Service:${NC}"
        systemctl --user status "$SERVICE_NAME.service" --no-pager -l | head -10
        echo -e "${BLUE}Timer:${NC}"
        systemctl --user status "$SERVICE_NAME.timer" --no-pager -l | head -10
        echo -e "${BLUE}Timers:${NC}"
        systemctl --user list-timers --all
    else
        echo -e "${BLUE}Service:${NC}"
        sudo systemctl status "$SERVICE_NAME.service" --no-pager -l | head -10
        echo -e "${BLUE}Timer:${NC}"
        sudo systemctl status "$SERVICE_NAME.timer" --no-pager -l | head -10
        echo -e "${BLUE}Timers:${NC}"
        sudo systemctl list-timers --all
    fi
}

# Remove services
remove_services() {
    local install_type=$1
    
    echo -e "${YELLOW}🗑️  Removing Amanda services...${NC}"
    
    if [[ "$install_type" == "user" ]]; then
        systemctl --user stop "$SERVICE_NAME.timer" 2>/dev/null || true
        systemctl --user stop "$SERVICE_NAME.service" 2>/dev/null || true
        systemctl --user disable "$SERVICE_NAME.timer" 2>/dev/null || true
        systemctl --user disable "$SERVICE_NAME.service" 2>/dev/null || true
        systemctl --user daemon-reload
        rm -f "$USER_SERVICE_DIR/$SERVICE_NAME.service" "$USER_SERVICE_DIR/$SERVICE_NAME.timer"
        systemctl --user reset-failed
    else
        sudo systemctl stop "$SERVICE_NAME.timer" 2>/dev/null || true
        sudo systemctl stop "$SERVICE_NAME.service" 2>/dev/null || true
        sudo systemctl disable "$SERVICE_NAME.timer" 2>/dev/null || true
        sudo systemctl disable "$SERVICE_NAME.service" 2>/dev/null || true
        sudo systemctl daemon-reload
        sudo rm -f "$SYSTEM_SERVICE_DIR/$SERVICE_NAME.service" "$SYSTEM_SERVICE_DIR/$SERVICE_NAME.timer"
        sudo systemctl reset-failed
    fi
    
    echo -e "${GREEN}✅ Services removed${NC}"
}

# Show journal logs
show_logs() {
    local install_type=$1
    local lines=${2:-20}
    
    echo -e "${CYAN}📋 Last $lines journal entries:${NC}"
    
    if [[ "$install_type" == "user" ]]; then
        journalctl --user -u "$SERVICE_NAME.service" -n "$lines" --no-pager
    else
        sudo journalctl -u "$SERVICE_NAME.service" -n "$lines" --no-pager
    fi
}

# Main function
main() {
    local command="${1:-install}"
    local install_type=$(detect_install_type)
    
    print_banner
    
    case "$command" in
        "install")
            check_dependencies
            create_service_files "$install_type"
            install_service_files "$install_type"
            enable_services "$install_type"
            sleep 2
            test_service "$install_type"
            show_status "$install_type"
            ;;
        "remove")
            remove_services "$install_type"
            ;;
        "status")
            show_status "$install_type"
            ;;
        "logs")
            show_logs "$install_type" "${2:-20}"
            ;;
        "start")
            if [[ "$install_type" == "user" ]]; then
                systemctl --user start "$SERVICE_NAME.service"
            else
                sudo systemctl start "$SERVICE_NAME.service"
            fi
            echo -e "${GREEN}✅ Service started${NC}"
            ;;
        "stop")
            if [[ "$install_type" == "user" ]]; then
                systemctl --user stop "$SERVICE_NAME.service"
            else
                sudo systemctl stop "$SERVICE_NAME.service"
            fi
            echo -e "${GREEN}✅ Service stopped${NC}"
            ;;
        "help")
            echo -e "${BLUE}Usage: $0 [command]${NC}"
            echo "Commands: install, remove, status, logs, start, stop, help"
            ;;
        *)
            echo -e "${RED}❌ Unknown command: $command${NC}"
            echo "Use: $0 help"
            exit 1
            ;;
    esac
}

main "$@"