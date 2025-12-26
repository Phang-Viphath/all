import os
import sys
import subprocess
import shutil
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton, QTextEdit, QVBoxLayout, QHBoxLayout, QFileDialog, QMessageBox, QComboBox, QCheckBox, QGridLayout
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QIcon, QColor
import webbrowser

# Suppress Qt logging for font warnings and other unnecessary output
os.environ["QT_LOGGING_RULES"] = "qt5ct.debug=false;qt5ct.warning=false;qt.qpa.fonts=false"

class WorkerThread(QThread):
    output_signal = pyqtSignal(str, str)
    stats_signal = pyqtSignal(dict)

    def __init__(self, command):
        super().__init__()
        self.command = command
        self.process = None
        self.total_links = -1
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
            self.output_signal.emit(f"Error: {e}", "error")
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

    def init_ui(self):
        button_width = 150
        button_height = 40

        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(20, 20, 20, 20)
        self.layout.setSpacing(15)

        # Create a grid layout for input sections
        input_grid = QGridLayout()
        input_grid.setSpacing(10)
        input_grid.setColumnStretch(0, 1)  # Input fields take more space
        input_grid.setColumnStretch(1, 0)  # Buttons take fixed space

        # URL input (Row 0)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("YouTube Video/Playlist/Short URL")
        self.paste_button = QPushButton("Paste")
        self.paste_button.setObjectName("paste_button")
        self.paste_button.setFixedSize(button_width, button_height)
        self.paste_button.clicked.connect(self.paste_from_clipboard)
        input_grid.addWidget(self.url_input, 0, 0)
        input_grid.addWidget(self.paste_button, 0, 1, alignment=Qt.AlignRight)

        # Folder input (Row 1)
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText("Save Directory")
        self.browse_button = QPushButton("Browse")
        self.browse_button.setObjectName("browse_button")
        self.browse_button.setFixedSize(button_width, button_height)
        self.browse_button.clicked.connect(self.browse_folder)
        input_grid.addWidget(self.folder_input, 1, 0)
        input_grid.addWidget(self.browse_button, 1, 1, alignment=Qt.AlignRight)

        # Video limit input (Row 2)
        self.limit_input = QLineEdit()
        self.limit_input.setPlaceholderText("Video Limit (optional)")
        self.check_button = QPushButton("Check")
        self.check_button.setObjectName("check_button")
        self.check_button.setFixedSize(button_width, button_height)
        self.check_button.clicked.connect(self.check_videos)
        input_grid.addWidget(self.limit_input, 2, 0)
        input_grid.addWidget(self.check_button, 2, 1, alignment=Qt.AlignRight)

        # Option row (Row 3)
        option_label = QLabel("Option:")
        option_label.setStyleSheet("color: #FFD700; font-weight: bold; font-size: 14px;")
        option_widget = QWidget()
        option_layout = QHBoxLayout()
        option_layout.setSpacing(10)
        self.mp4_checkbox = QCheckBox("MP4")
        self.mp4_checkbox.setStyleSheet("color: #00FFFF; font-size: 14px;")
        self.mp4_checkbox.setChecked(True)  # Default to MP4
        self.mp3_checkbox = QCheckBox("MP3")
        self.mp3_checkbox.setStyleSheet("color: #00FFFF; font-size: 14px;")
        self.quality_selector = QComboBox()
        self.quality_selector.addItems(["720p", "1080p", "1440p", "3840p", "Highest Available"])
        self.quality_selector.setCurrentText("Highest Available")
        self.quality_selector.setToolTip("Select the desired video quality")
        self.quality_selector.setFixedWidth(150)  # Compact dropdown
        option_layout.addWidget(self.mp4_checkbox)
        option_layout.addWidget(self.mp3_checkbox)
        option_layout.addWidget(self.quality_selector)
        option_layout.addStretch()
        option_widget.setLayout(option_layout)
        input_grid.addWidget(option_label, 3, 0, alignment=Qt.AlignLeft | Qt.AlignVCenter)
        input_grid.addWidget(option_widget, 3, 1, alignment=Qt.AlignLeft)

        # Ensure only one checkbox is checked at a time
        self.mp4_checkbox.stateChanged.connect(self.toggle_checkboxes)
        self.mp3_checkbox.stateChanged.connect(self.toggle_checkboxes)

        # Output widget
        self.output_widget = QTextEdit()
        self.output_widget.setReadOnly(True)

        # Stats label
        self.stats_label = QLabel("Link Successful: 0 | Failed: 0 | Skipped: 0")
        self.stats_label.setStyleSheet("color: #FFD700; font-weight: bold; font-size: 16px; background-color: transparent;")

        # Button layout
        button_layout = QHBoxLayout()
        self.download_button = QPushButton("   Download")
        self.download_button.setIcon(QIcon("IMG/start.png"))
        self.download_button.setObjectName("download_button")
        self.download_button.clicked.connect(self.start_download)
        self.stop_button = QPushButton("   Stop Download")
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

        # Add all to main layout
        self.layout.addLayout(input_grid)
        self.layout.addWidget(self.output_widget)
        self.layout.addWidget(self.stats_label)
        self.layout.addLayout(button_layout)

        self.setLayout(self.layout)

    def apply_styles(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #1E1E2E;
                color: #FFFFFF;
                font-family: Arial, sans-serif;
                font-size: 14px;
            }
            QLineEdit {
                background-color: #2A2A3E;
                color: #00FFFF;
                padding: 8px;
                border: 2px solid #5A5A7A;
                border-radius: 5px;
            }
            QLineEdit:focus {
                border-color: #FFAA00;
            }
            QComboBox {
                background-color: #2A2A3E;
                color: #00FFFF;
                padding: 8px;
                border: 2px solid #5A5A7A;
                border-radius: 5px;
                font-size: 14px;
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
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45A049;
            }
            QPushButton#paste_button {
                background-color: #00AAFF;
                border: 2px solid #007ACC;
            }
            QPushButton#browse_button {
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
            QTextEdit {
                background-color: #2E2E2E;
                color: #00FF00;
                border: 2px solid #5A5A7A;
                border-radius: 5px;
                font-size: 13px;
                padding: 10px;
            }
            QCheckBox {
                color: #00FFFF;
                font-size: 14px;
            }
            QCheckBox::indicator {
                width: 20px;
                height: 20px;
                border: 2px solid #5A5A7A;
                border-radius: 3px;
                background-color: #2A2A3E;
            }
            QCheckBox::indicator:checked {
                background-color: #4CAF50;
                border: 2px solid #3E8E41;
            }
        """)

    def toggle_checkboxes(self, state):
        # Ensure only one checkbox is checked at a time
        sender = self.sender()
        if state:
            if sender == self.mp4_checkbox:
                self.mp3_checkbox.setChecked(False)
            elif sender == self.mp3_checkbox:
                self.mp4_checkbox.setChecked(False)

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

    def paste_from_clipboard(self):
        clipboard = QApplication.clipboard()
        self.url_input.setText(clipboard.text())

    def check_videos(self):
        playlist_url = self.url_input.text().strip()
        if not playlist_url:
            QMessageBox.warning(self, "Error", "Please enter a YouTube playlist URL.")
            return
        command = ["library/yt-dlp.exe", "--flat-playlist", "--dump-json", playlist_url]
        self.output_widget.clear()
        self.append_output("Checking playlist...", "info")
        self.thread = WorkerThread(command)
        self.thread.output_signal.connect(self.append_output)
        self.thread.stats_signal.connect(self.update_stats_label)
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

        if not playlist_url:
            QMessageBox.warning(self, "Error", "Please enter a YouTube playlist URL.")
            return

        if not output_folder:
            output_folder = "./downloaded_videos"

        # Check available disk space
        total, used, free = shutil.disk_usage(output_folder)
        if free < 1_000_000_000:  # Less than 1GB free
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

        # Determine output format based on checkbox selection
        if self.mp3_checkbox.isChecked():
            output_format = "mp3"
            format_option = "bestaudio[ext=m4a]/bestaudio"
            output_template = f"{output_folder}/%(playlist_index)s-%(title)s.%(ext)s"
            extra_args = ["--extract-audio", "--audio-format", "mp3"]
        else:  # Default to MP4 if no checkbox or MP4 is checked
            output_format = "mp4"
            quality_map = {
                "720p": "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]",
                "1080p": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]",
                "1440p": "bestvideo[height<=1440][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]",
                "3840p": "bestvideo[height<=2160][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]",
                "Highest Available": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]"
            }
            if quality not in quality_map:
                QMessageBox.warning(self, "Error", f"Invalid quality selected: {quality}")
                return
            format_option = quality_map[quality]
            output_template = f"{output_folder}/%(playlist_index)s-%(title)s.mp4"
            extra_args = ["--merge-output-format", "mp4", "--recode-video", "mp4", "--embed-metadata"]

        command = [
            "library/yt-dlp.exe",
            "-o", output_template,
            "-f", format_option,
            "--ffmpeg-location", "library/ffmpeg.exe",
            "--retries", "5",
            "--sleep-interval", "3",
            "--yes-playlist"
        ] + extra_args

        if video_limit:
            command.append(f"--playlist-end={video_limit}")

        command.append(playlist_url)

        self.output_widget.clear()
        self.append_output(f"Starting download in {output_format.upper()} format...", "info")

        self.thread = WorkerThread(command)
        self.thread.output_signal.connect(self.append_output)
        self.thread.stats_signal.connect(self.update_stats_label)
        self.thread.start()

    def stop_download(self):
        if hasattr(self, 'thread') and self.thread.isRunning():
            try:
                self.thread.process.terminate()
                self.thread.wait(5000)
                self.append_output("Download stopped.", "error")
            except AttributeError:
                self.append_output("Error stopping download.", "error")
        else:
            self.append_output("No active download to stop.", "error")

    def open_contact_link(self):
        webbrowser.open("https://t.me/PHANG_VIPHATH")

    def update_stats_label(self, stats):
        msg = f"Link Successful: {stats['total']} | Failed: {stats['failed']} | Skipped: {stats['skipped']}"
        self.stats_label.setText(msg)

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = YouTubeDownloader()
    window.setWindowTitle("YouTube Downloader")
    window.resize(800, 600)
    window.show()
    sys.exit(app.exec_())