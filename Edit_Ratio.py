import sys
import os
import glob
import multiprocessing
import subprocess
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel, QProgressBar, QFileDialog, QComboBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont
from moviepy.config import change_settings

# Set FFmpeg path
change_settings({"FFMPEG_BINARY": r"library\ffmpeg.exe"})

def get_ffmpeg_path():
    """Resolve FFmpeg path for development and PyInstaller environments."""
    ffmpeg_binary = r"library\ffmpeg.exe"  # Match the path set in change_settings
    if hasattr(sys, '_MEIPASS'):
        # In PyInstaller, use temporary directory
        path = os.path.join(sys._MEIPASS, ffmpeg_binary)
    else:
        # In development, use path relative to script
        path = os.path.join(os.path.dirname(__file__), ffmpeg_binary)

    # Normalize path (handles any path separator issues)
    path = os.path.normpath(path)
    
    # For debugging: log the path being checked
    print(f"Debug: Looking for FFmpeg at: {path}")
    
    # Fallback: Check if ffmpeg is available in system PATH
    if not os.path.isfile(path):
        try:
            # Check if ffmpeg is available in PATH
            result = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True)
            if result.returncode == 0:
                print("Debug: FFmpeg found in system PATH, using 'ffmpeg' directly")
                return "ffmpeg"  # Use ffmpeg from PATH
        except FileNotFoundError:
            pass  # FFmpeg not found in PATH
    
    return path

class AudioReplaceThread(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self, input_folder, output_folder, audio_file, cpu_cores):
        super().__init__()
        self.input_folder = input_folder
        self.output_folder = output_folder
        self.audio_file = audio_file
        self.cpu_cores = cpu_cores
        self.ffmpeg_path = get_ffmpeg_path()

    def run(self):
        try:
            self.status.emit("Preparing to process videos...")

            # Check if ffmpeg.exe exists (or if we're using PATH)
            if self.ffmpeg_path != "ffmpeg" and not os.path.isfile(self.ffmpeg_path):
                self.status.emit(f"Error: FFmpeg not found at {self.ffmpeg_path}")
                self.finished.emit()
                return

            # Find video files
            video_files = glob.glob(os.path.join(self.input_folder, "*.mp4"))
            if not video_files:
                self.status.emit("No video files found.")
                self.finished.emit()
                return

            # Ensure output folder exists
            os.makedirs(self.output_folder, exist_ok=True)

            # Process each video
            for i, video_path in enumerate(video_files):
                # Get video duration to trim audio
                try:
                    cmd = [
                        self.ffmpeg_path, "-i", video_path,
                        "-f", "null", "-"
                    ]
                    result = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=False,  # Capture as bytes
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                    )
                    duration = None
                    # Decode stderr with error handling
                    stderr_text = result.stderr.decode('utf-8', errors='replace')
                    for line in stderr_text.splitlines():
                        if "Duration" in line:
                            time_str = line.split("Duration: ")[1].split(",")[0]
                            h, m, s = map(float, time_str.split(":"))
                            duration = h * 3600 + m * 60 + s
                            break
                    if duration is None:
                        self.status.emit(f"Error: Could not determine duration for {os.path.basename(video_path)}")
                        self.finished.emit()
                        return
                except Exception as e:
                    self.status.emit(f"Error reading {os.path.basename(video_path)}: {str(e)}")
                    self.finished.emit()
                    return

                # Replace audio using FFmpeg
                output_path = os.path.join(self.output_folder, f"edited_{os.path.basename(video_path)}")
                cmd = [
                    self.ffmpeg_path,
                    "-i", video_path,
                    "-i", self.audio_file,
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-shortest",
                    "-threads", str(self.cpu_cores),
                    "-y",
                    output_path
                ]

                # Run FFmpeg command
                process = subprocess.Popen(
                    cmd,
                    stderr=subprocess.PIPE,
                    text=False,  # Capture as bytes
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                _, stderr = process.communicate()
                # Decode stderr with error handling
                stderr_text = stderr.decode('utf-8', errors='replace') if stderr else ""

                # Check for errors
                if process.returncode != 0:
                    self.status.emit(f"Error processing {os.path.basename(video_path)}: {stderr_text}")
                    self.finished.emit()
                    return

                # Update progress
                self.progress.emit(int((i + 1) / len(video_files) * 100))
                self.status.emit(f"Processed: {os.path.basename(video_path)}")

            self.status.emit("Audio replacement completed.")
            self.progress.emit(100)

        except Exception as e:
            self.status.emit(f"Error: {str(e)}")
            self.progress.emit(0)

        finally:
            self.finished.emit()

class VideoAudioEditor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.thread = None
        self.initUI()
        self.apply_styles()

    def initUI(self):
        self.setWindowTitle("🎧 Replace Video Audio")
        self.setGeometry(100, 100, 700, 500)

        main_widget = QWidget(self)
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        title_label = QLabel("🔊 Audio Replacer")
        title_label.setFont(QFont("Segoe UI", 20, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)

        self.input_path, self.input_btn = self.create_path_input("Input Video Folder", self.browse_input)
        self.output_path, self.output_btn = self.create_path_input("Output Folder", self.browse_output)
        self.audio_path, self.audio_btn = self.create_path_input("Choose Audio File", self.browse_audio)

        layout.addLayout(self.input_path)
        layout.addLayout(self.output_path)
        layout.addLayout(self.audio_path)

        cpu_layout = QHBoxLayout()
        cpu_label = QLabel("CPU Cores:")
        cpu_label.setFont(QFont("Segoe UI", 12))
        self.cpu_selector = QComboBox()
        max_cores = multiprocessing.cpu_count()
        self.cpu_selector.addItems([str(i) for i in range(1, max_cores + 1)])
        self.cpu_selector.setCurrentText(str(min(4, max_cores)))
        cpu_label.setToolTip("Select the number of CPU cores to use for processing")
        self.cpu_selector.setToolTip("Select the number of CPU cores to use for processing")
        cpu_layout.addWidget(cpu_label)
        cpu_layout.addWidget(self.cpu_selector)
        layout.addLayout(cpu_layout)

        self.progress = QProgressBar()
        self.progress.setFont(QFont("Segoe UI", 10))
        self.status = QLabel("Status: Ready")
        self.status.setFont(QFont("Segoe UI", 10))
        self.run_btn = QPushButton("Replace Audio")
        self.run_btn.setFont(QFont("Segoe UI", 12, QFont.Bold))
        self.run_btn.clicked.connect(self.process)

        layout.addWidget(self.progress)
        layout.addWidget(self.status)
        layout.addWidget(self.run_btn)
        layout.addStretch()

    def create_path_input(self, placeholder, browse_func):
        layout = QHBoxLayout()
        path = QLineEdit()
        path.setPlaceholderText(placeholder)
        path.setFont(QFont("Segoe UI", 10))
        btn = QPushButton("Browse")
        btn.setFont(QFont("Segoe UI", 10))
        btn.clicked.connect(browse_func)
        layout.addWidget(path)
        layout.addWidget(btn)
        return layout, btn

    def browse_input(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Input Folder")
        if folder:
            self.input_path.itemAt(0).widget().setText(folder)
            self.status.setText("Status: Input folder selected")

    def browse_output(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if folder:
            self.output_path.itemAt(0).widget().setText(folder)
            self.status.setText("Status: Output folder selected")

    def browse_audio(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Audio File", filter="Audio Files (*.mp3 *.wav *.aac)")
        if file:
            self.audio_path.itemAt(0).widget().setText(file)
            self.status.setText("Status: Audio file selected")

    def process(self):
        input_folder = self.input_path.itemAt(0).widget().text()
        output_folder = self.output_path.itemAt(0).widget().text()
        audio_file = self.audio_path.itemAt(0).widget().text()
        cpu_cores = int(self.cpu_selector.currentText())

        if not input_folder or not output_folder or not audio_file:
            self.status.setText("Status: All fields must be selected")
            return

        if cpu_cores < 1 or cpu_cores > multiprocessing.cpu_count():
            self.status.setText("Status: Invalid CPU cores selected")
            return

        self.run_btn.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText(f"Status: Starting processing with {cpu_cores} CPU core{'s' if cpu_cores > 1 else ''}...")

        # Create thread
        self.thread = AudioReplaceThread(input_folder, output_folder, audio_file, cpu_cores)
        self.thread.progress.connect(self.progress.setValue)
        self.thread.status.connect(self.status.setText)
        self.thread.finished.connect(lambda: self.run_btn.setEnabled(True))
        self.thread.start()

    def apply_styles(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0f111a;
                color: #FFFFFF;
            }

            QLabel {
                color: #00FFAA;
                font-size: 14px;
                font-weight: bold;
            }

            QLineEdit {
                background-color: #1f2233;
                color: #FFFFFF;
                border: 2px solid #3a3f5c;
                padding: 10px;
                border-radius: 8px;
                font-size: 14px;
            }

            QLineEdit::placeholder {
                color: #AAAAAA;
                font-style: italic;
            }

            QComboBox {
                background-color: #1f2233;
                color: #FFFFFF;
                border: 2px solid #3a3f5c;
                padding: 10px;
                border-radius: 8px;
                font-size: 14px;
            }

            QComboBox::drop-down {
                border: none;
            }

            QComboBox QAbstractItemView {
                background-color: #1f2233;
                color: #FFFFFF;
                selection-background-color: #007BFF;
                selection-color: #FFFFFF;
            }

            QPushButton {
                background-color: #007BFF;
                color: #FFFFFF;
                border: none;
                padding: 10px 18px;
                border-radius: 8px;
                font-size: 14px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #005FCC;
            }

            QPushButton:pressed {
                background-color: #004999;
            }

            QPushButton:disabled {
                background-color: #3a3f5c;
                color: #AAAAAA;
            }

            QProgressBar {
                height: 22px;
                border-radius: 10px;
                background-color: #2e2e3a;
                color: #FFFFFF;
                font-weight: bold;
                text-align: center;
            }

            QProgressBar::chunk {
                background-color: #00C853;
                border-radius: 10px;
            }
        """)

# if __name__ == '__main__':
#     app = QApplication(sys.argv)
#     app.setFont(QFont("Segoe UI", 10))
#     window = VideoAudioEditor()
#     window.show()
#     sys.exit(app.exec_())