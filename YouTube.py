import os
import sys
import subprocess
import shutil
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton, QTextEdit, QVBoxLayout, QHBoxLayout, QFileDialog, QMessageBox, QComboBox, QCheckBox, QButtonGroup, QTextBrowser
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QIcon, QColor
import webbrowser

# Suppress Qt logging
os.environ["QT_LOGGING_RULES"] = "qt5ct.debug=false;qt5ct.warning=false;qt.qpa.fonts=false"

# Define cookie directory and path
COOKIE_DIR = os.path.join(os.getenv('APPDATA'), 'TOOLDLEDV', 'Cookies')
COOKIE_PATH = os.path.join(COOKIE_DIR, 'youtube.txt')

# Ensure cookie directory exists
if not os.path.exists(COOKIE_DIR):
    os.makedirs(COOKIE_DIR)

class WorkerThread(QThread):
    output_signal = pyqtSignal(str, str)
    stats_signal = pyqtSignal(dict)

    def __init__(self, command):
        super().__init__()
        self.command = command
        self.process = None
        self.total_links = 0
        self.successful = 0
        self.failed = 0
        self.skipped = 0

    def run(self):
        try:
            self.process = subprocess.Popen(
                self.command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            for line in self.process.stdout:
                line = line.strip()
                if "http" in line:
                    self.total_links += 1
                    self.output_signal.emit(line, "info")
                elif "MiB/s" in line or "has already been downloaded" in line:
                    self.successful += 1
                    self.output_signal.emit(line, "success")
                elif "Downloading item" in line:
                    self.output_signal.emit(line, "info")
                elif "ERROR" in line or "Video unavailable" in line or "Private video" in line:
                    self.failed += 1
                    if "HTTP Error 403: Forbidden" in line:
                        self.output_signal.emit("HTTP Error 403: Access denied. Try updating yt-dlp or checking cookies.", "error")
                    else:
                        self.output_signal.emit(line, "error")
                elif "Skipping" in line or "Unable to download" in line:
                    self.skipped += 1
                    self.output_signal.emit(line, "error")
                else:
                    self.output_signal.emit(line, "info")
                self.stats_signal.emit({
                    'total': self.total_links,
                    'success': self.successful,
                    'failed': self.failed,
                    'skipped': self.skipped
                })
            stderr_output = self.process.stderr.read()
            self.process.wait()
            if self.process.returncode == 0:
                self.output_signal.emit("Download completed successfully.", "success")
            else:
                self.output_signal.emit(f"Error occurred. Code: {self.process.returncode}\n{stderr_output}", "error")
                if "HTTP Error 403" in stderr_output:
                    self.output_signal.emit("HTTP Error 403: Access denied. Try updating yt-dlp or checking cookies.", "error")
                self.failed += 1
                self.stats_signal.emit({
                    'total': self.total_links,
                    'success': self.successful,
                    'failed': self.failed,
                    'skipped': self.skipped
                })
        except FileNotFoundError as e:
            self.output_signal.emit(f"Error: FFmpeg or yt-dlp not found. Ensure they are installed and in the same directory or PATH.\n{e}", "error")
            self.failed += 1
        except Exception as e:
            self.output_signal.emit(f"Error occurred: {e}", "error")
            self.failed += 1
        finally:
            self.stats_signal.emit({
                'total': self.total_links,
                'success': self.successful,
                'failed': self.failed,
                'skipped': self.skipped
            })

class YouTubeDownloader(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        self.apply_styles()
        # Clear cookie input field
        self.cookie_input.setText("")
        # Optionally delete existing cookie file
        if os.path.exists(COOKIE_PATH):
            try:
                os.remove(COOKIE_PATH)
            except OSError as e:
                self.output_widget.append(f"Error clearing cookies: {e}")
        # Initialize button states
        self.download_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    def init_ui(self):
        button_width = 150
        button_height = 40

        # Main layout (split into left and right)
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # Left panel for inputs
        left_layout = QVBoxLayout()
        left_layout.setSpacing(15)

        # URL input
        url_layout = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("YouTube Video/Playlist/Short URL")
        self.paste_button = QPushButton("Paste")
        self.paste_button.setObjectName("paste_button")
        self.paste_button.setFixedSize(button_width, button_height)
        self.paste_button.clicked.connect(self.paste_from_clipboard)
        url_layout.addWidget(self.url_input)
        url_layout.addWidget(self.paste_button)

        # Folder input
        folder_layout = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText("Save Directory")
        self.browse_button = QPushButton("Browse")
        self.browse_button.setObjectName("browse_button")
        self.browse_button.setFixedSize(button_width, button_height)
        self.browse_button.clicked.connect(self.browse_folder)
        folder_layout.addWidget(self.folder_input)
        folder_layout.addWidget(self.browse_button)

        # Cookie input
        cookie_layout = QHBoxLayout()
        self.cookie_input = QTextEdit()
        self.cookie_input.setPlaceholderText("Paste cookies or select cookies file")
        self.cookie_browse_button = QPushButton("Browse File")
        self.cookie_browse_button.setObjectName("cookie_browse_button")
        self.cookie_browse_button.setFixedSize(button_width, button_height)
        self.cookie_browse_button.clicked.connect(self.browse_cookie_file)
        cookie_layout.addWidget(self.cookie_input)
        cookie_layout.addWidget(self.cookie_browse_button)

        # Video limit input
        limit_layout = QHBoxLayout()
        self.limit_input = QLineEdit()
        self.limit_input.setPlaceholderText("Video Limit (optional)")
        self.check_button = QPushButton("Check")
        self.check_button.setObjectName("check_button")
        self.check_button.setFixedSize(button_width, button_height)
        self.check_button.clicked.connect(self.check_videos)
        limit_layout.addWidget(self.limit_input)
        limit_layout.addWidget(self.check_button)

        # Format selection
        format_layout = QHBoxLayout()
        format_label = QLabel("Download Format:")
        self.mp4_checkbox = QCheckBox("MP4")
        self.mp3_checkbox = QCheckBox("MP3")
        self.mp4_checkbox.setChecked(True)
        format_layout.addWidget(format_label)
        format_layout.addWidget(self.mp4_checkbox)
        format_layout.addWidget(self.mp3_checkbox)
        format_layout.addStretch()

        self.format_group = QButtonGroup()
        self.format_group.addButton(self.mp4_checkbox)
        self.format_group.addButton(self.mp3_checkbox)
        self.format_group.setExclusive(True)

        # Video quality
        quality_layout = QHBoxLayout()
        quality_label = QLabel("Video Quality:")
        self.quality_selector = QComboBox()
        self.quality_selector.addItems(["720p", "1080p", "1440p", "2160p", "Highest Available"])
        self.quality_selector.setCurrentText("Highest Available")
        quality_layout.addWidget(quality_label)
        quality_layout.addWidget(self.quality_selector)

        # Buttons
        button_layout = QHBoxLayout()
        self.download_button = QPushButton("   Download")
        self.download_button.setIcon(QIcon("IMG/start.png"))
        self.download_button.setObjectName("download_button")
        self.download_button.clicked.connect(self.start_download)
        self.stop_button = QPushButton("   Stop")
        self.stop_button.setIcon(QIcon("IMG/stop.png"))
        self.stop_button.setObjectName("stop_button")
        self.stop_button.clicked.connect(self.stop_download)
        self.contact_button = QPushButton("   Telegram")
        self.contact_button.setIcon(QIcon("IMG/contact.png"))
        self.contact_button.setObjectName("contact_button")
        self.contact_button.clicked.connect(self.open_contact_link)
        button_layout.addWidget(self.download_button)
        button_layout.addWidget(self.stop_button)
        button_layout.addWidget(self.contact_button)

        left_layout.addLayout(url_layout)
        left_layout.addLayout(folder_layout)
        left_layout.addLayout(cookie_layout)
        left_layout.addLayout(limit_layout)
        left_layout.addLayout(format_layout)
        left_layout.addLayout(quality_layout)
        left_layout.addLayout(button_layout)
        left_layout.addStretch()

        # Right panel for output
        right_layout = QVBoxLayout()
        self.output_widget = QTextBrowser()
        self.output_widget.setReadOnly(True)
        self.stats_label = QLabel("Successful: 0 | Failed: 0 | Skipped: 0")
        right_layout.addWidget(self.output_widget)
        right_layout.addWidget(self.stats_label)

        main_layout.addLayout(left_layout, 1)
        main_layout.addLayout(right_layout, 2)
        self.setLayout(main_layout)

    def apply_styles(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #1E1E2E;
                color: #FFFFFF;
                font-family: Arial, sans-serif;
                font-size: 14px;
            }
            QLineEdit, QTextEdit {
                background-color: #2A2A3E;
                color: #00FFFF;
                padding: 8px;
                border: 2px solid #5A5A7A;
                border-radius: 5px;
            }
            QLineEdit:focus, QTextEdit:focus {
                border-color: #FFAA00;
            }
            QComboBox {
                background-color: #2A2A3E;
                color: #00FFFF;
                padding: 8px;
                border: 2px solid #5A5A7A;
                border-radius: 5px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox QAbstractItemView {
                background-color: #2A2A3E;
                color: #00FFFF;
                selection-background-color: #4CAF50;
                selection-color: #FFFFFF;
                border: 2px solid #5A5A7A;
            }
            QPushButton {
                background-color: #4CAF50;
                color: #FFFFFF;
                padding: 10px 20px;
                border: 2px solid #3E8E41;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:disabled {
                background-color: #555555;
                border: 2px solid #3E8E41;
                color: #AAAAAA;
            }
            QPushButton:hover {
                background-color: #45A049;
            }
            QPushButton#paste_button {
                background-color: #00AAFF;
                border: 2px solid #007ACC;
            }
            QPushButton#browse_button, QPushButton#cookie_browse_button {
                background-color: #FFA500;
                border: 2px solid #FF7F00;
            }
            QPushButton#download_button {
                background-color: green;
                border: 2px solid #006400;
            }
            QPushButton#stop_button {
                background-color: red;
                border: 2px solid #CC0000;
            }
            QPushButton#contact_button {
                background-color: blue;
                border: 2px solid #4267B2;
            }
            QPushButton#check_button {
                background-color: #6A5ACD;
                border: 2px solid #483D8B;
            }
            QTextBrowser {
                background-color: #2E2E2E;
                color: #00FF00;
                border: 2px solid #5A5A7A;
                border-radius: 5px;
                padding: 10px;
            }
            QCheckBox {
                color: #00FFFF;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 20px;
                height: 20px;
                background-color: #2A2A3E;
                border: 2px solid #5A5A7A;
                border-radius: 4px;
            }
            QCheckBox::indicator:checked {
                background-color: #4CAF50;
                border: 2px solid #3E8E41;
            }
            QLabel {
                color: #FFD700;
                font-weight: bold;
            }
        """)

    def append_output(self, message, tag):
        colors = {
            "info": QColor("#00FF00"),
            "success": QColor("#00FFFF"),
            "error": QColor("#FF0000")
        }
        color = colors.get(tag, QColor("#FFFFFF"))
        self.output_widget.setTextColor(color)
        self.output_widget.append(message)

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if folder:
            self.folder_input.setText(folder)

    def browse_cookie_file(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Cookies File", "", "Text Files (*.txt);;All Files (*.*)")
        if file:
            try:
                with open(file, 'r', encoding='utf-8') as f:
                    self.cookie_input.setText(f.read())
                # Save to COOKIE_PATH
                with open(COOKIE_PATH, 'w', encoding='utf-8') as f:
                    f.write(self.cookie_input.toPlainText())
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to load cookies: {e}")

    def paste_from_clipboard(self):
        clipboard = QApplication.clipboard()
        self.url_input.setText(clipboard.text())

    def check_videos(self):
        playlist_url = self.url_input.text().strip()
        if not playlist_url:
            QMessageBox.warning(self, "Error", "Please enter a YouTube playlist URL.")
            return

        command = ["library/yt-dlp.exe", "--flat-playlist", "--dump-json", playlist_url]
        if os.path.exists(COOKIE_PATH):
            command.extend(["--cookies", COOKIE_PATH])

        self.output_widget.clear()
        self.append_output("Checking playlist...", "info")
        self.thread = WorkerThread(command)
        self.thread.output_signal.connect(self.append_output)
        self.thread.stats_signal.connect(self.update_stats_label)
        self.thread.finished.connect(lambda: self.append_output("Playlist check completed.", "info"))
        self.thread.start()

    def check_ffmpeg(self):
        try:
            subprocess.run(["library/ffmpeg.exe", "-version"], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            return True
        except FileNotFoundError:
            return False

    def start_download(self):
        playlist_url = self.url_input.text().strip()
        output_folder = self.folder_input.text().strip()
        quality = self.quality_selector.currentText()
        cookies_text = self.cookie_input.toPlainText().strip()

        if not playlist_url:
            QMessageBox.warning(self, "Error", "Please enter a YouTube playlist URL.")
            return

        if not output_folder:
            output_folder = "./downloaded_videos"

        total, used, disk_free = shutil.disk_usage(output_folder)
        if disk_free < 1_000_000_000:  # Less than 1GB free
            QMessageBox.critical(self, "Error", "Insufficient disk space in the output directory.")
            return

        try:
            video_limit = int(self.limit_input.text().strip()) if self.limit_input.text().strip() else None
        except ValueError:
            QMessageBox.warning(self, "Error", "Please enter a valid number for video limit.")
            return

        if not os.path.exists(output_folder):
            os.makedirs(output_folder)

        if not self.check_ffmpeg():
            QMessageBox.critical(self, "Error", "FFmpeg not found. Please ensure library/ffmpeg.exe is in the same directory or in your system PATH.")
            return

        # Save cookies to COOKIE_PATH if provided
        if cookies_text:
            try:
                with open(COOKIE_PATH, 'w', encoding='utf-8') as f:
                    f.write(cookies_text)
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to save cookies: {e}")
                return

        is_mp3 = self.mp3_checkbox.isChecked()
        format_ext = "mp3" if is_mp3 else "mp4"
        output_template = f"{output_folder}/%(playlist_index)s-%(title)s.{format_ext}"
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"

        if is_mp3:
            command = [
                "library/yt-dlp.exe",
                "-o", output_template,
                "-f", "bestaudio[ext=m4a]",
                "--extract-audio",
                "--audio-format", "mp3",
                "--audio-quality", "0",
                "--embed-metadata",
                "--yes-playlist",
                "--ffmpeg-location", "library/ffmpeg.exe",
                "--retries", "10",
                "--sleep-interval", "5",
                "--user-agent", user_agent
            ]
        else:
            quality_map = {
                "720p": "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "1080p": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "1440p": "bestvideo[height<=1440][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "2160p": "bestvideo[height<=2160][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "Highest Available": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
            }
            format_option = quality_map.get(quality, "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best")
            command = [
                "library/yt-dlp.exe",
                "-o", output_template,
                "-f", format_option,
                "--merge-output-format", "mp4",
                "--recode-video", "mp4",
                "--embed-metadata",
                "--yes-playlist",
                "--ffmpeg-location", "library/ffmpeg.exe",
                "--retries", "10",
                "--sleep-interval", "5",
                "--user-agent", user_agent
            ]

        if os.path.exists(COOKIE_PATH):
            command.extend(["--cookies", COOKIE_PATH])

        if video_limit:
            command.append(f"--playlist-end={video_limit}")

        command.append(playlist_url)

        self.output_widget.clear()
        self.append_output(f"Starting download in {format_ext.upper()}{' at ' + quality if not is_mp3 else ''}...", "info")
        if os.path.exists(COOKIE_PATH):
            self.append_output("Using cookies from file", "info")

        # Disable Download button and enable Stop button
        self.download_button.setEnabled(False)
        self.stop_button.setEnabled(True)

        self.thread = WorkerThread(command)
        self.thread.output_signal.connect(self.append_output)
        self.thread.stats_signal.connect(self.update_stats_label)
        self.thread.finished.connect(self.on_download_finished)
        self.thread.start()

    def stop_download(self):
        if hasattr(self, 'thread') and self.thread.isRunning():
            try:
                self.thread.process.terminate()
                self.thread.wait(5000)
                self.append_output("Download stopped.", "error")
                # Re-enable Download button and disable Stop button
                self.download_button.setEnabled(True)
                self.stop_button.setEnabled(False)
            except AttributeError:
                self.append_output("Error stopping download.", "error")
                # Re-enable Download button and disable Stop button
                self.download_button.setEnabled(True)
                self.stop_button.setEnabled(False)
        else:
            self.append_output("No active download to stop.", "error")
            # Ensure buttons are in correct state
            self.download_button.setEnabled(True)
            self.stop_button.setEnabled(False)

    def on_download_finished(self):
        # Re-enable Download button and disable Stop button when download finishes
        self.download_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.append_output("Download process finished.", "info")

    def open_contact_link(self):
        webbrowser.open("https://t.me/PHANG_VIPHATH")

    def update_stats_label(self, stats):
        self.stats_label.setText(f"Successful: {stats['total']-1} | Failed: {stats['failed']} | Skipped: {stats['skipped']}")

# if __name__ == '__main__':
#     app = QApplication(sys.argv)
#     window = YouTubeDownloader()
#     window.setWindowTitle("YouTube Downloader")
#     window.resize(800, 600)
#     window.show()
#     sys.exit(app.exec_())