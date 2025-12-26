import sys
import os
import requests
from PyQt5.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QFileDialog, QTextEdit, QLabel
from PyQt5.QtCore import QThread, pyqtSignal
from bs4 import BeautifulSoup
from PyQt5.QtGui import QIcon
import webbrowser

class PinterestPhotoDownloader(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        self.save_folder = ""
        self.urls = []
        self.total_links = 0
        self.successful = 0
        self.failed = 0

    def init_ui(self):
        self.setWindowTitle("Pinterest Image Downloader")
        self.setGeometry(100, 100, 600, 400)
        self.setStyleSheet("background-color: #1E1E2E; font-family: 'Arial', sans-serif; color: white;")
        
        layout = QVBoxLayout()

        self.link_input = QTextEdit(self)
        self.link_input.setPlaceholderText("Paste your Pinterest URLs here, one per line.")
        self.link_input.setMinimumHeight(120)
        self.link_input.setMaximumHeight(160)
        self.link_input.setStyleSheet(self.common_style())
        layout.addWidget(self.link_input)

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

    def clear_links(self):
        self.link_input.clear()
        self.stats_label.setText("Download Statistics: Total Links: 0, Successful: 0, Failed: 0")

    def paste_links(self):
        clipboard = QApplication.clipboard()
        text = clipboard.text()
        self.link_input.setText(text)

    def browse_save_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Save Folder")
        if folder:
            self.save_folder = folder

    def start_download(self):
        if not self.save_folder:
            self.status_box.append("Please choose a folder to save the images.")
            return

        if not self.link_input.toPlainText().strip():
            self.status_box.append("Please paste some Pinterest URLs.")
            return

        self.urls = [url.strip() for url in self.link_input.toPlainText().splitlines()]
        self.total_links = len(self.urls)
        
        self.status_box.append("Downloading...")

        self.download_thread = self.DownloaderThread(self.urls, self.save_folder)
        self.download_thread.update_status.connect(self.update_status)
        self.download_thread.update_stats.connect(self.update_stats)
        self.download_thread.start()

        self.stop_button.setEnabled(True)
        self.download_button.setEnabled(False)

    def stop_download(self):
        if hasattr(self, 'download_thread'):
            self.download_thread.stop()
            self.stop_button.setEnabled(False)
            self.download_button.setEnabled(True)
            self.status_box.append("Download Stopped.")

    def update_status(self, message):
        self.status_box.append(message)

    def update_stats(self, stats):
        self.successful = stats['success']
        self.failed = stats['failed']
        self.total_links = stats['total']
        self.stats_label.setText(f"Download Statistics: Total Links: {self.total_links}, Successful: {self.successful}, Failed: {self.failed}")

    class DownloaderThread(QThread):
        update_status = pyqtSignal(str)
        update_stats = pyqtSignal(dict)
        
        def __init__(self, urls, save_folder):
            super().__init__()
            self.urls = urls
            self.save_folder = save_folder
            self._is_running = True
            self.total_links = len(urls)
            self.successful = 0
            self.failed = 0
            
        def run(self):
            for url in self.urls:
                if not self._is_running:
                    break
                image_url = self.get_image_url(url)
                if image_url:
                    self.download_image(image_url)
                else:
                    self.failed += 1
                self.update_stats.emit({'total': self.total_links, 'success': self.successful, 'failed': self.failed})
            self.update_status.emit("Download Finished")
            self.open_save_folder()
        
        def stop(self):
            self._is_running = False
        
        def download_image(self, image_url):
            try:
                response = requests.get(image_url, stream=True)
                image_name = os.path.join(self.save_folder, image_url.split("/")[-1] + ".jpg")
                with open(image_name, 'wb') as file:
                    for chunk in response.iter_content(1024):
                        file.write(chunk)
                self.successful += 1
                self.update_stats.emit({'total': self.total_links, 'success': self.successful, 'failed': self.failed})
                self.update_status.emit(f"Downloaded: {image_name}")
            except Exception as e:
                self.failed += 1
                self.update_stats.emit({'total': self.total_links, 'success': self.successful, 'failed': self.failed})
                self.update_status.emit(f"Error downloading {image_url}: {e}")
        
        def get_image_url(self, pinterest_url):
            try:
                response = requests.get(pinterest_url)
                soup = BeautifulSoup(response.text, 'html.parser')
                img_tag = soup.find("meta", {"property": "og:image"})
                if img_tag:
                    return img_tag["content"]
                return None
            except Exception as e:
                self.update_status.emit(f"Error getting image URL from {pinterest_url}: {e}")
                return None
        
        def open_save_folder(self):
            webbrowser.open(f"file://{self.save_folder}")
