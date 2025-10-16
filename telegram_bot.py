#!/usr/bin/env python3
"""
💬 Amanda The Cleaner Bot - Telegram Integration
Handles all Telegram communication: notifications, commands, and personality
"""

import os
import json
import logging
import requests
import threading
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Callable
import time
import random

# Import telegram components properly
try:
    from telegram import Update
    from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
    TELEGRAM_AVAILABLE = True
except ImportError as e:
    print(f"⚠️ Telegram imports not available: {e}")
    TELEGRAM_AVAILABLE = False
    # Create dummy classes for type hints when telegram is not available
    class Update:
        pass
    class ContextTypes:
        class DEFAULT_TYPE:
            pass

from utils import log_event, check_wifi, get_system_uptime, get_battery, human_size


class TelegramBot:
    """Telegram bot handler for Amanda's communications and commands"""
    
    def __init__(self, config):
        self.config = config
        self.token = config.get("telegram_token")
        self.chat_id = config.get("chat_id")
        self.application = None
        self.is_running = False
        self.polling_thread = None
        self.amanda_instance = None
        
        # Check if telegram is available
        if not TELEGRAM_AVAILABLE:
            log_event("❌ python-telegram-bot not available. Telegram features disabled.", "error")
            return
        
        # Personality settings
        self.personality = {
            "name": "Amanda",
            "greetings": [
                "Hello! 👋 I'm Amanda, your personal cleaning assistant!",
                "Hi there! 🧹 Amanda here, ready to organize your digital life!",
                "Greetings! ✨ Amanda at your service!",
                "Hey! 🤖 Amanda reporting for duty!"
            ],
            "cleanup_messages": {
                "success": [
                    "✨ All done! Your files are looking gorgeous again!",
                    "🧹 Mission accomplished! Your digital space is sparkling clean!",
                    "💫 Cleanup complete! Everything is perfectly organized now!",
                    "🏆 Success! Your files are tidy and your space is freed up!",
                    "🎯 All cleaned up! Your system is breathing better now!"
                ],
                "large_cleanup": [
                    "🚀 Massive cleanup completed! Your system was in serious need of organization!",
                    "💥 Wow! That was a big one! Your files are now perfectly sorted!",
                    "🎊 Incredible cleanup! Your digital space has been transformed!"
                ],
                "small_cleanup": [
                    "🌿 Already tidy! Just a light touch-up was needed.",
                    "🍃 Light cleaning done! Everything was mostly in order.",
                    "💎 Maintenance complete! Your files were already well-organized."
                ],
                "error": [
                    "⚠️ Oops! I encountered a small issue during cleaning.",
                    "🔧 Hmm, something didn't go as planned with the cleanup.",
                    "❌ Sorry! I ran into a problem while organizing your files."
                ]
            },
            "status_responses": [
                "Here's your system status! 📊",
                "Current system overview: 🖥️",
                "System status report: 📈",
                "Let me check how things are running... 🔍"
            ],
            "quips": [
                "I live to serve! 💫",
                "Cleaning is my passion! 🧹",
                "Another day, another tidy system! 🌟",
                "Keeping your digital life organized! 📁",
                "Your files deserve the best care! 💎"
            ]
        }
        
        # User-specific data storage
        self.user_data_file = Path("system") / "telegram_users.json"
        self.user_data = self._load_user_data()
        
        # Rate limiting
        self.last_command_time = {}
        self.command_cooldown = 2  # seconds
        
        self._validate_config()
    
    def _validate_config(self):
        """Validate Telegram configuration"""
        if not self.token or self.token == "YOUR_BOT_TOKEN":
            raise ValueError("Telegram token not configured")
        
        if not self.chat_id:
            raise ValueError("Telegram chat ID not configured")
        
        if not TELEGRAM_AVAILABLE:
            raise ValueError("python-telegram-bot library not available")
    
    def _load_user_data(self) -> Dict:
        """Load user data from storage"""
        try:
            self.user_data_file.parent.mkdir(exist_ok=True)
            if self.user_data_file.exists():
                with open(self.user_data_file, 'r') as f:
                    return json.load(f)
        except Exception as e:
            log_event(f"Failed to load user data: {e}", "warning")
        
        return {}
    
    def _save_user_data(self):
        """Save user data to storage"""
        try:
            with open(self.user_data_file, 'w') as f:
                json.dump(self.user_data, f, indent=2)
        except Exception as e:
            log_event(f"Failed to save user data: {e}", "warning")
    
    def _get_user_name(self, user_id: str) -> str:
        """Get or create user name from user data"""
        if str(user_id) not in self.user_data:
            self.user_data[str(user_id)] = {
                "first_seen": datetime.now().isoformat(),
                "command_count": 0,
                "name": "Sir"  # Default respectful address
            }
            self._save_user_data()
        
        return self.user_data[str(user_id)].get("name", "Sir")
    
    def _update_user_stats(self, user_id: str):
        """Update user command statistics"""
        user_id_str = str(user_id)
        if user_id_str not in self.user_data:
            self.user_data[user_id_str] = {
                "first_seen": datetime.now().isoformat(),
                "command_count": 0,
                "name": "Sir"
            }
        
        self.user_data[user_id_str]["command_count"] = self.user_data[user_id_str].get("command_count", 0) + 1
        self.user_data[user_id_str]["last_seen"] = datetime.now().isoformat()
        self._save_user_data()
    
    def _check_rate_limit(self, user_id: str) -> bool:
        """Check if user is rate limited"""
        current_time = time.time()
        last_time = self.last_command_time.get(user_id, 0)
        
        if current_time - last_time < self.command_cooldown:
            return False
        
        self.last_command_time[user_id] = current_time
        return True
    
    async def send_message_async(self, message: str, parse_mode: str = "Markdown") -> bool:
        """
        Send message to Telegram chat (async version)
        Returns: bool indicating success
        """
        if not check_wifi():
            log_event("📡 No WiFi connection, cannot send Telegram message", "warning")
            return False
        
        try:
            if self.application and self.application.bot:
                await self.application.bot.send_message(
                    chat_id=self.chat_id,
                    text=message,
                    parse_mode=parse_mode
                )
                log_event("📱 Telegram message sent successfully")
                return True
            else:
                log_event("📱 Telegram bot not initialized", "error")
                return False
                
        except Exception as e:
            log_event(f"📱 Telegram send failed: {e}", "error")
            return False
    
    def send_message(self, message: str, parse_mode: str = "Markdown") -> bool:
        """
        Send message to Telegram chat (sync wrapper for async)
        Returns: bool indicating success
        """
        if not check_wifi():
            log_event("📡 No WiFi connection, cannot send Telegram message", "warning")
            return False
        
        try:
            # For synchronous calls, we'll use the requests method as fallback
            base_url = f"https://api.telegram.org/bot{self.token}"
            payload = {
                "chat_id": self.chat_id,
                "text": message,
                "parse_mode": parse_mode
            }
            
            response = requests.post(
                f"{base_url}/sendMessage",
                json=payload,
                timeout=10
            )
            
            if response.status_code == 200:
                log_event("📱 Telegram message sent successfully")
                return True
            else:
                log_event(f"📱 Telegram API error: {response.text}", "error")
                return False
                
        except Exception as e:
            log_event(f"📱 Telegram send failed: {e}", "error")
            return False
    
    def send_cleanup_report(self, cleaning_result: Dict):
        """Send cleaning report with personality"""
        if not cleaning_result.get("success", False):
            error_message = random.choice(self.personality["cleanup_messages"]["error"])
            message = f"{error_message}\n\n"
            message += f"**Error**: {cleaning_result.get('error', 'Unknown error')}"
            self.send_message(message)
            return
        
        files_moved = cleaning_result.get("files_moved", 0)
        space_freed = cleaning_result.get("space_freed", "0 B")
        
        # Choose appropriate message based on cleanup size
        if files_moved == 0:
            message = random.choice(self.personality["cleanup_messages"]["small_cleanup"])
        elif files_moved > 50:
            message = random.choice(self.personality["cleanup_messages"]["large_cleanup"])
        else:
            message = random.choice(self.personality["cleanup_messages"]["success"])
        
        # Add cleanup details
        message += f"\n\n**Cleaning Results:**\n"
        message += f"• 📄 Files organized: `{files_moved}`\n"
        message += f"• 💾 Space freed: `{space_freed}`\n"
        
        if cleaning_result.get("duplicates_removed", 0) > 0:
            message += f"• 🗑️ Duplicates removed: `{cleaning_result['duplicates_removed']}`\n"
        
        if cleaning_result.get("archives_created", 0) > 0:
            message += f"• 📦 Archives created: `{cleaning_result['archives_created']}`\n"
        
        # Add system info
        battery = get_battery()
        if battery:
            battery_icon = "🔌" if battery["ac_connected"] else "🔋"
            message += f"• {battery_icon} Battery: `{battery['percentage']}%`\n"
        
        # Add random quip
        message += f"\n_{random.choice(self.personality['quips'])}_"
        
        self.send_message(message)
    
    async def send_system_status_async(self, user_id: str):
        """Send comprehensive system status (async version)"""
        user_name = self._get_user_name(user_id)
        status_message = random.choice(self.personality["status_responses"])
        status_message += f"\n\n**System Overview for {user_name}:**\n"
        
        # Basic system info
        uptime = get_system_uptime()
        status_message += f"• ⏰ Uptime: `{uptime}`\n"
        status_message += f"• 🌐 WiFi: `{'Connected ✅' if check_wifi() else 'Disconnected ❌'}`\n"
        
        # Battery info
        battery = get_battery()
        if battery:
            battery_status = "Charging 🔌" if battery["charging"] else "Discharging 🔋"
            status_message += f"• {battery_status} Battery: `{battery['percentage']}%`\n"
        
        # Disk space for monitored folders
        from utils import get_free_space
        folders = self.config.get("folders_to_clean", [])
        if folders:
            status_message += "\n**📁 Folder Status:**\n"
            for folder in folders[:5]:  # Limit to first 5 folders
                free_bytes = get_free_space(folder)
                if free_bytes:
                    free_space = human_size(free_bytes)
                    folder_name = Path(folder).name
                    status_message += f"• {folder_name}: `{free_space} free`\n"
        
        # Add Amanda's operational status
        if self.amanda_instance:
            status_message += f"\n**🤖 Amanda Status:**\n"
            status_message += f"• Mode: `{'Interactive 💬' if self.amanda_instance.is_interactive else 'Automatic 🤖'}`\n"
            status_message += f"• Last start: `{self.amanda_instance.start_time.strftime('%Y-%m-%d %H:%M')}`\n"
        
        # User stats
        user_stats = self.user_data.get(str(user_id), {})
        command_count = user_stats.get("command_count", 0)
        status_message += f"\n**📊 Your Stats:**\n"
        status_message += f"• Commands processed: `{command_count}`\n"
        
        if "first_seen" in user_stats:
            first_seen = datetime.fromisoformat(user_stats["first_seen"])
            days_known = (datetime.now() - first_seen).days
            status_message += f"• Days with Amanda: `{days_known}`\n"
        
        status_message += f"\n_Ready to serve! {random.choice(self.personality['quips'])}_"
        
        await self.send_message_async(status_message)
    
    def send_system_status(self, user_id: str):
        """Send comprehensive system status (sync version)"""
        user_name = self._get_user_name(user_id)
        status_message = random.choice(self.personality["status_responses"])
        status_message += f"\n\n**System Overview for {user_name}:**\n"
        
        # Basic system info
        uptime = get_system_uptime()
        status_message += f"• ⏰ Uptime: `{uptime}`\n"
        status_message += f"• 🌐 WiFi: `{'Connected ✅' if check_wifi() else 'Disconnected ❌'}`\n"
        
        # Battery info
        battery = get_battery()
        if battery:
            battery_status = "Charging 🔌" if battery["charging"] else "Discharging 🔋"
            status_message += f"• {battery_status} Battery: `{battery['percentage']}%`\n"
        
        # Disk space for monitored folders
        from utils import get_free_space
        folders = self.config.get("folders_to_clean", [])
        if folders:
            status_message += "\n**📁 Folder Status:**\n"
            for folder in folders[:5]:  # Limit to first 5 folders
                free_bytes = get_free_space(folder)
                if free_bytes:
                    free_space = human_size(free_bytes)
                    folder_name = Path(folder).name
                    status_message += f"• {folder_name}: `{free_space} free`\n"
        
        # Add Amanda's operational status
        if self.amanda_instance:
            status_message += f"\n**🤖 Amanda Status:**\n"
            status_message += f"• Mode: `{'Interactive 💬' if self.amanda_instance.is_interactive else 'Automatic 🤖'}`\n"
            status_message += f"• Last start: `{self.amanda_instance.start_time.strftime('%Y-%m-%d %H:%M')}`\n"
        
        # User stats
        user_stats = self.user_data.get(str(user_id), {})
        command_count = user_stats.get("command_count", 0)
        status_message += f"\n**📊 Your Stats:**\n"
        status_message += f"• Commands processed: `{command_count}`\n"
        
        if "first_seen" in user_stats:
            first_seen = datetime.fromisoformat(user_stats["first_seen"])
            days_known = (datetime.now() - first_seen).days
            status_message += f"• Days with Amanda: `{days_known}`\n"
        
        status_message += f"\n_Ready to serve! {random.choice(self.personality['quips'])}_"
        
        self.send_message(status_message)
    
    async def send_logs_async(self, user_id: str, lines: int = 50):
        """Send recent log entries (async version)"""
        try:
            log_file = Path("logs/amanda.log")
            if not log_file.exists():
                await self.send_message_async("📜 No logs found yet. I need to run a cleanup first!")
                return
            
            with open(log_file, 'r') as f:
                all_lines = f.readlines()
            
            # Get last N lines
            recent_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines
            log_content = "".join(recent_lines)
            
            # Telegram message limit is 4096 characters
            if len(log_content) > 4000:
                log_content = "...\n" + log_content[-4000:]
            
            message = f"📜 **Last {len(recent_lines)} log entries:**\n```\n{log_content}\n```"
            await self.send_message_async(message)
            
        except Exception as e:
            error_msg = f"❌ Failed to read logs: {str(e)}"
            await self.send_message_async(error_msg)
            log_event(f"Failed to send logs: {e}", "error")
    
    def send_logs(self, user_id: str, lines: int = 50):
        """Send recent log entries (sync version)"""
        try:
            log_file = Path("logs/amanda.log")
            if not log_file.exists():
                self.send_message("📜 No logs found yet. I need to run a cleanup first!")
                return
            
            with open(log_file, 'r') as f:
                all_lines = f.readlines()
            
            # Get last N lines
            recent_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines
            log_content = "".join(recent_lines)
            
            # Telegram message limit is 4096 characters
            if len(log_content) > 4000:
                log_content = "...\n" + log_content[-4000:]
            
            message = f"📜 **Last {len(recent_lines)} log entries:**\n```\n{log_content}\n```"
            self.send_message(message)
            
        except Exception as e:
            error_msg = f"❌ Failed to read logs: {str(e)}"
            self.send_message(error_msg)
            log_event(f"Failed to send logs: {e}", "error")
    
    async def send_hello_async(self, user_id: str):
        """Send greeting message (async version)"""
        user_name = self._get_user_name(user_id)
        greeting = random.choice(self.personality["greetings"])
        
        message = f"{greeting}\n\n"
        message += f"**Welcome back, {user_name}!** 🤗\n\n"
        message += "**I can help you with:**\n"
        message += "• `/hello` - Greet Amanda\n"
        message += "• `/status` - System status\n"
        message += "• `/clean` - Run cleanup now\n"
        message += "• `/logs` - Show recent logs\n"
        message += "• `/stop` - Stop interactive mode\n\n"
        message += "_Just send a command and I'll get to work!_ 🧹"
        
        await self.send_message_async(message)
    
    def send_hello(self, user_id: str):
        """Send greeting message (sync version)"""
        user_name = self._get_user_name(user_id)
        greeting = random.choice(self.personality["greetings"])
        
        message = f"{greeting}\n\n"
        message += f"**Welcome back, {user_name}!** 🤗\n\n"
        message += "**I can help you with:**\n"
        message += "• `/hello` - Greet Amanda\n"
        message += "• `/status` - System status\n"
        message += "• `/clean` - Run cleanup now\n"
        message += "• `/logs` - Show recent logs\n"
        message += "• `/stop` - Stop interactive mode\n\n"
        message += "_Just send a command and I'll get to work!_ 🧹"
        
        self.send_message(message)
    
    # Command handlers
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command"""
        user_id = update.effective_user.id
        self._update_user_stats(user_id)
        await self.send_hello_async(user_id)
    
    async def hello_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /hello command"""
        user_id = update.effective_user.id
        self._update_user_stats(user_id)
        await self.send_hello_async(user_id)
    
    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /status command"""
        user_id = update.effective_user.id
        if not self._check_rate_limit(user_id):
            await update.message.reply_text("⏳ Please wait a moment between commands!")
            return
        self._update_user_stats(user_id)
        await self.send_system_status_async(user_id)
    
    async def clean_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /clean command"""
        user_id = update.effective_user.id
        if not self._check_rate_limit(user_id):
            await update.message.reply_text("⏳ Please wait a moment between commands!")
            return
        self._update_user_stats(user_id)
        
        await update.message.reply_text("🧹 Starting cleanup operation... This may take a moment!")
        if self.amanda_instance:
            result = self.amanda_instance.perform_cleaning(force=True)
            # Use sync version for cleanup report since it's called from main thread
            self.send_cleanup_report(result)
        else:
            await update.message.reply_text("❌ Cannot perform cleanup - Amanda not initialized")
    
    async def logs_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /logs command"""
        user_id = update.effective_user.id
        if not self._check_rate_limit(user_id):
            await update.message.reply_text("⏳ Please wait a moment between commands!")
            return
        self._update_user_stats(user_id)
        
        await update.message.reply_text("📜 Gathering latest logs...")
        await self.send_logs_async(user_id)
    
    async def stop_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /stop command"""
        user_id = update.effective_user.id
        self._update_user_stats(user_id)
        await update.message.reply_text("🛑 Stopping interactive mode. Use cron/systemd for automatic cleaning.")
        self.is_running = False
        if self.application:
            await self.application.stop()
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle non-command messages"""
        user_id = update.effective_user.id
        self._update_user_stats(user_id)
        
        responses = [
            "I'm here to help with commands! Try /hello to get started. 🧹",
            "I respond to commands like /clean and /status. Need help? 💫",
            "Hello! Send /hello to see what I can do for you! ✨"
        ]
        await update.message.reply_text(random.choice(responses))
    
    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle errors in telegram bot"""
        log_event(f"Telegram bot error: {context.error}", "error")
    
    async def _run_async_polling(self):
        """Run the async polling loop"""
        try:
            # Create application
            self.application = Application.builder().token(self.token).build()
            
            # Add handlers
            self.application.add_handler(CommandHandler("start", self.start_command))
            self.application.add_handler(CommandHandler("hello", self.hello_command))
            self.application.add_handler(CommandHandler("status", self.status_command))
            self.application.add_handler(CommandHandler("clean", self.clean_command))
            self.application.add_handler(CommandHandler("logs", self.logs_command))
            self.application.add_handler(CommandHandler("stop", self.stop_command))
            self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
            
            # Add error handler
            self.application.add_error_handler(self.error_handler)
            
            # Start polling
            self.is_running = True
            log_event("🔍 Starting Telegram polling...")
            await self.application.run_polling()
            
        except Exception as e:
            log_event(f"❌ Telegram polling failed: {e}", "error")
    
    def start_polling(self, amanda_instance=None):
        """
        Start polling for Telegram messages using python-telegram-bot v20.3
        """
        if not TELEGRAM_AVAILABLE:
            log_event("❌ Cannot start polling: python-telegram-bot not available", "error")
            return
            
        self.amanda_instance = amanda_instance
        
        try:
            # Run the async polling in the current event loop
            asyncio.run(self._run_async_polling())
        except KeyboardInterrupt:
            log_event("⏹️ Telegram polling stopped by user")
        except Exception as e:
            log_event(f"❌ Telegram polling failed: {e}", "error")
    
    def start_polling_in_thread(self, amanda_instance=None):
        """Start polling in a separate thread"""
        if not TELEGRAM_AVAILABLE:
            log_event("❌ Cannot start polling: python-telegram-bot not available", "error")
            return
            
        self.amanda_instance = amanda_instance
        
        if self.polling_thread and self.polling_thread.is_alive():
            log_event("⚠️ Telegram polling already running")
            return
        
        def run_in_thread():
            asyncio.run(self._run_async_polling())
        
        self.polling_thread = threading.Thread(
            target=run_in_thread,
            daemon=True
        )
        self.polling_thread.start()
        log_event("🧵 Telegram polling started in background thread")
    
    def stop_polling(self):
        """Stop polling for messages"""
        self.is_running = False
        if self.application:
            # We need to run this in an async context
            try:
                asyncio.create_task(self.application.stop())
            except:
                pass
        log_event("🛑 Stopping Telegram polling...")
    
    def send_alert(self, alert_type: str, message: str):
        """Send alert message for system events"""
        icons = {
            "error": "🚨",
            "warning": "⚠️", 
            "info": "ℹ️",
            "success": "✅",
            "cleanup": "🧹"
        }
        
        icon = icons.get(alert_type, "📢")
        formatted_message = f"{icon} **{alert_type.upper()}**\n{message}"
        self.send_message(formatted_message)
    
    def broadcast_maintenance(self, message: str):
        """Broadcast maintenance or important messages"""
        broadcast_msg = f"📣 **Announcement**\n{message}"
        self.send_message(broadcast_msg)


# Utility function for quick testing
def test_telegram_bot(token: str, chat_id: str):
    """Test Telegram bot functionality"""
    config = {
        "telegram_token": token,
        "chat_id": chat_id,
        "folders_to_clean": ["/tmp/test"]
    }
    
    try:
        bot = TelegramBot(config)
        bot.send_message("🧪 **Test Message**\nTelegram bot is working correctly! ✅")
        print("✅ Telegram test successful!")
        return True
    except Exception as e:
        print(f"❌ Telegram test failed: {e}")
        return False


if __name__ == "__main__":
    # Test the Telegram bot
    import sys
    
    if len(sys.argv) == 3:
        token = sys.argv[1]
        chat_id = sys.argv[2]
        test_telegram_bot(token, chat_id)
    else:
        print("Usage: python telegram_bot.py <token> <chat_id>")
        print("Or import and use in your main application.")