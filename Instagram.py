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
from mutagen.mp4 import MP4, MP4Tags
import webbrowser
import unicodedata

class InstagramDownloader(QWidget):
    def __init__(self):
        super().__init__()
        self.download_folder = ""
        self.stop_download = False
        self.download_thread = None
        self.is_downloading = False

        # Window setup
        self.setWindowTitle("Instagram Reel Downloader")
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
        self.url_input.setPlaceholderText("Enter Instagram Reel URLs, one per line (e.g., https://www.instagram.com/reel/ABC123/):")
        self.url_input.setStyleSheet("""
            QTextEdit {
                background-color: #2E3440;
                color: #D8DEE9;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 10px;
                font-size: 14px;
                font-family: 'Segoe UI', sans-serif;
                min-height: 120px;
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

        self.contact_button = QPushButton(" Telegram")
        self.contact_button.setIcon(QIcon("IMG/contact.png"))
        self.contact_button.setStyleSheet("""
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
        self.contact_button.clicked.connect(self.open_contact_link)

        button_layout.addWidget(self.start_button)
        button_layout.addWidget(self.stop_button)
        button_layout.addWidget(self.clear_button)
        button_layout.addWidget(self.contact_button)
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

    def extract_video_id(self, url):
        match = re.search(r'reel/([\w-]+)', url)
        return match.group(1) if match else None

    def sanitize_filename(self, caption):
        """Sanitize caption for filenames, removing emojis and non-ASCII characters."""
        if not caption:
            return "no_caption"
        caption = unicodedata.normalize('NFKD', caption)
        caption = ''.join(c for c in caption if c.isascii() and c.isprintable())
        caption = re.sub(r'[<>:"/\\|?*\x00-\x1F]', '', caption)
        caption = caption.replace('\n', ' ').strip()
        return caption[:50] if caption else "no_caption"

    def add_metadata_to_mp4(self, filename, caption):
        """Add caption as title and description metadata to MP4 file."""
        try:
            video = MP4(filename)
            tags = MP4Tags()
            tags['\xa9nam'] = caption if caption else "No caption"  # Title
            tags['desc'] = caption if caption else "No caption"  # Description
            video.tags = tags
            video.save()
            return True
        except Exception as e:
            self.append_output(f"Error adding metadata to {filename}: {str(e)}", "#FF5555")
            return False

    def download_videos(self):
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

        yt_dlp_path = os.path.join("library", "yt-dlp.exe")
        if not os.path.exists(yt_dlp_path):
            self.append_output("Error: yt-dlp.exe not found in library folder.", "#FF5555")
            self.status_label.setText("Error: yt-dlp.exe not found")
            return

        self.is_downloading = True
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.append_output("Starting downloads...", "#81A1C1")

        try:
            for index, url in enumerate(urls, start=1):
                if self.stop_download:
                    self.append_output(f"Download stopped at video {index}.", "#FF5555")
                    self.status_label.setText(f"Download Stopped: {completed}/{total}")
                    break

                video_id = self.extract_video_id(url)
                if not video_id:
                    self.append_output(f"Invalid URL: {url}", "#FF5555")
                    completed += 1
                    self.status_label.setText(f"Total: {completed}/{total}")
                    continue

                self.append_output(f"Downloading video {index}/{total}: {url}", "#FFD700")
                self.status_label.setText(f"Downloading: {index}/{total}")
                time.sleep(2)  # Avoid rate-limiting

                # Get caption via info.json
                info_json_path = os.path.join(self.download_folder, f"{video_id}.info.json")
                command = [
                    yt_dlp_path,
                    "-o", os.path.join(self.download_folder, f"{video_id}.%(ext)s"),
                    "--write-info-json",
                    "--skip-download",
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
                except subprocess.CalledProcessError as e:
                    self.append_output(f"Error fetching caption for {url}: {e.stderr}", "#FF5555")
                    continue

                caption = "No caption available"
                if os.path.exists(info_json_path):
                    try:
                        with open(info_json_path, "r", encoding="utf-8") as f:
                            data = json.load(f)
                            caption = data.get("description", "No caption available")
                        os.remove(info_json_path)
                    except Exception as e:
                        self.append_output(f"Error reading caption for {url}: {str(e)}", "#FF5555")

                # Sanitize caption for filename
                sanitized_caption = self.sanitize_filename(caption)
                video_filename = os.path.join(self.download_folder, f"{video_id}_{sanitized_caption}.mp4")

                # Download video
                command = [yt_dlp_path, "-o", video_filename, url]
                try:
                    result = subprocess.run(
                        command,
                        capture_output=True,
                        text=True,
                        check=True,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                    self.append_output(f"Video {index} downloaded successfully.", "#2ECC71")
                    self.append_output(result.stdout, "#D8DEE9")
                except subprocess.CalledProcessError as e:
                    error_msg = f"Error downloading video {index}: {e.stderr}"
                    self.append_output(error_msg, "#FF5555")
                    if "403" in e.stderr:
                        self.append_output("Error: 403 Forbidden - Post is likely private or restricted.", "#FF5555")
                    self.status_label.setText(f"Error: Video {index} failed")
                    completed += 1
                    self.status_label.setText(f"Total: {completed}/{total}")
                    continue

                if os.path.exists(video_filename):
                    # Save caption as .txt
                    caption_path = os.path.join(self.download_folder, f"{video_id}_{sanitized_caption}.txt")
                    try:
                        with open(caption_path, "w", encoding="utf-8") as txt_file:
                            txt_file.write(caption)
                        self.append_output(f"Saved caption: {os.path.basename(caption_path)}", "#81A1C1")
                    except Exception as e:
                        self.append_output(f"Error saving caption for {url}: {str(e)}", "#FF5555")

                    # Add metadata
                    if self.add_metadata_to_mp4(video_filename, caption):
                        self.append_output(f"Added metadata to: {os.path.basename(video_filename)}", "#81A1C1")
                    else:
                        self.append_output(f"Failed to add metadata to: {os.path.basename(video_filename)}", "#FF5555")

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
            self.download_thread = threading.Thread(target=self.download_videos)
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

    def open_contact_link(self):
        webbrowser.open("https://t.me/PHANG_VIPHATH")