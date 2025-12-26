import sys
import os
import threading
from PyQt5.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton, QTextEdit, QFileDialog, QLabel, QHBoxLayout
from PyQt5.QtGui import QFont, QClipboard
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon, QPixmap
import instaloader

class InstagramPhotoDownloader(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        self.save_path = os.getcwd()
        self.downloader = instaloader.Instaloader()
        self.is_downloading = False
        self.total_links = 0
        self.successful = 0
        self.failed = 0
    
    def init_ui(self):
        self.setWindowTitle("Instagram Photo Downloader")
        self.setGeometry(100, 100, 600, 450)
        self.setStyleSheet("background-color: #1E1E2E; font-family: 'Arial', sans-serif; color: white;")
        
        layout = QVBoxLayout()

        self.url_input = QTextEdit(self)
        self.url_input.setPlaceholderText("Paste your Instagram URLs here, one per line.")
        self.url_input.setMinimumHeight(120)
        self.url_input.setMaximumHeight(160)
        self.url_input.setStyleSheet(self.common_style())
        layout.addWidget(self.url_input)

        self.paste_button = self.create_button("Paste Links", self.paste_links, "#00AAFF")
        layout.addWidget(self.paste_button)

        self.browse_button = self.create_button("Browse Save Folder", self.browse_save_folder, "#FFA500")
        layout.addWidget(self.browse_button)

        self.status_box = QTextEdit(self)
        self.status_box.setReadOnly(True)
        self.status_box.setStyleSheet(self.common_style())
        layout.addWidget(self.status_box)

        self.stats_label = QLabel("Download Statistics: Total Links: 0, Successful: 0, Failed: 0", self)
        self.stats_label.setStyleSheet("color: #FFD700; font-weight: bold; font-size: 16px; background-color: transparent;")
        layout.addWidget(self.stats_label)

        button_layout = QHBoxLayout()

        self.clear_button = self.create_button(" Clear Links", self.clear_links, "purple", "IMG/clear.png")
        self.download_button = self.create_button(" Download", self.start_download, "green", "IMG/download.png")
        self.stop_button = self.create_button(" Stop Download", self.stop_download, "red", "IMG/stop.png", False)

        button_layout.addWidget(self.clear_button)
        button_layout.addWidget(self.download_button)
        button_layout.addWidget(self.stop_button)

        button_layout.setSpacing(20)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def common_style(self):
        return """
            background-color: #1E1E2E;
            color: white;
            border: 1px solid #3498db;
            border-radius: 12px;
            font-size: 14px;
            padding: 15px;
            min-height: 80px;
            max-height: 80px;
        """

    def create_button(self, text, action, color, icon_path=None, is_enabled=True):
        button = QPushButton(text, self)

        if icon_path:
            button.setIcon(QIcon(icon_path))
        
        button.setStyleSheet(f"""
            QPushButton {{
                background-color: {color};
                color: white;
                font-size: 16px;
                padding: 12px 20px;
                border-radius: 10px;
                margin-top: 10px;
            }}
            QPushButton:disabled {{
                background-color: #7f8c8d;
            }}
            QPushButton:hover {{
                background-color: #2980b9;
            }}
        """)
        button.clicked.connect(action)
        button.setEnabled(is_enabled)
        return button

    def paste_links(self):
        clipboard = QApplication.clipboard()
        self.url_input.setText(clipboard.text())

    def browse_save_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder", "")
        if folder:
            self.save_path = folder
            self.status_box.append(f"Save Path: {self.save_path}")

    def start_download(self):
        if self.is_downloading:
            return
        self.is_downloading = True
        urls = self.url_input.toPlainText().split('\n')
        self.total_links = len(urls)
        self.successful = 0
        self.failed = 0
        self.update_statistics()
        self.status_box.append("Downloading...")
        threading.Thread(target=self.download_photos, args=(urls,)).start()

    def download_photos(self, urls):
        self.downloader.save_metadata = False
        self.downloader.dirname_pattern = self.save_path

        for url in urls:
            if not self.is_downloading:
                break
            url = url.strip()
            if url:
                try:
                    shortcode = url.split("/")[-2]
                    post = instaloader.Post.from_shortcode(self.downloader.context, shortcode)

                    caption_filename = os.path.join(self.save_path, f"{shortcode}.txt")
                    with open(caption_filename, "w", encoding="utf-8") as f:
                        f.write(post.caption if post.caption else "No caption")

                    self.status_box.append(f"Saved caption: {caption_filename}")

                    media_url = post.url if not post.is_video else post.video_url
                    file_ext = "mp4" if post.is_video else "jpg"
                    filename = os.path.join(self.save_path, f"{shortcode}_1.{file_ext}")

                    self.downloader.download_pic(filename, media_url, post.date_utc)
                    self.status_box.append(f"Saved: {filename}")
                    
                    self.successful += 1
                    self.update_statistics()

                except Exception as e:
                    self.failed += 1
                    self.update_statistics()
                    self.status_box.append(f"Error: {str(e)}")

        self.status_box.append("Download Complete!")
        os.startfile(self.save_path)
        self.is_downloading = False

    def update_statistics(self):
        self.stats_label.setText(f"Download Statistics: Total Links: {self.total_links}, Successful: {self.successful}, Failed: {self.failed}")

    def stop_download(self):
        self.is_downloading = False

    def clear_links(self):
        self.url_input.clear()
        self.status_box.clear()
        self.stats_label.setText("Download Statistics: Total Links: 0, Successful: 0, Failed: 0")
