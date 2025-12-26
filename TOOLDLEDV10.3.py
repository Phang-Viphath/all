import json
import os
import datetime
import webbrowser
import requests
import uuid
import instaloader
import csv
from io import StringIO
from PyQt5.QtCore import Qt, QDateTime, QTimer, QPoint, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QTabWidget, QVBoxLayout, QWidget, QHBoxLayout,
    QPushButton, QLabel, QMessageBox, QDialog
)
from PyQt5.QtGui import QIcon, QPixmap
from DownloadVideo import Download_Video
from DownloadPhoto import Download_Photo
from Edit_video import Edit

# Use AppData for license storage
LICENSE_DIR = os.path.join(os.getenv('APPDATA'), 'TOOLDLEDV', 'License Key')
LICENSE_FILE_PATH = os.path.join(LICENSE_DIR, 'license.json')
GOOGLE_SHEET_CSV_URL = "https://docs.google.com/spreadsheets/d/1scPvlhcJHa8BuJTX_wevko8CdYagmyMqeCJ1C9EgNuo/export?format=csv"

def ensure_license_directory():
    """Ensure the license directory exists with proper permissions."""
    try:
        os.makedirs(LICENSE_DIR, exist_ok=True)
        # Test write permissions by creating a temp file
        test_file = os.path.join(LICENSE_DIR, '.test')
        with open(test_file, 'w') as f:
            f.write('')
        os.remove(test_file)
        print(f"License directory ensured: {LICENSE_DIR}")
    except PermissionError as e:
        print(f"Permission error creating license directory: {e}")
        raise PermissionError(f"Cannot create license directory {LICENSE_DIR}. Run as administrator or check permissions.")
    except Exception as e:
        print(f"Error creating license directory: {e}")
        raise

def get_hardware_id():
    """Generate a hardware ID based on the MAC address."""
    mac_address = ':'.join(['{:02x}'.format((uuid.getnode() >> elements) & 0xff) for elements in range(0, 2*6, 2)][::-1])
    mac_address_no_colons = mac_address.replace(":", "").upper()
    
    # Save hardware_id to license.json only if file doesn't exist
    ensure_license_directory()
    if not os.path.exists(LICENSE_FILE_PATH):
        license_data = {"hardware_id": mac_address_no_colons}
        try:
            with open(LICENSE_FILE_PATH, "w") as f:
                json.dump(license_data, f, indent=4)
            print(f"Saved hardware_id to {LICENSE_FILE_PATH}: {license_data}")
        except PermissionError as e:
            print(f"Permission error writing license file: {e}")
            raise PermissionError(f"Cannot write to {LICENSE_FILE_PATH}. Run as administrator or check permissions.")
        except Exception as e:
            print(f"Error writing license file: {e}")
            raise
    
    print(f"Hardware ID: {mac_address_no_colons}")
    return mac_address_no_colons

def check_google_sheet(hardware_id):
    """Check if the hardware ID is valid in the Google Sheet and get expiration date."""
    try:
        response = requests.get(GOOGLE_SHEET_CSV_URL, timeout=10)
        if response.status_code == 200:
            # Parse CSV content
            csv_content = StringIO(response.text)
            reader = csv.reader(csv_content)
            rows = list(reader)
            
            print(f"CSV Rows: {rows}")  # Debug: Log CSV content
            
            # Assume first row is header: Hardware ID, Expiry Date, Status
            for row in rows[1:]:  # Skip header
                if len(row) >= 3:
                    csv_hardware_id = row[0].strip().upper()
                    csv_expiry_date = row[1].strip()
                    csv_status = row[2].strip()
                    print(f"Checking row: Hardware ID={csv_hardware_id}, Expiry={csv_expiry_date}, Status={csv_status}")
                    if csv_hardware_id == hardware_id.upper() and csv_status == "Active":
                        # Validate expiry date format
                        try:
                            datetime.datetime.strptime(csv_expiry_date, "%Y-%m-%d")
                            print(f"Valid hardware ID found: {hardware_id}, Expires: {csv_expiry_date}")
                            return True, csv_expiry_date
                        except ValueError:
                            print(f"Invalid expiry date format in Google Sheet: {csv_expiry_date}")
                            return False, None
            print(f"Hardware ID {hardware_id} not found or status is not 'Active'")
            return False, None
        else:
            print(f"Failed to fetch Google Sheet: HTTP {response.status_code}")
            return False, None
    except requests.exceptions.RequestException as e:
        print(f"Network error checking Google Sheet: {e}")
        return False, None
    except Exception as e:
        print(f"Error checking Google Sheet: {e}")
        return False, None

def generate_license(hardware_id, expiry_date=None):
    """Generate a license with hardware ID and expiration date."""
    if expiry_date is None:
        # Default to 365 days if no expiry date provided
        expiry_date = (datetime.datetime.now() + datetime.timedelta(days=365)).strftime("%Y-%m-%d")
    license_data = {"hardware_id": hardware_id, "expires": expiry_date}
    print(f"Generated license: {license_data}")
    return license_data

def save_license(license_data):
    """Save license to a file."""
    ensure_license_directory()
    try:
        with open(LICENSE_FILE_PATH, "w") as file:
            json.dump(license_data, file, indent=4)
        print(f"License saved to {LICENSE_FILE_PATH}: {license_data}")
    except Exception as e:
        print(f"Error saving license: {e}")

def load_license():
    """Load the license from file."""
    if not os.path.exists(LICENSE_FILE_PATH):
        print(f"No license file found at {LICENSE_FILE_PATH}")
        return None
    try:
        with open(LICENSE_FILE_PATH, "r") as file:
            license_data = json.load(file)
        print(f"Loaded license: {license_data}")
        return license_data
    except Exception as e:
        print(f"Error loading license: {e}")
        return None

def is_license_valid(hardware_id):
    """Check if the license is valid and matches the Google Sheet."""
    # Check Google Sheet for hardware ID and get expiration date
    is_valid, sheet_expiry_date = check_google_sheet(hardware_id)
    
    # Load local license
    license_data = load_license()
    
    # If Google Sheet validation passes, update or create license
    if is_valid:
        # Validate or update license.json with Google Sheet data
        if not license_data or license_data.get("hardware_id", "").upper() != hardware_id.upper() or license_data.get("expires") != sheet_expiry_date:
            print("Updating license with Google Sheet data")
            new_license = generate_license(hardware_id, sheet_expiry_date)
            save_license(new_license)
            return True  # New or updated license is valid
        # Check existing license
        try:
            expiration_date = datetime.datetime.strptime(license_data["expires"], "%Y-%m-%d")
            if datetime.datetime.now() <= expiration_date:
                print(f"License valid until {expiration_date}")
                return True
            else:
                print(f"License expired on {expiration_date}")
                return False
        except (ValueError, KeyError) as e:
            print(f"Invalid license format or expiration date: {e}")
            return False
    
    # Google Sheet validation failed
    print(f"Google Sheet validation failed for {hardware_id}")
    return False

class LicenseDialog(QDialog):
    """License registration dialog displaying hardware ID."""
    def __init__(self, hardware_id):
        super().__init__()
        self.hardware_id = hardware_id
        self.setWindowTitle("Software Registration")
        self.setGeometry(500, 300, 350, 250)
        self.setFixedSize(300, 200)  # Increased height to fit the new button
        self.setWindowIcon(QIcon("IMG/me1.ico"))

        self.setStyleSheet("""
            QDialog {
                background-color: #1E1E2E;
            }
            QLabel {
                color: white;
            }
            QPushButton {
                color: white;
                border: none;
                padding: 10px 20px;
                font-size: 14px;
                border-radius: 5px;
                background-color: #4CAF50;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)

        layout = QVBoxLayout()
        self.hardware_id_label = QLabel(f"Hardware ID: {self.hardware_id}")
        self.hardware_id_label.setStyleSheet("font-size: 14px; font-weight: bold;")

        self.copy_button = QPushButton("Copy Hardware ID")
        self.copy_button.clicked.connect(self.copy_to_clipboard)

        self.telegram_button = QPushButton("Contact via Telegram")
        self.telegram_button.clicked.connect(self.open_telegram)

        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.reject)

        layout.addWidget(self.hardware_id_label)
        layout.addWidget(self.copy_button)
        layout.addWidget(self.telegram_button)
        layout.addWidget(self.close_button)

        self.setLayout(layout)

    def copy_to_clipboard(self):
        clipboard = self.clipboard()
        clipboard.setText(self.hardware_id)

    def clipboard(self):
        from PyQt5.QtWidgets import QApplication
        return QApplication.clipboard()

    def open_telegram(self):
        telegram_url = "https://t.me/PHANG_VIPHATH"
        webbrowser.open(telegram_url)

    def copy_to_clipboard(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.hardware_id)
        QMessageBox.information(self, "Success", "Hardware ID copied to clipboard!")

    def reject(self):
        """Override reject to delete license.json and close the dialog."""
        try:
            if os.path.exists(LICENSE_FILE_PATH):
                os.remove(LICENSE_FILE_PATH)
                print(f"Deleted {LICENSE_FILE_PATH}")
        except Exception as e:
            print(f"Error deleting {LICENSE_FILE_PATH}: {e}")
        super().reject()

class MainApp(QMainWindow):
    """Main application window."""
    update_success_count = pyqtSignal(int)
    update_signal = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.loader = instaloader.Instaloader()
        self.hardware_id = get_hardware_id()
        
        if not is_license_valid(self.hardware_id):
            license_dialog = LicenseDialog(self.hardware_id)
            QMessageBox.warning(None, "Expired!", "Expired Key or Hardware ID not registered. Please contact admin with your Hardware ID.")
            license_dialog.exec_()
            exit(0)

        self.setWindowTitle("Developed by {Phath}")
        self.setGeometry(450, 150, 300, 500)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(832, 670)
        self.setWindowIcon(QIcon("IMG/me1.ico"))

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(15, 15, 15, 15)

        self.title_bar = self.create_title_bar()
        main_layout.addWidget(self.title_bar)

        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.North)
        self.tabs.setStyleSheet(self.get_tabs_style())

        self.video_tab = Download_Video()
        self.photo_tab = Download_Photo()
        self.edit_tab = Edit()

        self.tabs.addTab(self.video_tab, QIcon("IMG/Video.png"), "Video")
        self.tabs.addTab(self.photo_tab, QIcon("IMG/Photo.png"), "Photo")
        self.tabs.addTab(self.edit_tab, QIcon("IMG/Edit.png"), "Edit")

        main_layout.addWidget(self.tabs)

        central_widget = QWidget()
        central_widget.setStyleSheet("""
            background-color: #1E1E2E;
            border: 1px;
            border-radius: 7px;
        """)
        central_widget.setLayout(main_layout)
        self.setCentralWidget(central_widget)

        self.is_dragging = False
        self.start_drag_position = QPoint()

    def create_title_bar(self):
        title_bar = QWidget()
        title_bar.setFixedHeight(40)
        title_bar.setStyleSheet("background-color: darkblue; color: white;")

        layout = QHBoxLayout()
        layout.setContentsMargins(5, 0, 5, 0)

        icon_label = QLabel()
        icon_label.setPixmap(QPixmap("IMG/me1.ico").scaled(24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        layout.addWidget(icon_label)

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-size: 16px; font-weight: bold; color: yellow;")
        layout.addWidget(self.title_label)
        layout.addStretch()

        minimize_button = QPushButton("–")
        minimize_button.setFixedSize(30, 30)
        minimize_button.setStyleSheet("background-color: green; color: white; border: none; font-size: 16px;")
        minimize_button.clicked.connect(self.showMinimized)
        layout.addWidget(minimize_button)

        close_button = QPushButton("×")
        close_button.setFixedSize(30, 30)
        close_button.setStyleSheet("background-color: red; color: white; border: none; font-size: 16px;")
        close_button.clicked.connect(self.close)
        layout.addWidget(close_button)

        title_bar.setLayout(layout)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_datetime)
        self.timer.start(1000)
        self.update_datetime()

        title_bar.mousePressEvent = self.start_drag
        title_bar.mouseMoveEvent = self.drag_window

        return title_bar

    def update_datetime(self):
        current_datetime = QDateTime.currentDateTime().toString("dddd, MMMM d, yyyy hh:mm:ss")
        self.title_label.setText(f" JitSu MMO Team : Developed by {{Phath}} | {current_datetime}")

    def start_drag(self, event):
        if event.button() == Qt.LeftButton:
            self.is_dragging = True
            self.start_drag_position = event.globalPos() - self.frameGeometry().topLeft()

    def drag_window(self, event):
        if self.is_dragging and event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self.start_drag_position)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.is_dragging = False

    def get_tabs_style(self):
        return """
            QTabWidget::pane {
                border: 2px solid #4C566A;
                background: #2E3440;
                border-radius: 5px;
            }
            QTabBar::tab {
                background: green;
                color: #ECEFF4;
                padding: 10px 20px;
                border-radius: 5px;
                margin: 2px;
                font-size: 14px;
            }
            QTabBar::tab:selected {
                background: linear-gradient(to bottom, #FFD700, #FFA500);
                color: #4267B2;
                font-weight: bold;
                border: 2px solid #FF8C00;
            }
            QTabBar::tab:hover {
                background: linear-gradient(to bottom, #87CEEB, #4682B4);
                color: #4267B2;
            }
        """

if __name__ == "__main__":
    app = QApplication([])
    window = MainApp()
    window.show()
    app.exec_()