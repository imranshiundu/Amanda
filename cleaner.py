#!/usr/bin/env python3
"""
🧹 Amanda The Cleaner Bot - Cleaning Engine
The core file operations: sorting, deduplication, archiving, and organization
"""

import os
import shutil
import hashlib
import time
from datetime import datetime, timedelta
from pathlib import Path
import fnmatch
from collections import defaultdict
import zipfile
import json

from utils import log_event, human_size, safe_move, get_file_size


class Cleaner:
    """Main cleaning engine that handles file organization and cleanup"""
    
    def __init__(self, config):
        self.config = config
        self.stats = {
            "files_moved": 0,
            "space_freed": 0,
            "duplicates_removed": 0,
            "archives_created": 0,
            "errors_encountered": 0,
            "warnings": []
        }
        self.supported_categories = {
            "Documents": [".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xls", ".xlsx", 
                         ".ppt", ".pptx", ".csv", ".md", ".tex", ".epub", ".mobi"],
            "Images": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif", ".webp", 
                      ".svg", ".ico", ".heic", ".raw", ".cr2"],
            "Videos": [".mp4", ".avi", ".mov", ".wmv", ".flv", ".mkv", ".webm", ".m4v", 
                      ".mpg", ".mpeg", ".3gp", ".ts", ".mts"],
            "Audio": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a", ".aiff", 
                     ".ape", ".opus", ".mid", ".midi"],
            "Archives": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso", 
                        ".dmg", ".pkg", ".deb", ".rpm"],
            "Programs": [".exe", ".msi", ".app", ".appimage", ".dmg", ".pkg", ".deb", 
                        ".rpm", ".sh", ".bat", ".jar"],
            "Code": [".py", ".js", ".html", ".css", ".java", ".cpp", ".c", ".h", ".php", 
                    ".rb", ".go", ".rs", ".ts", ".json", ".xml", ".yml", ".yaml", ".sql"],
            "Design": [".psd", ".ai", ".sketch", ".fig", ".xd", ".indd", ".ae", ".prproj"],
            "Fonts": [".ttf", ".otf", ".woff", ".woff2", ".eot"],
            "Ebooks": [".epub", ".mobi", ".azw", ".azw3", ".fb2"],
            "Torrents": [".torrent"],
            "Database": [".db", ".sqlite", ".sqlite3", ".mdb", ".accdb"]
        }
        
        # Merge user-defined categories from config
        user_categories = self.config.get("sorting_rules", {})
        for category, extensions in user_categories.items():
            self.supported_categories[category] = extensions
        
        self.initialize_destination_folders()
    
    def initialize_destination_folders(self):
        """Create destination folders if they don't exist"""
        base_dirs = set()
        
        # Get base directories from config
        for folder in self.config.get("folders_to_clean", []):
            base_dirs.add(Path(folder).parent)
        
        # Create category folders in each base directory
        for base_dir in base_dirs:
            for category in self.supported_categories.keys():
                category_dir = base_dir / category
                category_dir.mkdir(exist_ok=True)
            
            # Create special folders
            (base_dir / "Other").mkdir(exist_ok=True)
            (base_dir / "Archives").mkdir(exist_ok=True)
    
    def clean_all(self):
        """
        Main cleaning function - orchestrates all cleaning operations
        Returns: dict with cleaning results
        """
        log_event("🚀 Starting comprehensive cleaning operation")
        
        try:
            # Reset stats
            self.stats = {
                "files_moved": 0,
                "space_freed": 0,
                "duplicates_removed": 0,
                "archives_created": 0,
                "errors_encountered": 0,
                "warnings": []
            }
            
            # Perform cleaning operations in sequence
            folders_to_clean = self.config.get("folders_to_clean", [])
            
            for folder_path in folders_to_clean:
                if not os.path.exists(folder_path):
                    self.stats["warnings"].append(f"Folder not found: {folder_path}")
                    continue
                
                log_event(f"🧹 Cleaning folder: {folder_path}")
                self.clean_folder(folder_path)
            
            # Additional cleanup operations
            if self.config.get("remove_duplicates", True):
                self.remove_duplicates()
            
            if self.config.get("auto_archive_days"):
                self.archive_old_files()
            
            if self.config.get("empty_trash", False):
                self.empty_trash()
            
            # Compile final results
            result = self._compile_results()
            log_event(f"✅ Cleaning completed: {result['files_moved']} files processed")
            
            return result
            
        except Exception as e:
            error_msg = f"Cleaning operation failed: {e}"
            log_event(f"❌ {error_msg}")
            self.stats["errors_encountered"] += 1
            self.stats["warnings"].append(error_msg)
            return self._compile_results()
    
    def clean_folder(self, folder_path):
        """Clean and organize a specific folder"""
        try:
            folder = Path(folder_path)
            
            # Get all files (not directories)
            files = [f for f in folder.iterdir() if f.is_file()]
            
            log_event(f"📁 Processing {len(files)} files in {folder.name}")
            
            for file_path in files:
                try:
                    self.process_file(file_path, folder)
                except Exception as e:
                    self.stats["errors_encountered"] += 1
                    log_event(f"⚠️ Failed to process {file_path.name}: {e}")
                    continue
            
            # Clean empty subdirectories (except category folders)
            self.clean_empty_subdirectories(folder)
            
        except Exception as e:
            self.stats["warnings"].append(f"Failed to clean folder {folder_path}: {e}")
    
    def process_file(self, file_path, source_folder):
        """Process an individual file and move it to appropriate category"""
        # Skip system files and hidden files
        if file_path.name.startswith('.') or file_path.name in ['desktop.ini', '.DS_Store']:
            return
        
        # Skip files that are too new (created in last hour)
        if self.is_file_too_new(file_path):
            log_event(f"⏰ Skipping new file: {file_path.name}")
            return
        
        # Skip files that are currently in use
        if self.is_file_locked(file_path):
            log_event(f"🔒 Skipping locked file: {file_path.name}")
            return
        
        # Determine file category
        category = self.categorize_file(file_path)
        
        if category:
            # Move file to category folder
            destination_dir = source_folder.parent / category
            success = self.move_to_category(file_path, destination_dir, category)
            
            if success:
                self.stats["files_moved"] += 1
                file_size = get_file_size(file_path)
                self.stats["space_freed"] += file_size
        else:
            # File doesn't match any category - move to "Other"
            destination_dir = source_folder.parent / "Other"
            success = self.move_to_category(file_path, destination_dir, "Other")
            
            if success:
                self.stats["files_moved"] += 1
                file_size = get_file_size(file_path)
                self.stats["space_freed"] += file_size
    
    def categorize_file(self, file_path):
        """Determine which category a file belongs to"""
        file_extension = file_path.suffix.lower()
        file_name = file_path.name.lower()
        
        # Check file extension against all categories
        for category, extensions in self.supported_categories.items():
            if file_extension in extensions:
                return category
        
        # Special handling for files without extensions or special names
        if not file_extension:
            return self.categorize_nameless_file(file_path)
        
        # Check for installers and executables by name pattern
        if any(pattern in file_name for pattern in ['install', 'setup', 'uninstall']):
            return "Programs"
        
        return None
    
    def categorize_nameless_file(self, file_path):
        """Categorize files without extensions using file command or content analysis"""
        try:
            # Try to determine file type using magic numbers
            import magic
            file_type = magic.from_file(str(file_path), mime=True)
            
            if file_type.startswith('image/'):
                return "Images"
            elif file_type.startswith('video/'):
                return "Videos"
            elif file_type.startswith('audio/'):
                return "Audio"
            elif file_type.startswith('text/'):
                return "Documents"
            elif 'pdf' in file_type:
                return "Documents"
            elif 'zip' in file_type or 'archive' in file_type:
                return "Archives"
                
        except ImportError:
            # Fallback: use file extension from magic module not available
            pass
        
        return "Other"
    
    def move_to_category(self, file_path, destination_dir, category):
        """Move file to category folder with duplicate handling"""
        try:
            destination_dir.mkdir(exist_ok=True)
            destination_path = destination_dir / file_path.name
            
            # Handle duplicate filenames
            if destination_path.exists():
                destination_path = self.generate_unique_filename(destination_path)
            
            # Use safe_move from utils to handle cross-device moves
            success = safe_move(str(file_path), str(destination_path))
            
            if success:
                log_event(f"📄 Moved {file_path.name} → {category}/")
                return True
            else:
                self.stats["warnings"].append(f"Failed to move {file_path.name}")
                return False
                
        except Exception as e:
            self.stats["warnings"].append(f"Error moving {file_path.name}: {e}")
            return False
    
    def generate_unique_filename(self, file_path):
        """Generate unique filename if destination already exists"""
        counter = 1
        parent = file_path.parent
        stem = file_path.stem
        suffix = file_path.suffix
        
        while file_path.exists():
            new_name = f"{stem}_{counter}{suffix}"
            file_path = parent / new_name
            counter += 1
        
        return file_path
    
    def remove_duplicates(self):
        """Remove duplicate files based on content hash"""
        log_event("🔍 Scanning for duplicate files...")
        
        try:
            for folder in self.config.get("folders_to_clean", []):
                folder_path = Path(folder)
                if not folder_path.exists():
                    continue
                
                # Find all files and their hashes
                file_hashes = defaultdict(list)
                
                for file_path in folder_path.rglob('*'):
                    if file_path.is_file() and not self.should_skip_file(file_path):
                        file_hash = self.get_file_hash(file_path)
                        if file_hash:
                            file_hashes[file_hash].append(file_path)
                
                # Remove duplicates (keep the newest file)
                duplicates_removed = 0
                space_freed = 0
                
                for file_hash, files in file_hashes.items():
                    if len(files) > 1:
                        # Sort by modification time (newest first)
                        files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
                        
                        # Keep the newest, remove others
                        for duplicate in files[1:]:
                            try:
                                file_size = duplicate.stat().st_size
                                duplicate.unlink()
                                duplicates_removed += 1
                                space_freed += file_size
                                log_event(f"🗑️ Removed duplicate: {duplicate.name}")
                            except Exception as e:
                                self.stats["warnings"].append(f"Failed to remove duplicate {duplicate}: {e}")
                
                self.stats["duplicates_removed"] += duplicates_removed
                self.stats["space_freed"] += space_freed
                
                log_event(f"✅ Removed {duplicates_removed} duplicates in {folder_path.name}")
                
        except Exception as e:
            self.stats["warnings"].append(f"Duplicate removal failed: {e}")
    
    def get_file_hash(self, file_path, chunk_size=8192):
        """Calculate MD5 hash of file content"""
        try:
            hasher = hashlib.md5()
            with open(file_path, 'rb') as f:
                while chunk := f.read(chunk_size):
                    hasher.update(chunk)
            return hasher.hexdigest()
        except Exception:
            return None
    
    def archive_old_files(self):
        """Archive files older than specified days"""
        archive_days = self.config.get("auto_archive_days", 30)
        if not archive_days:
            return
        
        log_event(f"📦 Archiving files older than {archive_days} days...")
        
        cutoff_time = time.time() - (archive_days * 24 * 60 * 60)
        archives_created = 0
        
        for folder in self.config.get("folders_to_clean", []):
            folder_path = Path(folder)
            if not folder_path.exists():
                continue
            
            # Find old files
            old_files = []
            for file_path in folder_path.rglob('*'):
                if (file_path.is_file() and 
                    file_path.stat().st_mtime < cutoff_time and
                    not self.should_skip_file(file_path)):
                    old_files.append(file_path)
            
            if old_files:
                # Create archive
                archive_name = f"Archive_{folder_path.name}_{datetime.now().strftime('%Y%m%d')}.zip"
                archive_path = folder_path.parent / "Archives" / archive_name
                archive_path.parent.mkdir(exist_ok=True)
                
                try:
                    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                        for file_path in old_files:
                            # Store file with relative path
                            arcname = file_path.relative_to(folder_path)
                            zipf.write(file_path, arcname)
                    
                    # Remove original files after successful archiving
                    for file_path in old_files:
                        try:
                            file_path.unlink()
                        except Exception as e:
                            self.stats["warnings"].append(f"Failed to remove archived file {file_path}: {e}")
                    
                    archives_created += 1
                    log_event(f"📦 Created archive: {archive_name} with {len(old_files)} files")
                    
                except Exception as e:
                    self.stats["warnings"].append(f"Failed to create archive {archive_name}: {e}")
        
        self.stats["archives_created"] = archives_created
    
    def empty_trash(self):
        """Empty system trash if configured"""
        trash_days = self.config.get("trash_cleanup_days", 14)
        if not trash_days:
            return
        
        log_event("🗑️ Emptying trash...")
        
        try:
            # Linux trash locations
            trash_locations = [
                Path.home() / ".local/share/Trash",
                Path.home() / ".trash"
            ]
            
            for trash_location in trash_locations:
                if trash_location.exists():
                    cutoff_time = time.time() - (trash_days * 24 * 60 * 60)
                    
                    for item in trash_location.rglob('*'):
                        if item.stat().st_mtime < cutoff_time:
                            try:
                                if item.is_file():
                                    item.unlink()
                                else:
                                    shutil.rmtree(item)
                                log_event(f"🗑️ Removed trash item: {item.name}")
                            except Exception as e:
                                self.stats["warnings"].append(f"Failed to remove trash item {item}: {e}")
        
        except Exception as e:
            self.stats["warnings"].append(f"Trash cleanup failed: {e}")
    
    def clean_empty_subdirectories(self, folder):
        """Remove empty subdirectories (except category folders)"""
        try:
            category_folders = set(self.supported_categories.keys()) | {"Other", "Archives"}
            
            for subdir in folder.iterdir():
                if (subdir.is_dir() and 
                    subdir.name not in category_folders and
                    not any(subdir.iterdir())):
                    
                    try:
                        subdir.rmdir()
                        log_event(f"🧹 Removed empty directory: {subdir.name}")
                    except Exception as e:
                        # Directory might not be empty due to hidden files
                        pass
                        
        except Exception as e:
            self.stats["warnings"].append(f"Failed to clean empty directories: {e}")
    
    def is_file_too_new(self, file_path):
        """Check if file was created/modified recently (within last hour)"""
        try:
            file_age = time.time() - file_path.stat().st_mtime
            return file_age < 3600  # 1 hour
        except Exception:
            return False
    
    def is_file_locked(self, file_path):
        """Check if file is currently in use (basic implementation)"""
        try:
            # Try to open the file in append mode
            with open(file_path, 'a') as f:
                pass
            return False
        except IOError:
            return True
    
    def should_skip_file(self, file_path):
        """Check if file should be skipped during processing"""
        skip_patterns = [
            '*.tmp', '*.temp', '*.crdownload', '*.part',
            '~*', '.*', 'desktop.ini', '.DS_Store'
        ]
        
        file_name = file_path.name
        
        # Check against skip patterns
        for pattern in skip_patterns:
            if fnmatch.fnmatch(file_name, pattern):
                return True
        
        # Skip files in category folders
        if file_path.parent.name in self.supported_categories:
            return True
        
        return False
    
    def _compile_results(self):
        """Compile final cleaning results"""
        return {
            "files_moved": self.stats["files_moved"],
            "space_freed": human_size(self.stats["space_freed"]),
            "space_freed_bytes": self.stats["space_freed"],
            "duplicates_removed": self.stats["duplicates_removed"],
            "archives_created": self.stats["archives_created"],
            "errors_encountered": self.stats["errors_encountered"],
            "warnings": self.stats["warnings"],
            "timestamp": datetime.now().isoformat()
        }


# Utility functions for standalone use
def quick_clean(folder_path, config=None):
    """Quick cleaning function for standalone use"""
    if config is None:
        config = {
            "folders_to_clean": [folder_path],
            "sorting_rules": {},
            "remove_duplicates": True,
            "auto_archive_days": 30
        }
    
    cleaner = Cleaner(config)
    return cleaner.clean_all()


if __name__ == "__main__":
    # Test the cleaner
    test_config = {
        "folders_to_clean": [str(Path.home() / "Downloads")],
        "sorting_rules": {},
        "remove_duplicates": True,
        "auto_archive_days": 30,
        "empty_trash": False
    }
    
    cleaner = Cleaner(test_config)
    result = cleaner.clean_all()
    print("🧹 Cleaning Results:")
    print(json.dumps(result, indent=2))