#!/usr/bin/env python3
"""
🧰 Amanda The Cleaner Bot - Utility Functions
System utilities, helpers, and common functions used across the application
"""

import os
import sys
import time
import json
import shutil
import psutil
import logging
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
import socket
import platform
from typing import Dict, List, Optional, Union
import re

# Setup logging
def setup_logging():
    """Setup basic logging configuration"""
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(logs_dir / "amanda.log"),
            logging.StreamHandler(sys.stdout)
        ]
    )

def log_event(message: str, level: str = "info"):
    """
    Log events with different severity levels
    """
    logger = logging.getLogger("Amanda")
    
    level_methods = {
        "debug": logger.debug,
        "info": logger.info,
        "warning": logger.warning,
        "error": logger.error,
        "critical": logger.critical
    }
    
    log_method = level_methods.get(level.lower(), logger.info)
    log_method(message)

# System Information Functions
def check_wifi() -> bool:
    """
    Check if system is connected to WiFi/Internet
    Returns: bool indicating connectivity
    """
    try:
        # Method 1: Check if we can resolve Google DNS
        socket.create_connection(("8.8.8.8", 53), timeout=3)
        return True
    except OSError:
        pass
    
    try:
        # Method 2: Check if we can resolve a common domain
        socket.create_connection(("google.com", 80), timeout=3)
        return True
    except OSError:
        pass
    
    try:
        # Method 3: Check network interfaces
        interfaces = psutil.net_if_stats()
        for interface_name, interface_stats in interfaces.items():
            if interface_stats.isup and interface_name.startswith(('wlan', 'wlp', 'en')):
                return True
    except Exception:
        pass
    
    return False

def get_system_uptime() -> str:
    """
    Get system uptime in human readable format
    Returns: str like "2 days, 3 hours, 15 minutes"
    """
    try:
        with open('/proc/uptime', 'r') as f:
            uptime_seconds = float(f.readline().split()[0])
        
        return pretty_time(uptime_seconds)
    except:
        try:
            # Fallback for non-Linux systems
            boot_time = datetime.fromtimestamp(psutil.boot_time())
            uptime = datetime.now() - boot_time
            return pretty_time(uptime.total_seconds())
        except:
            return "Unknown"

def get_battery() -> Optional[Dict]:
    """
    Get battery information
    Returns: dict with battery status or None if not available
    """
    try:
        if platform.system() == "Linux":
            return _get_battery_linux()
        elif platform.system() == "Darwin":  # macOS
            return _get_battery_macos()
        elif platform.system() == "Windows":
            return _get_battery_windows()
        else:
            return None
    except Exception as e:
        log_event(f"Battery check failed: {e}", "debug")
        return None

def _get_battery_linux() -> Optional[Dict]:
    """Get battery info on Linux systems"""
    try:
        battery_path = Path("/sys/class/power_supply/")
        batteries = list(battery_path.glob("BAT*"))
        
        if not batteries:
            return None
        
        battery = batteries[0]  # Use first battery
        
        def read_battery_file(filename):
            try:
                return (battery / filename).read_text().strip()
            except:
                return "Unknown"
        
        capacity = read_battery_file("capacity")
        status = read_battery_file("status")
        
        # Convert to integers if possible
        try:
            capacity = int(capacity)
        except:
            capacity = 100  # Assume full if unknown
        
        return {
            "percentage": capacity,
            "status": status,
            "ac_connected": status == "Charging" or status == "Full",
            "charging": status == "Charging"
        }
    except Exception as e:
        log_event(f"Linux battery check failed: {e}", "debug")
        return None

def _get_battery_macos() -> Optional[Dict]:
    """Get battery info on macOS"""
    try:
        result = subprocess.run([
            "pmset", "-g", "batt"
        ], capture_output=True, text=True, timeout=5)
        
        if result.returncode != 0:
            return None
        
        output = result.stdout
        lines = output.split('\n')
        
        for line in lines:
            if 'InternalBattery' in line:
                # Example: " -InternalBattery-0 (id=1234567)	100%; charged; 0:00 present: true"
                match = re.search(r'(\d+)%;\s*([^;]+);', line)
                if match:
                    percentage = int(match.group(1))
                    status = match.group(2).strip().lower()
                    
                    return {
                        "percentage": percentage,
                        "status": status,
                        "ac_connected": "ac power" in line.lower() or "charged" in status,
                        "charging": "charging" in status or "discharging" not in status
                    }
        return None
    except Exception as e:
        log_event(f"macOS battery check failed: {e}", "debug")
        return None

def _get_battery_windows() -> Optional[Dict]:
    """Get battery info on Windows"""
    try:
        import ctypes
        from ctypes import wintypes
        
        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", wintypes.BYTE),
                ("BatteryFlag", wintypes.BYTE),
                ("BatteryLifePercent", wintypes.BYTE),
                ("Reserved1", wintypes.BYTE),
                ("BatteryLifeTime", wintypes.DWORD),
                ("BatteryFullLifeTime", wintypes.DWORD),
            ]
        
        GetSystemPowerStatus = ctypes.windll.kernel32.GetSystemPowerStatus
        GetSystemPowerStatus.argtypes = [ctypes.POINTER(SYSTEM_POWER_STATUS)]
        GetSystemPowerStatus.restype = wintypes.BOOL
        
        status = SYSTEM_POWER_STATUS()
        if not GetSystemPowerStatus(ctypes.pointer(status)):
            return None
        
        percentage = status.BatteryLifePercent
        if percentage == 255:  # Unknown or no battery
            return None
        
        ac_connected = status.ACLineStatus == 1
        charging = status.BatteryFlag == 8  # Battery charging
        
        return {
            "percentage": percentage,
            "status": "Charging" if charging else "Discharging",
            "ac_connected": ac_connected,
            "charging": charging
        }
    except Exception as e:
        log_event(f"Windows battery check failed: {e}", "debug")
        return None

def is_low_battery(battery_info: Dict, threshold: int = 20) -> bool:
    """
    Check if battery level is below threshold and not charging
    """
    if not battery_info:
        return False
    
    return (battery_info["percentage"] < threshold and 
            not battery_info["ac_connected"])

def get_free_space(path: str) -> Optional[int]:
    """
    Get free disk space in bytes for a given path
    Returns: int (bytes) or None if failed
    """
    try:
        stat = shutil.disk_usage(path)
        return stat.free
    except Exception as e:
        log_event(f"Failed to get free space for {path}: {e}", "warning")
        return None

def get_file_size(file_path: Union[str, Path]) -> int:
    """
    Get file size in bytes
    """
    try:
        return Path(file_path).stat().st_size
    except:
        return 0

# File Operations
def safe_move(source: str, destination: str) -> bool:
    """
    Safely move a file, handling cross-device moves
    Returns: bool indicating success
    """
    try:
        shutil.move(source, destination)
        return True
    except OSError as e:
        # Cross-device move error, use copy+delete
        if e.errno == 18:  # EXDEV - cross-device link
            try:
                shutil.copy2(source, destination)
                os.remove(source)
                return True
            except Exception as copy_error:
                log_event(f"Cross-device move failed: {copy_error}", "error")
                return False
        else:
            log_event(f"Move failed: {e}", "error")
            return False
    except Exception as e:
        log_event(f"Move failed: {e}", "error")
        return False

def safe_delete(file_path: Union[str, Path]) -> bool:
    """
    Safely delete a file with error handling
    """
    try:
        path = Path(file_path)
        if path.exists():
            if path.is_file():
                path.unlink()
            else:
                shutil.rmtree(path)
            return True
        return False
    except Exception as e:
        log_event(f"Delete failed for {file_path}: {e}", "error")
        return False

def create_backup(file_path: Union[str, Path], backup_dir: str = "backups") -> bool:
    """
    Create a backup of a file
    """
    try:
        source = Path(file_path)
        if not source.exists():
            return False
        
        backup_path = Path(backup_dir) / f"{source.name}.backup"
        backup_path.parent.mkdir(exist_ok=True)
        
        shutil.copy2(source, backup_path)
        return True
    except Exception as e:
        log_event(f"Backup failed for {file_path}: {e}", "error")
        return False

# Time and Formatting Utilities
def pretty_time(seconds: float) -> str:
    """
    Convert seconds to human readable time format
    """
    if seconds < 60:
        return f"{int(seconds)} seconds"
    
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    
    parts = []
    if days > 0:
        parts.append(f"{int(days)} day{'s' if days != 1 else ''}")
    if hours > 0:
        parts.append(f"{int(hours)} hour{'s' if hours != 1 else ''}")
    if minutes > 0 and days == 0:  # Only show minutes if less than a day
        parts.append(f"{int(minutes)} minute{'s' if minutes != 1 else ''}")
    
    return ", ".join(parts) if parts else "0 seconds"

def human_size(size_bytes: int) -> str:
    """
    Convert bytes to human readable format
    """
    if size_bytes == 0:
        return "0 B"
    
    size_names = ["B", "KB", "MB", "GB", "TB", "PB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    
    return f"{size_bytes:.1f} {size_names[i]}"

def format_timestamp(timestamp: Union[float, str, datetime]) -> str:
    """
    Format timestamp to readable string
    """
    if isinstance(timestamp, (int, float)):
        dt = datetime.fromtimestamp(timestamp)
    elif isinstance(timestamp, str):
        try:
            dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        except:
            return str(timestamp)
    elif isinstance(timestamp, datetime):
        dt = timestamp
    else:
        return str(timestamp)
    
    return dt.strftime("%Y-%m-%d %H:%M:%S")

# Configuration and State Management
def load_config(config_path: str = "config.json") -> Dict:
    """
    Load configuration from JSON file
    """
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
        log_event(f"Configuration loaded from {config_path}")
        return config
    except FileNotFoundError:
        log_event(f"Config file not found: {config_path}", "error")
        raise
    except json.JSONDecodeError as e:
        log_event(f"Invalid JSON in config file: {e}", "error")
        raise

def save_config(config: Dict, config_path: str = "config.json") -> bool:
    """
    Save configuration to JSON file
    """
    try:
        with open(config_path, 'w') as f:
            json.dump(config, f, indent=2)
        log_event(f"Configuration saved to {config_path}")
        return True
    except Exception as e:
        log_event(f"Failed to save config: {e}", "error")
        return False

def get_last_cleanup_time(log_path: str = "logs/amanda.log") -> Optional[datetime]:
    """
    Get timestamp of last successful cleanup from logs
    """
    try:
        log_file = Path(log_path)
        if not log_file.exists():
            return None
        
        with open(log_file, 'r') as f:
            lines = f.readlines()
        
        # Look for last successful cleanup
        for line in reversed(lines):
            if "Cleaning completed" in line or "Automatic cycle completed" in line:
                # Extract timestamp from log line
                timestamp_str = line.split(' - ')[0]
                try:
                    return datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S,%f")
                except:
                    pass
        
        return None
    except Exception as e:
        log_event(f"Failed to read last cleanup time: {e}", "debug")
        return None

# System Condition Checks
def should_skip_cleaning(config: Dict) -> Optional[str]:
    """
    Check if cleaning should be skipped based on various conditions
    Returns: None if should proceed, or reason string if should skip
    """
    # Check night mode
    if config.get("night_mode", False):
        current_hour = datetime.now().hour
        if 22 <= current_hour or current_hour < 6:  # 10 PM to 6 AM
            return "Night mode active"
    
    # Check if cleanup was done recently (within last 6 hours)
    last_cleanup = get_last_cleanup_time()
    if last_cleanup:
        time_since_last_cleanup = datetime.now() - last_cleanup
        if time_since_last_cleanup < timedelta(hours=6):
            return f"Last cleanup was {pretty_time(time_since_last_cleanup.total_seconds())} ago"
    
    # Check system load
    try:
        load_avg = os.getloadavg()
        if load_avg[0] > 4.0:  # High system load
            return f"High system load: {load_avg[0]:.2f}"
    except:
        pass
    
    # Check if user is active (simple check)
    try:
        # Check if any user processes are consuming significant CPU
        for proc in psutil.process_iter(['username', 'cpu_percent']):
            if proc.info['username'] != 'root' and proc.info['cpu_percent'] > 10:
                return "User activity detected"
    except:
        pass
    
    return None  # No reason to skip

# Network Utilities
def get_local_ip() -> str:
    """
    Get local IP address
    """
    try:
        # Connect to Google DNS to determine local IP
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except:
        return "127.0.0.1"

def get_public_ip() -> Optional[str]:
    """
    Get public IP address
    """
    try:
        import requests
        response = requests.get('https://api.ipify.org', timeout=5)
        return response.text
    except:
        return None

# System Resource Monitoring
def get_system_resources() -> Dict:
    """
    Get comprehensive system resource information
    """
    try:
        # CPU usage
        cpu_percent = psutil.cpu_percent(interval=0.1)
        
        # Memory usage
        memory = psutil.virtual_memory()
        
        # Disk usage for relevant partitions
        disk_usage = {}
        for partition in psutil.disk_partitions():
            try:
                usage = psutil.disk_usage(partition.mountpoint)
                disk_usage[partition.mountpoint] = {
                    "total": human_size(usage.total),
                    "used": human_size(usage.used),
                    "free": human_size(usage.free),
                    "percent": usage.percent
                }
            except:
                continue
        
        # Network I/O
        net_io = psutil.net_io_counters()
        
        return {
            "cpu_percent": cpu_percent,
            "memory": {
                "total": human_size(memory.total),
                "available": human_size(memory.available),
                "used": human_size(memory.used),
                "percent": memory.percent
            },
            "disk_usage": disk_usage,
            "network": {
                "bytes_sent": human_size(net_io.bytes_sent),
                "bytes_recv": human_size(net_io.bytes_recv)
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        log_event(f"Failed to get system resources: {e}", "warning")
        return {}

# Validation Functions
def validate_config(config: Dict) -> List[str]:
    """
    Validate configuration and return list of errors
    """
    errors = []
    
    # Check required fields
    required_fields = ["folders_to_clean", "sorting_rules"]
    for field in required_fields:
        if field not in config:
            errors.append(f"Missing required field: {field}")
    
    # Check folders exist
    for folder in config.get("folders_to_clean", []):
        if not os.path.exists(folder):
            errors.append(f"Folder does not exist: {folder}")
    
    # Validate Telegram config if enabled
    if config.get("notify_telegram", False):
        token = config.get("telegram_token")
        chat_id = config.get("chat_id")
        
        if not token or token == "YOUR_BOT_TOKEN":
            errors.append("Telegram token not configured")
        if not chat_id:
            errors.append("Telegram chat ID not configured")
    
    return errors

def is_safe_path(path: str) -> bool:
    """
    Check if path is safe to operate on (not system critical)
    """
    dangerous_paths = [
        "/", "/bin", "/etc", "/lib", "/opt", "/sbin", 
        "/sys", "/usr", "/var", "/boot", "/root"
    ]
    
    abs_path = os.path.abspath(path)
    
    # Don't allow operations on system directories
    for dangerous in dangerous_paths:
        if abs_path.startswith(dangerous):
            return False
    
    # Don't allow operations on home directory itself
    home_dir = str(Path.home())
    if abs_path == home_dir:
        return False
    
    return True

# Emergency Functions
def emergency_stop():
    """
    Emergency stop function - clean up and exit
    """
    log_event("🛑 EMERGENCY STOP INITIATED")
    print("\n🛑 Emergency stop initiated!")
    print("Cleaning up...")
    sys.exit(1)

def create_health_report() -> Dict:
    """
    Create a comprehensive health report
    """
    return {
        "system": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "uptime": get_system_uptime(),
            "timestamp": datetime.now().isoformat()
        },
        "resources": get_system_resources(),
        "connectivity": {
            "wifi": check_wifi(),
            "local_ip": get_local_ip(),
            "public_ip": get_public_ip()
        },
        "battery": get_battery(),
        "last_cleanup": get_last_cleanup_time()
    }

# Initialize logging when module is imported
setup_logging()

if __name__ == "__main__":
    # Test utilities
    print("🧰 Amanda Utilities Test")
    print(f"WiFi Connected: {check_wifi()}")
    print(f"System Uptime: {get_system_uptime()}")
    print(f"Battery: {get_battery()}")
    print(f"Free space in home: {human_size(get_free_space(str(Path.home())))}")
    
    health = create_health_report()
    print("\n📊 Health Report:")
    print(json.dumps(health, indent=2))