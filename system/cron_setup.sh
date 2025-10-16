#!/bin/bash

# 🕒 Amanda The Cleaner Bot - Cron Job Setup Script
# Sets up automatic scheduling for Amanda using cron

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AMANDA_DIR="$(dirname "$SCRIPT_DIR")"
CONFIG_FILE="$AMANDA_DIR/config.json"
CRON_LOG="$AMANDA_DIR/logs/cron.log"
CRON_JOB_NAME="amanda_cleaner"
PYTHON_EXECUTABLE="python3"

# Banner
print_banner() {
    echo -e "${PURPLE}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                   🕒 Amanda Cron Setup                       ║"
    echo "║                 Automated Scheduling Setup                   ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# Check if running as root
check_root() {
    if [[ $EUID -eq 0 ]]; then
        echo -e "${YELLOW}⚠️  Warning: Running as root. It's better to run as regular user.${NC}"
        read -p "Continue anyway? (y/N): " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            echo -e "${RED}❌ Setup cancelled.${NC}"
            exit 1
        fi
    fi
}

# Check dependencies
check_dependencies() {
    echo -e "${CYAN}🔍 Checking dependencies...${NC}"
    
    local missing_deps=()
    
    # Check Python
    if ! command -v python3 &> /dev/null; then
        missing_deps+=("python3")
    else
        PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
        echo -e "${GREEN}✅ Python $PYTHON_VERSION found${NC}"
    fi
    
    # Check cron service
    if ! command -v crontab &> /dev/null; then
        missing_deps+=("cron")
    else
        echo -e "${GREEN}✅ Cron daemon available${NC}"
    fi
    
    # Check if Amanda files exist
    if [[ ! -f "$AMANDA_DIR/amanda.py" ]]; then
        echo -e "${RED}❌ Amanda main script not found at $AMANDA_DIR/amanda.py${NC}"
        exit 1
    fi
    
    if [[ ! -f "$CONFIG_FILE" ]]; then
        echo -e "${YELLOW}⚠️  Config file not found. Creating default config...${NC}"
        create_default_config
    fi
    
    if [[ ${#missing_deps[@]} -ne 0 ]]; then
        echo -e "${RED}❌ Missing dependencies: ${missing_deps[*]}${NC}"
        echo "Please install them and run this script again."
        exit 1
    fi
}

# Create default config if missing
create_default_config() {
    cat > "$CONFIG_FILE" << 'EOF'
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
    # Replace $USER with actual username
    sed -i "s/\$USER/$USER/g" "$CONFIG_FILE"
    echo -e "${GREEN}✅ Default config created at $CONFIG_FILE${NC}"
    echo -e "${YELLOW}⚠️  Please edit the config file to add your Telegram credentials.${NC}"
}

# Parse schedule from config
get_schedule_from_config() {
    local schedule_time="20:00"
    local schedule_type="daily"
    
    if [[ -f "$CONFIG_FILE" ]]; then
        # Extract schedule time from config
        local config_time=$(grep -o '"time": *"[^"]*"' "$CONFIG_FILE" | head -1 | cut -d'"' -f4)
        if [[ ! -z "$config_time" ]]; then
            schedule_time="$config_time"
        fi
        
        # Extract schedule type
        local config_type=$(grep -o '"schedule_type": *"[^"]*"' "$CONFIG_FILE" | head -1 | cut -d'"' -f4)
        if [[ ! -z "$config_type" ]]; then
            schedule_type="$config_type"
        fi
    fi
    
    echo "$schedule_time:$schedule_type"
}

# Convert time to cron format
convert_to_cron() {
    local time_str="$1"
    local schedule_type="$2"
    
    # Parse time (format: HH:MM)
    local hour=$(echo "$time_str" | cut -d: -f1)
    local minute=$(echo "$time_str" | cut -d: -f2)
    
    # Remove leading zeros for cron
    hour=$((10#$hour))
    minute=$((10#$minute))
    
    case "$schedule_type" in
        "daily")
            echo "$minute $hour * * *"
            ;;
        "weekly")
            # Default to Sunday
            echo "$minute $hour * * 0"
            ;;
        "interval")
            local interval="${3:-6}"
            if [[ $interval -eq 1 ]]; then
                echo "$minute * * * *"
            elif [[ $interval -eq 6 ]]; then
                echo "$minute */6 * * *"
            elif [[ $interval -eq 12 ]]; then
                echo "$minute */12 * * *"
            else
                echo "$minute $hour * * *"  # Fallback to daily
            fi
            ;;
        *)
            echo "$minute $hour * * *"  # Default to daily
            ;;
    esac
}

# Create the cron job entry
create_cron_job() {
    local schedule_info=$(get_schedule_from_config)
    local schedule_time=$(echo "$schedule_info" | cut -d: -f1)
    local schedule_type=$(echo "$schedule_info" | cut -d: -f2)
    
    local cron_schedule=$(convert_to_cron "$schedule_time" "$schedule_type")
    
    # Create log directory
    mkdir -p "$(dirname "$CRON_LOG")"
    
    # Create the cron command
    local cron_command="cd $AMANDA_DIR && $PYTHON_EXECUTABLE amanda.py >> $CRON_LOG 2>&1"
    
    # Add environment variables for better Python environment
    local full_cron_command="PATH=/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin && $cron_command"
    
    echo "$cron_schedule $full_cron_command # $CRON_JOB_NAME"
}

# Check if cron job already exists
cron_job_exists() {
    crontab -l 2>/dev/null | grep -q "$CRON_JOB_NAME"
}

# Add cron job
add_cron_job() {
    echo -e "${CYAN}📅 Adding Amanda to crontab...${NC}"
    
    local new_job=$(create_cron_job)
    
    # Get current crontab
    local current_crontab=$(crontab -l 2>/dev/null || true)
    
    # Remove existing Amanda job if it exists
    local updated_crontab=$(echo "$current_crontab" | grep -v "$CRON_JOB_NAME" || true)
    
    # Add new job
    updated_crontab=$(echo -e "$updated_crontab\n$new_job\n")
    
    # Install new crontab
    echo "$updated_crontab" | crontab -
    
    if [[ $? -eq 0 ]]; then
        echo -e "${GREEN}✅ Cron job added successfully!${NC}"
        echo -e "${BLUE}📋 Job details:${NC}"
        echo -e "   Schedule: $new_job"
        echo -e "   Log file: $CRON_LOG"
    else
        echo -e "${RED}❌ Failed to add cron job${NC}"
        exit 1
    fi
}

# Remove cron job
remove_cron_job() {
    echo -e "${YELLOW}🗑️  Removing Amanda cron job...${NC}"
    
    local current_crontab=$(crontab -l 2>/dev/null || true)
    local updated_crontab=$(echo "$current_crontab" | grep -v "$CRON_JOB_NAME" || true)
    
    echo "$updated_crontab" | crontab -
    
    if [[ $? -eq 0 ]]; then
        echo -e "${GREEN}✅ Cron job removed successfully!${NC}"
    else
        echo -e "${RED}❌ Failed to remove cron job${NC}"
        exit 1
    fi
}

# Test the cron job
test_cron_job() {
    echo -e "${CYAN}🧪 Testing Amanda execution...${NC}"
    
    # Create test log entry
    echo "=== Amanda Cron Test - $(date) ===" >> "$CRON_LOG"
    
    # Run Amanda in dry-run mode if supported
    if cd "$AMANDA_DIR" && $PYTHON_EXECUTABLE amanda.py --help 2>/dev/null | grep -q "dry-run"; then
        $PYTHON_EXECUTABLE amanda.py --dry-run >> "$CRON_LOG" 2>&1
    else
        $PYTHON_EXECUTABLE amanda.py --status >> "$CRON_LOG" 2>&1
    fi
    
    local exit_code=$?
    
    if [[ $exit_code -eq 0 ]]; then
        echo -e "${GREEN}✅ Test execution successful!${NC}"
        echo -e "${BLUE}📋 Check log file: $CRON_LOG${NC}"
    else
        echo -e "${RED}❌ Test execution failed with exit code $exit_code${NC}"
        echo -e "${YELLOW}⚠️  Check $CRON_LOG for details${NC}"
    fi
}

# Show current cron status
show_status() {
    echo -e "${CYAN}📊 Current Cron Status:${NC}"
    
    if cron_job_exists; then
        echo -e "${GREEN}✅ Amanda cron job is installed${NC}"
        echo -e "${BLUE}📋 Current job:${NC}"
        crontab -l | grep "$CRON_JOB_NAME"
    else
        echo -e "${YELLOW}⚠️  Amanda cron job is not installed${NC}"
    fi
    
    # Show log file info
    if [[ -f "$CRON_LOG" ]]; then
        local log_size=$(du -h "$CRON_LOG" | cut -f1)
        local log_entries=$(grep -c "Amanda" "$CRON_LOG" 2>/dev/null || echo "0")
        echo -e "${BLUE}📋 Log file: $CRON_LOG ($log_size, $log_entries entries)${NC}"
    fi
}

# Setup log rotation
setup_log_rotation() {
    echo -e "${CYAN}📁 Setting up log rotation...${NC}"
    
    local logrotate_config="/etc/logrotate.d/amanda"
    
    if [[ ! -w "/etc/logrotate.d/" ]]; then
        echo -e "${YELLOW}⚠️  Cannot setup system log rotation (need root). Using manual rotation.${NC}"
        return
    fi
    
    sudo tee "$logrotate_config" > /dev/null << EOF
$CRON_LOG {
    daily
    missingok
    rotate 7
    compress
    delaycompress
    notifempty
    create 644 $(whoami) $(whoami)
}
EOF

    if [[ $? -eq 0 ]]; then
        echo -e "${GREEN}✅ Log rotation configured at $logrotate_config${NC}"
    else
        echo -e "${YELLOW}⚠️  Failed to setup system log rotation${NC}"
    fi
}

# Show usage information
show_usage() {
    echo -e "${BLUE}Usage: $0 [command]${NC}"
    echo
    echo "Commands:"
    echo "  install     - Install Amanda cron job (default)"
    echo "  remove      - Remove Amanda cron job"
    echo "  status      - Show current cron status"
    echo "  test        - Test Amanda execution"
    echo "  help        - Show this help message"
    echo
    echo "Examples:"
    echo "  $0 install    # Install cron job"
    echo "  $0 status     # Check status"
    echo "  $0 test       # Test execution"
}

# Main function
main() {
    local command="${1:-install}"
    
    print_banner
    
    case "$command" in
        "install"|"setup")
            check_root
            check_dependencies
            if cron_job_exists; then
                echo -e "${YELLOW}⚠️  Amanda cron job already exists. Updating...${NC}"
                remove_cron_job
            fi
            add_cron_job
            setup_log_rotation
            test_cron_job
            show_status
            ;;
        "remove"|"uninstall")
            if cron_job_exists; then
                remove_cron_job
            else
                echo -e "${YELLOW}⚠️  Amanda cron job not found${NC}"
            fi
            ;;
        "status")
            show_status
            ;;
        "test")
            check_dependencies
            test_cron_job
            ;;
        "help"|"-h"|"--help")
            show_usage
            ;;
        *)
            echo -e "${RED}❌ Unknown command: $command${NC}"
            show_usage
            exit 1
            ;;
    esac
    
    echo
    echo -e "${GREEN}✨ Amanda cron setup completed!${NC}"
}

# Run main function with all arguments
main "$@"