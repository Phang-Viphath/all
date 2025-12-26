from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QTabWidget, QVBoxLayout, QWidget, QPushButton, QHBoxLayout, QLabel
)
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtCore import Qt, QPoint
from FacebookImage import FacebookImageDownloader
from Instagramimage import InstagramPhotoDownloader
from Pinterestimage import PinterestPhotoDownloader
from TwitterPhoto import TwitterPhotoDownloader

class Download_Photo(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Developed by: {Phath}")
        self.setGeometry(450, 150, 300, 500)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self.setWindowIcon(QIcon("IMG/me1.ico"))

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(15, 15, 15, 15)

        tabs = QTabWidget()
        tabs.setTabPosition(QTabWidget.North)
        tabs.setStyleSheet(self.get_tabs_style())
        tabs.addTab(FacebookImageDownloader(), QIcon("IMG/facebook.png"), "")
        tabs.addTab(InstagramPhotoDownloader(), QIcon("IMG/instagram.png"), "")
        tabs.addTab(PinterestPhotoDownloader(), QIcon("IMG/pinterest.png"), "")
        tabs.addTab(TwitterPhotoDownloader(), QIcon("IMG/Twitter.png"), "")
        main_layout.addWidget(tabs)

        central_widget = QWidget()
        central_widget.setStyleSheet("""
            background-color: #1E1E2E;  /* Dark background */
            border: 1px; /* Thicker orange border */
            border-radius: 7px;        /* Rounded corners */
        """)
        central_widget.setLayout(main_layout)
        self.setCentralWidget(central_widget)

    def get_tabs_style(self):
        """Return styles for the tabs and buttons with distinct colors."""
        return """
            QTabWidget::pane {
                border: 2px solid #4C566A;
                background: #2E3440;
                border-radius: 5px;
            }
            QTabBar::tab {
                background: green;  /* Default background */
                color: #ECEFF4;       /* Default text color */
                padding: 10px 35px;   /* Padding for the tabs */
                min-width: 18px;      /* Minimum width */
                max-width: 10px;     /* Maximum width */
                border: 2px solid #2E3440;  /* Border for default tabs */
                border-radius: 5px;  /* Rounded corners */
                margin: 2px;
                font-size: 14px;
                font-weight: normal;
            }
            QTabBar::tab:selected {
                background: linear-gradient(to bottom, #FFD700, #FFA500); /* Gold to orange gradient */
                color: #4267B2;       /* Black text for selected tab */
                font-weight: bold;    /* Bold text for selected tab */
                border: 2px solid #FF8C00;  /* Highlight border for selected tab */
            }
            QTabBar::tab:hover {
                background: linear-gradient(to bottom, #87CEEB, #4682B4); /* Light blue to steel blue gradient */
                color: #4267B2;       /* White text for hover state */
                border: 2px solid #5E81AC;  /* Hover border color */
            }
            QTabWidget {
                font-family: Arial, sans-serif;
                font-size: 14px;
            }
        """

# # Application Execution
# app = QApplication([])
# window = Download_Photo()
# window.show()
# app.exec_()