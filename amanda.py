#!/usr/bin/env python3
"""
🧠 Amanda The Cleaner Bot - Main Controller
The brain that coordinates all cleaning operations and system management
"""

import os
import sys
import json
import time
import logging
import argparse
from datetime import datetime, timedelta
from pathlib import Path

# Add the project root to Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from cleaner import Cleaner
    from telegram_bot import TelegramBot
    from utils import (
        check_wifi, get_free_space, get_battery, 
        log_event, human_size, pretty_time, is_low_battery,
        should_skip_cleaning, get_system_uptime
    )
except ImportError as e:
    print(f"❌ Import error: {e}")
    print("Please ensure all required modules are available")
    sys.exit(1)


class Amanda:
    """Main controller class for Amanda The Cleaner Bot"""
    
    def __init__(self, config_path="config.json"):
        self.config_path = config_path
        self.config = None
        self.cleaner = None
        self.telegram_bot = None
        self.is_interactive = False
        self.start_time = datetime.now()
        
        # Initialize components
        self._load_config()
        self._setup_logging()
        self._initialize_components()
        
    def _load_config(self):
        """Load configuration from JSON file"""
        try:
            with open(self.config_path, 'r') as f:
                self.config = json.load(f)
            log_event("✅ Configuration loaded successfully")
        except FileNotFoundError:
            print(f"❌ Config file not found: {self.config_path}")
            sys.exit(1)
        except json.JSONDecodeError as e:
            print(f"❌ Invalid JSON in config file: {e}")
            sys.exit(1)
    
    def _setup_logging(self):
        """Setup logging configuration"""
        logs_dir = Path("logs")
        logs_dir.mkdir(exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(logs_dir / "amanda.log"),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger("Amanda")
    
    def _initialize_components(self):
        """Initialize cleaner and telegram bot components"""
        try:
            self.cleaner = Cleaner(self.config)
            log_event("✅ Cleaner engine initialized")
        except Exception as e:
            log_event(f"❌ Failed to initialize cleaner: {e}")
            raise
        
        # Initialize Telegram bot only if token is available and valid
        if (self.config.get("telegram_token") and 
            self.config.get("telegram_token") != "YOUR_BOT_TOKEN"):
            try:
                self.telegram_bot = TelegramBot(self.config)
                log_event("✅ Telegram bot initialized")
            except Exception as e:
                log_event(f"⚠️ Telegram bot initialization failed: {e}")
                self.telegram_bot = None
        else:
            log_event("ℹ️ Telegram token not configured, running in offline mode")
            self.telegram_bot = None
    
    def check_system_conditions(self):
        """
        Check if system conditions are suitable for cleaning
        Returns: (bool_suitable, str_reason)
        """
        # Check battery level if on battery power
        battery_info = get_battery()
        if battery_info and is_low_battery(battery_info):
            return False, f"Low battery: {battery_info['percentage']}%"
        
        # Check if we should skip cleaning (night mode, recent cleanup, etc.)
        skip_reason = should_skip_cleaning(self.config)
        if skip_reason:
            return False, skip_reason
        
        # Check disk space availability
        for folder in self.config.get("folders_to_clean", []):
            free_space = get_free_space(folder)
            if free_space and free_space < 100 * 1024 * 1024:  # Less than 100MB free
                return False, f"Low disk space in {folder}"
        
        return True, "System conditions optimal"
    
    def perform_cleaning(self, force=False):
        """
        Perform the main cleaning operation
        Returns: dict with cleaning results
        """
        log_event("🧹 Starting cleaning operation...")
        
        # Check system conditions unless forced
        if not force:
            suitable, reason = self.check_system_conditions()
            if not suitable:
                result = {
                    "success": False,
                    "reason": reason,
                    "files_moved": 0,
                    "space_freed": "0 B",
                    "duplicates_removed": 0,
                    "warnings": [reason]
                }
                log_event(f"⏸️ Cleaning skipped: {reason}")
                return result
        
        try:
            # Perform the actual cleaning
            cleaning_result = self.cleaner.clean_all()
            
            # Add timestamp and additional info
            cleaning_result["timestamp"] = datetime.now().isoformat()
            cleaning_result["success"] = True
            cleaning_result["duration"] = str(datetime.now() - self.start_time)
            
            log_event(f"✅ Cleaning completed: {cleaning_result['files_moved']} files moved, "
                     f"{cleaning_result['space_freed']} freed")
            
            return cleaning_result
            
        except Exception as e:
            error_result = {
                "success": False,
                "error": str(e),
                "files_moved": 0,
                "space_freed": "0 B",
                "duplicates_removed": 0,
                "warnings": [f"Cleaning failed: {e}"]
            }
            log_event(f"❌ Cleaning failed: {e}")
            return error_result
    
    def send_notification(self, cleaning_result):
        """Send notification via Telegram if available"""
        if (self.telegram_bot and 
            self.config.get("notify_telegram", True) and 
            check_wifi()):
            
            try:
                if cleaning_result["success"]:
                    message = self._format_success_message(cleaning_result)
                else:
                    message = self._format_error_message(cleaning_result)
                
                self.telegram_bot.send_message(message)
                log_event("📱 Notification sent via Telegram")
                
            except Exception as e:
                log_event(f"⚠️ Failed to send Telegram notification: {e}")
    
    def _format_success_message(self, result):
        """Format success message with personality"""
        files_moved = result["files_moved"]
        space_freed = result["space_freed"]
        
        messages = [
            f"✨ All done, Sir! Your files are looking gorgeous again!",
            f"🧹 Mission accomplished! Cleaned {files_moved} files and freed {space_freed}",
            f"💫 Your digital space is sparkling! {files_moved} files organized, {space_freed} reclaimed",
            f"🏆 Cleanup complete! {files_moved} files sorted, {space_freed} space freed. I deserve some tea ☕"
        ]
        
        # Add special messages for different scenarios
        if files_moved == 0:
            messages.append("🌿 Already tidy! Everything was perfectly in place.")
        elif files_moved > 50:
            messages.append(f"🚀 Massive cleanup! {files_moved} files organized, {space_freed} freed! Your system is breathing better now.")
        
        import random
        base_message = random.choice(messages)
        
        # Add system info
        battery = get_battery()
        if battery:
            base_message += f"\n🔋 Battery: {battery['percentage']}%"
        
        uptime = get_system_uptime()
        if uptime:
            base_message += f"\n⏰ System uptime: {uptime}"
        
        return base_message
    
    def _format_error_message(self, result):
        """Format error message"""
        reason = result.get("reason", result.get("error", "Unknown error"))
        return f"⚠️ Cleaning paused: {reason}\nI'll try again later!"
    
    def get_system_status(self):
        """Get comprehensive system status"""
        status = {
            "timestamp": datetime.now().isoformat(),
            "uptime": get_system_uptime(),
            "battery": get_battery(),
            "wifi_connected": check_wifi(),
            "free_space": {},
            "telegram_connected": self.telegram_bot is not None
        }
        
        # Get free space for each monitored folder
        for folder in self.config.get("folders_to_clean", []):
            space_bytes = get_free_space(folder)
            if space_bytes:
                status["free_space"][folder] = human_size(space_bytes)
        
        return status
    
    def run_automatic_mode(self):
        """Run in automatic mode (called by cron/systemd)"""
        log_event("🤖 Amanda starting automatic cleaning cycle")
        
        # Perform cleaning
        result = self.perform_cleaning()
        
        # Send notification if enabled
        self.send_notification(result)
        
        # Log completion
        log_event(f"✅ Automatic cycle completed in {result.get('duration', 'unknown')}")
        
        return result
    
    def run_interactive_mode(self):
        """Run in interactive mode for Telegram commands"""
        self.is_interactive = True
        log_event("💬 Amanda starting in interactive mode")
        
        if not self.telegram_bot:
            log_event("❌ Cannot start interactive mode: Telegram bot not configured")
            return
        
        try:
            # Send startup message
            startup_msg = "👋 Amanda here! I'm online and ready for commands.\n"
            status = self.get_system_status()
            startup_msg += f"⏰ System uptime: {status['uptime']}\n"
            if status['battery']:
                startup_msg += f"🔋 Battery: {status['battery']['percentage']}%"
            
            self.telegram_bot.send_message(startup_msg)
            
            # Start polling for commands
            self.telegram_bot.start_polling(self)
            log_event("🔄 Started polling for Telegram commands")
            
        except KeyboardInterrupt:
            log_event("⏹️ Interactive mode stopped by user")
        except Exception as e:
            log_event(f"❌ Interactive mode failed: {e}")
    
    def handle_telegram_command(self, command, chat_id):
        """Handle incoming Telegram commands"""
        log_event(f"📱 Received command: {command}")
        
        if command == "/hello":
            return "Hello! 👋 I'm Amanda, your personal cleaning assistant. Ready to organize your digital life!"
        
        elif command == "/status":
            status = self.get_system_status()
            response = "📊 **System Status**\n"
            response += f"• ⏰ Uptime: {status['uptime']}\n"
            response += f"• 🌐 WiFi: {'Connected' if status['wifi_connected'] else 'Disconnected'}\n"
            
            if status['battery']:
                battery_icon = "🔋" if status['battery']['ac_connected'] else "⚡"
                response += f"• {battery_icon} Battery: {status['battery']['percentage']}%\n"
            
            response += "• 💾 Free space:\n"
            for folder, space in status['free_space'].items():
                folder_name = os.path.basename(folder)
                response += f"  - {folder_name}: {space}\n"
            
            return response
        
        elif command == "/clean":
            result = self.perform_cleaning(force=True)
            if result["success"]:
                return self._format_success_message(result)
            else:
                return self._format_error_message(result)
        
        elif command == "/logs":
            # This would send the log file - implementation in telegram_bot.py
            return "📜 Sending latest logs..."
        
        elif command == "/stop":
            return "🛑 Stop command received. Use /start to enable me again later."
        
        else:
            return "❓ Unknown command. Available commands: /hello, /status, /clean, /logs, /stop"


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description="Amanda The Cleaner Bot")
    parser.add_argument("--interactive", "-i", action="store_true",
                       help="Run in interactive mode for Telegram commands")
    parser.add_argument("--config", "-c", default="config.json",
                       help="Path to config file (default: config.json)")
    parser.add_argument("--force", "-f", action="store_true",
                       help="Force cleaning regardless of system conditions")
    parser.add_argument("--status", "-s", action="store_true",
                       help="Show system status and exit")
    
    args = parser.parse_args()
    
    try:
        # Initialize Amanda
        amanda = Amanda(args.config)
        
        if args.status:
            status = amanda.get_system_status()
            print("📊 System Status:")
            print(f"  Uptime: {status['uptime']}")
            print(f"  WiFi: {'Connected' if status['wifi_connected'] else 'Disconnected'}")
            if status['battery']:
                print(f"  Battery: {status['battery']['percentage']}%")
            for folder, space in status['free_space'].items():
                print(f"  {folder}: {space} free")
            return
        
        if args.interactive:
            amanda.run_interactive_mode()
        else:
            if args.force:
                result = amanda.perform_cleaning(force=True)
            else:
                result = amanda.run_automatic_mode()
            
            # Print result for command line
            if result["success"]:
                print(f"✅ Success: {result['files_moved']} files moved, {result['space_freed']} freed")
            else:
                print(f"❌ Failed: {result.get('reason', result.get('error', 'Unknown error'))}")
    
    except KeyboardInterrupt:
        log_event("⏹️ Amanda stopped by user")
        print("\n👋 Amanda is shutting down...")
    except Exception as e:
        log_event(f"💥 Fatal error: {e}")
        print(f"💥 Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()