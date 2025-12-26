import sys
import os
import requests
import time
import threading
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from PyQt5.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QTextEdit, QPushButton, QFileDialog, QMessageBox, QHBoxLayout
from PyQt5.QtCore import QDateTime, QTimer
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtGui import QIcon, QPixmap

class FacebookImageDownloader(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        self.downloading = False
        self.save_path = None
        self.total_links = 0
        self.successful = 0
        self.failed = 0

    def init_ui(self):
        self.setWindowTitle("Facebook Image Downloader")
        self.setGeometry(100, 100, 600, 500)
        self.setStyleSheet("background-color: #1E1E2E; font-family: 'Arial', sans-serif; color: white;")
        
        layout = QVBoxLayout()

        self.link_input = QTextEdit(self)
        self.link_input.setPlaceholderText("Paste your Facebook URLs here, one per line.")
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

        if icon_path:
            button.setIcon(QIcon(icon_path))

        button.clicked.connect(action)
        button.setEnabled(is_enabled)
        return button

    def paste_links(self):
        clipboard_content = QApplication.clipboard().text()
        self.link_input.setText(clipboard_content)

    def browse_save_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder:
            self.save_path = folder
            self.status_box.append(f"Save folder set to: {self.save_path}")

    def get_facebook_image_url(self, fb_page_url):
        options = Options()
        options.add_argument('--headless')
        options.add_argument('--disable-gpu')

        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        try:
            self.status_box.append(f"Fetching image from: {fb_page_url}")
            driver.get(fb_page_url)
            time.sleep(5)
            img_element = driver.find_element(By.TAG_NAME, "img")
            img_url = img_element.get_attribute("src")
            driver.quit()
            return img_url if "fbcdn.net" in img_url else None
        except Exception as e:
            self.status_box.append(f"Error: {e}")
            driver.quit()
            return None

    def download_image(self, image_url):
        if not image_url or not self.save_path:
            return
        os.makedirs(self.save_path, exist_ok=True)
        filename = image_url.split("?")[0].split("/")[-1]
        filepath = os.path.join(self.save_path, filename)
        try:
            response = requests.get(image_url, stream=True)
            if response.status_code != 200:
                self.failed += 1
                self.update_statistics()
                self.status_box.append(f"Failed to download {image_url}")
                return
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(8192):
                    if not self.downloading:
                        return
                    f.write(chunk)
            self.successful += 1
            self.update_statistics()
            self.status_box.append(f"Downloaded: {filepath}")
        except Exception as e:
            self.failed += 1
            self.update_statistics()
            self.status_box.append(f"Download Error: {e}")

    def process_download(self, urls):
        self.downloading = True
        self.total_links = len(urls)
        self.successful = 0
        self.failed = 0
        self.update_statistics()

        for url in urls:
            if not self.downloading:
                break
            img_url = self.get_facebook_image_url(url)
            if img_url:
                self.download_image(img_url)
        self.download_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    def update_statistics(self):
        self.stats_label.setText(f"Download Statistics: Total Links: {self.total_links}, Successful: {self.successful}, Failed: {self.failed}")

    def start_download(self):
        if not self.save_path:
            QMessageBox.warning(self, "Error", "Please select a folder to save the images!")
            return

        urls = self.link_input.toPlainText().strip().split("\n")
        urls = [url.strip() for url in urls if url.strip()]
        if not urls:
            QMessageBox.warning(self, "Input Error", "Please enter at least one valid Facebook photo URL!")
            return

        self.download_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        threading.Thread(target=self.process_download, args=(urls,), daemon=True).start()

    def stop_download(self):
        self.downloading = False
        self.stop_button.setEnabled(False)

    def clear_links(self):
        self.link_input.clear()
        self.status_box.clear()
        self.status_box.append("Cleared all fields.")
        self.total_links = 0
        self.successful = 0
        self.failed = 0
        self.update_statistics()
