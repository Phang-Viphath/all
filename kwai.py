import os
import subprocess
import threading
import re
import json
import time
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit,
    QPushButton, QFileDialog, QTextBrowser, QMessageBox
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QFont, QColor
import webbrowser

class KwaiDownloader(QWidget):
    def __init__(self):
        super().__init__()
        self.download_folder = ""
        self.stop_download = False
        self.download_thread = None
        self.is_downloading = False

        # Window setup
        self.setWindowTitle("Kwai Video & Picture Downloader")
        self.setGeometry(200, 200, 600, 500)  # Taller for log display
        self.setMinimumSize(600, 400)  # Prevent overly small resizing

        # Main layout
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # Folder selection layout
        folder_layout = QHBoxLayout()
        self.folder_path_label = QLabel("Save Folder: Not Selected")
        self.folder_path_label.setStyleSheet("""
            color: #D8DEE9;
            font-size: 14px;
            background-color: #2E3440;
            padding: 8px;
            border-radius: 4px;
            font-weight: 500;
            min-width: 300px;
        """)
        self.browse_button = QPushButton("Browse Folder")
        self.browse_button.setStyleSheet("""
            QPushButton {
                background-color: #007BFF;
                color: white;
                border-radius: 4px;
                font-size: 14px;
                padding: 8px 16px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #0056b3;
            }
            QPushButton:pressed {
                background-color: #003d80;
            }
        """)
        self.browse_button.clicked.connect(self.browse_folder)
        folder_layout.addWidget(self.folder_path_label)
        folder_layout.addWidget(self.browse_button)
        layout.addLayout(folder_layout)

        # URL input
        self.url_input = QTextEdit()
        self.url_input.setPlaceholderText("Enter Kwai URLs, one per line (e.g., https://www.kwai.com/video/1234567890):")
        self.url_input.setStyleSheet("""
            QTextEdit {
                background-color: #2E3440;
                color: #D8DEE9;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 8px;
                font-size: 14px;
                font-family: 'Segoe UI', sans-serif;
                min-height: 100px;
            }
            QTextEdit:focus {
                border: 1px solid #007BFF;
            }
        """)
        layout.addWidget(self.url_input)

        # Output browser for logs
        self.output_browser = QTextBrowser()
        self.output_browser.setPlaceholderText("Download status and logs will appear here...")
        self.output_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #D8DEE9;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 10px;
                font-size: 13px;
                font-family: 'Segoe UI', sans-serif;
            }
            QTextBrowser QScrollBar:vertical {
                background: #2E3440;
                width: 10px;
                border-radius: 5px;
            }
            QTextBrowser QScrollBar::handle:vertical {
                background: #4C566A;
                border-radius: 5px;
            }
        """)
        layout.addWidget(self.output_browser)

        # Button layout
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)

        self.start_button = QPushButton(" Download")
        self.start_button.setIcon(QIcon("IMG/start.png"))
        self.start_button.setStyleSheet("""
            QPushButton {
                background-color: #2ECC71;
                color: white;
                border-radius: 4px;
                font-size: 14px;
                padding: 8px 16px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #27AE60;
            }
            QPushButton:pressed {
                background-color: #219653;
            }
            QPushButton:disabled {
                background-color: #4C566A;
                color: #6B7280;
            }
        """)
        self.start_button.clicked.connect(self.start_download)

        self.stop_button = QPushButton(" Stop")
        self.stop_button.setIcon(QIcon("IMG/stop.png"))
        self.stop_button.setStyleSheet("""
            QPushButton {
                background-color: #FF5555;
                color: white;
                border-radius: 4px;
                font-size: 14px;
                padding: 8px 16px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #E63939;
            }
            QPushButton:pressed {
                background-color: #CC3333;
            }
            QPushButton:disabled {
                background-color: #4C566A;
                color: #6B7280;
            }
        """)
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_downloads)

        self.clear_button = QPushButton(" Clear")
        self.clear_button.setIcon(QIcon("IMG/clear.png"))
        self.clear_button.setStyleSheet("""
            QPushButton {
                background-color: #9B59B6;
                color: white;
                border-radius: 4px;
                font-size: 14px;
                padding: 8px 16px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #8E44AD;
            }
            QPushButton:pressed {
                background-color: #7D3C98;
            }
        """)
        self.clear_button.clicked.connect(self.clear_all)

        self.telegram_button = QPushButton(" Telegram")
        self.telegram_button.setIcon(QIcon("IMG/contact.png"))
        self.telegram_button.setStyleSheet("""
            QPushButton {
                background-color: #0088CC;
                color: white;
                border-radius: 4px;
                font-size: 14px;
                padding: 8px 16px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #006699;
            }
            QPushButton:pressed {
                background-color: #005580;
            }
        """)
        self.telegram_button.clicked.connect(self.open_telegram)

        button_layout.addWidget(self.start_button)
        button_layout.addWidget(self.stop_button)
        button_layout.addWidget(self.clear_button)
        button_layout.addWidget(self.telegram_button)
        layout.addLayout(button_layout)

        # Status label
        self.status_label = QLabel("Total: 0/0")
        self.status_label.setStyleSheet("""
            color: #D8DEE9;
            font-size: 14px;
            font-weight: 600;
            font-family: 'Segoe UI', sans-serif;
        """)
        layout.addWidget(self.status_label)

        self.setLayout(layout)
        self.setStyleSheet("""
            QWidget {
                background-color: #1E1E2E;
                font-family: 'Segoe UI', sans-serif;
            }
        """)

    def append_output(self, message, color="#D8DEE9"):
        self.output_browser.setTextColor(QColor(color))
        self.output_browser.append(message)
        self.output_browser.ensureCursorVisible()

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Save Folder")
        if folder:
            self.download_folder = folder
            self.folder_path_label.setText(f"Save Folder: {self.download_folder}")
            self.append_output(f"Selected save folder: {self.download_folder}", "#FFD700")

    def extract_media_id(self, url):
        """Extract media ID from URL, handle profile URLs gracefully."""
        match = re.search(r'video/(\d+)', url)
        if match:
            return match.group(1)
        # For profile URLs, return a generic ID based on username
        match = re.search(r'@(\w+)', url)
        if match:
            return f"profile_{match.group(1)}"
        return "unknown"

    def sanitize_filename(self, filename):
        """Sanitize filenames to avoid invalid characters."""
        return re.sub(r'[<>:"/\\|?*\x00-\x1F]', '_', filename)

    def get_video_dimensions(self, input_file):
        """Get video dimensions using FFmpeg."""
        command = [
            "library\\ffmpeg.exe",
            "-i", input_file,
            "-f", "null", "-"
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            match = re.search(r"(\d+)x(\d+)", result.stderr)
            if match:
                width, height = int(match.group(1)), int(match.group(2))
                return width, height
            else:
                raise ValueError("Could not determine video dimensions")
        except Exception as e:
            raise ValueError(f"FFmpeg error: {str(e)}")

    def remove_watermark(self, input_file, output_file):
        """Remove watermark using FFmpeg delogo filter (top-left corner)."""
        try:
            if not os.path.exists(input_file):
                raise FileNotFoundError(f"Input file {input_file} not found")

            # Get video dimensions
            width, height = self.get_video_dimensions(input_file)

            # Calculate delogo parameters (top-left corner, 20% width, 10% height)
            w = max(int(width * 0.2), 200)  # Ensure minimum size
            h = max(int(height * 0.1), 100)
            x = 10
            y = 10

            command = [
                "library\\ffmpeg.exe",
                "-i", input_file,
                "-vf", f"delogo=x={x}:y={y}:w={w}:h={h}",
                "-c:a", "copy",
                "-preset", "fast",
                output_file
            ]
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )

            if not os.path.exists(output_file):
                raise FileNotFoundError("Processed video was not created")

            output_size = os.path.getsize(output_file)
            if output_size < 1024:
                raise ValueError("Output video appears to be corrupted")

            os.remove(input_file)
            os.rename(output_file, input_file)
            self.append_output(f"Watermark removed for {os.path.basename(input_file)}", "#81A1C1")
            return True

        except subprocess.CalledProcessError as e:
            self.append_output(f"FFmpeg failed for {os.path.basename(input_file)}: {e.stderr}", "#FF5555")
            return False
        except Exception as e:
            self.append_output(f"Watermark removal failed for {os.path.basename(input_file)}: {str(e)}", "#FF5555")
            return False

    def download_media(self):
        self.stop_download = False
        urls = self.url_input.toPlainText().strip().split("\n")
        urls = [url.strip() for url in urls if url.strip()]
        total = len(urls)
        completed = 0

        if self.is_downloading:
            self.append_output("A download is already in progress.", "#FF5555")
            return

        if not self.download_folder:
            self.append_output("Error: Please select a save folder.", "#FF5555")
            self.status_label.setText("Error: No save folder selected")
            return

        if total == 0:
            self.append_output("Error: Please enter at least one URL.", "#FF5555")
            self.status_label.setText("Error: No URLs provided")
            return

        # Verify dependencies
        yt_dlp_path = os.path.join("library", "yt-dlp.exe")
        ffmpeg_path = os.path.join("library", "ffmpeg.exe")
        if not os.path.exists(yt_dlp_path):
            self.append_output("Error: yt-dlp.exe not found in library folder.", "#FF5555")
            self.status_label.setText("Error: yt-dlp.exe not found")
            return
        if not os.path.exists(ffmpeg_path):
            self.append_output("Error: ffmpeg.exe not found in library folder.", "#FF5555")
            self.status_label.setText("Error: ffmpeg.exe not found")
            return

        # Verify save folder permissions
        try:
            test_file = os.path.join(self.download_folder, "test.txt")
            with open(test_file, "w") as f:
                f.write("test")
            os.remove(test_file)
        except Exception as e:
            self.append_output(f"Error: Cannot write to save folder: {str(e)}", "#FF5555")
            self.status_label.setText("Error: Cannot write to save folder")
            return

        self.is_downloading = True
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.append_output("Starting downloads...", "#81A1C1")

        try:
            for index, url in enumerate(urls, start=1):
                if self.stop_download:
                    self.append_output(f"Download stopped at media {index}.", "#FF5555")
                    self.status_label.setText(f"Download Stopped: {completed}/{total}")
                    break

                media_id = self.extract_media_id(url)
                if "profile_" in media_id:
                    self.append_output(f"Skipping profile URL: {url}", "#FF5555")
                    completed += 1
                    self.status_label.setText(f"Total: {completed}/{total}")
                    continue

                self.append_output(f"Downloading media {index}/{total}: {url}", "#FFD700")
                self.status_label.setText(f"Downloading: {index}/{total} (ID: {media_id})")
                time.sleep(2)  # Delay to avoid rate-limiting

                # Download with yt-dlp
                media_path = os.path.join(self.download_folder, f"{media_id}.%(ext)s")
                command = [
                    yt_dlp_path,
                    "-o", media_path,
                    "--no-check-certificate",
                    "--format", "bestvideo+bestaudio/best",
                    "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
                    url
                ]
                try:
                    result = subprocess.run(
                        command,
                        capture_output=True,
                        text=True,
                        check=True,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                    self.append_output(f"Media {index} downloaded successfully.", "#2ECC71")
                    self.append_output(result.stdout, "#D8DEE9")
                except subprocess.CalledProcessError as e:
                    self.append_output(f"Download failed for {url}: {e.stderr}", "#FF5555")
                    completed += 1
                    self.status_label.setText(f"Total: {completed}/{total}")
                    continue

                # Determine the downloaded file's extension
                downloaded_files = [f for f in os.listdir(self.download_folder) if f.startswith(media_id)]
                if not downloaded_files:
                    self.append_output(f"No file found for {media_id}", "#FF5555")
                    completed += 1
                    self.status_label.setText(f"Total: {completed}/{total}")
                    continue

                # Assume the first matching file is the downloaded one
                downloaded_file = os.path.join(self.download_folder, downloaded_files[0])
                ext = os.path.splitext(downloaded_file)[1][1:]  # e.g., "mp4"

                # Sanitize and rename the file
                sanitized_name = self.sanitize_filename(media_id)
                renamed_file = os.path.join(self.download_folder, f"{sanitized_name}.{ext}")
                if os.path.exists(renamed_file):
                    base, file_ext = os.path.splitext(renamed_file)
                    counter = 1
                    while os.path.exists(renamed_file):
                        renamed_file = f"{base}_{counter}{file_ext}"
                        counter += 1
                try:
                    os.rename(downloaded_file, renamed_file)
                    self.append_output(f"Renamed to: {os.path.basename(renamed_file)}", "#81A1C1")
                except Exception as e:
                    self.append_output(f"Error renaming {downloaded_file}: {str(e)}", "#FF5555")

                # Remove watermark for video files
                if ext in ["mp4", "mkv", "webm"]:
                    temp_file = os.path.join(self.download_folder, f"temp_{sanitized_name}.{ext}")
                    success = self.remove_watermark(renamed_file, temp_file)
                    if not success:
                        self.append_output(f"Keeping original for {os.path.basename(renamed_file)}", "#FF5555")

                completed += 1
                self.status_label.setText(f"Total: {completed}/{total}")

            if completed == total and not self.stop_download:
                self.append_output("All downloads completed!", "#81A1C1")
                self.status_label.setText("All downloads completed!")
                try:
                    os.startfile(self.download_folder)
                except Exception as e:
                    self.append_output(f"Error opening folder: {str(e)}", "#FF5555")

        except Exception as e:
            self.append_output(f"Unexpected error: {str(e)}", "#FF5555")
            self.status_label.setText("Error: Download failed")

        finally:
            self.is_downloading = False
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.download_thread = None

    def start_download(self):
        if not self.is_downloading:
            self.download_thread = threading.Thread(target=self.download_media, daemon=True)
            self.download_thread.start()
        else:
            QMessageBox.warning(self, "Warning", "A download is already in progress.")

    def stop_downloads(self):
        self.stop_download = True
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.append_output("Stopping downloads...", "#FF5555")

    def clear_all(self):
        self.url_input.clear()
        self.output_browser.clear()
        self.status_label.setText("Total: 0/0")
        self.append_output("Inputs and logs cleared.", "#81A1C1")

    def open_telegram(self):
        webbrowser.open("https://t.me/PHANG_VIPHATH")
        self.append_output("Opening Telegram!", "#81A1C1")