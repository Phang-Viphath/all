import sys
import os
import glob
import time
import subprocess
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel, QProgressBar, QFileDialog, QSpinBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont
from moviepy.config import change_settings
from natsort import natsorted  # Import natsort for natural sorting

# Set FFmpeg path (relative to the script or EXE)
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

class VideoMergeThread(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self, input_folder, output_folder, cpu_cores):
        super().__init__()
        self.input_folder = input_folder
        self.output_folder = output_folder
        self.cpu_cores = cpu_cores  # Number of CPU cores to use
        self.ffmpeg_path = get_ffmpeg_path()  # Use resolved FFmpeg path

    def reencode_video(self, input_path, output_path):
        """Re-encode a video to a consistent format while preserving original resolution."""
        # Get original resolution from input video
        probe_cmd = [self.ffmpeg_path, "-i", input_path, "-hide_banner"]
        probe_result = subprocess.run(probe_cmd, stderr=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        resolution = "unknown"
        for line in probe_result.stderr.splitlines():
            if "Stream #0:0" in line and "Video:" in line:
                resolution = line.split(", ")[2].split(" ")[0]  # Extract resolution (e.g., "1920x1080")
                break

        cmd = [
            self.ffmpeg_path,
            "-i", input_path,
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "18",
            "-c:a", "aac",
            "-b:a", "192k",
            "-r", "30",  # Force 30 fps
            "-threads", str(self.cpu_cores),  # Specify number of threads (CPU cores)
            "-y",  # Overwrite output file if it exists
            output_path
        ]
        process = subprocess.Popen(
            cmd,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        )
        error_output = []
        while process.poll() is None:
            line = process.stderr.readline()
            if line:
                error_output.append(line)
                self.status.emit(f"FFmpeg Re-encode Output: {line.strip()}")
            time.sleep(0.1)
        if process.returncode != 0:
            raise Exception(f"Re-encoding failed for {input_path} (resolution: {resolution}): {' '.join(error_output)}")
        return output_path

    def run(self):
        try:
            self.status.emit("Processing videos...")

            # Check if ffmpeg.exe exists (or if we're using PATH)
            if self.ffmpeg_path != "ffmpeg" and not os.path.isfile(self.ffmpeg_path):
                self.status.emit(f"Error: FFmpeg not found at {self.ffmpeg_path}")
                self.finished.emit()
                return

            # Find video files
            video_extensions = ["*.mp4", "*.avi", "*.mkv", "*.mov"]
            video_files = []
            for ext in video_extensions:
                video_files.extend(glob.glob(os.path.join(self.input_folder, ext)))

            # Sort video files using natural sorting
            video_files = natsorted(video_files)

            if not video_files:
                self.status.emit("No video files found in input folder")
                self.finished.emit()
                return

            # Debug: Log sorted video files
            print(f"Debug: Sorted video files: {video_files}")
            self.status.emit(f"Found {len(video_files)} video files to process")

            # Create a temporary directory for re-encoded videos
            temp_dir = os.path.join(self.output_folder, "temp_reencoded")
            if not os.path.exists(temp_dir):
                os.makedirs(temp_dir)

            # Re-encode videos to a consistent format with original resolution
            reencoded_files = []
            for i, video in enumerate(video_files, 1):
                self.status.emit(f"Re-encoding video {i}/{len(video_files)}: {os.path.basename(video)}")
                output_path = os.path.join(temp_dir, f"reencoded_{i}.mp4")
                try:
                    self.reencode_video(video, output_path)
                    reencoded_files.append(output_path)
                except Exception as e:
                    self.status.emit(f"Warning: Skipping {video} due to re-encoding error: {str(e)}")
                    continue
                self.progress.emit(int((i / len(video_files)) * 50))  # 50% for re-encoding

            if not reencoded_files:
                self.status.emit("Error: No videos could be re-encoded")
                self.finished.emit()
                return

            # Create a temporary text file listing re-encoded videos for FFmpeg
            temp_file = os.path.join(self.output_folder, "input_videos.txt")
            with open(temp_file, "w", encoding="utf-8") as f:
                for video in reencoded_files:
                    normalized_path = video.replace("\\", "/")
                    f.write(f"file '{normalized_path}'\n")

            # Debug: Verify temp file contents
            with open(temp_file, "r", encoding="utf-8") as f:
                content = f.read()
                print(f"Debug: input_videos.txt contents:\n{content}")
                file_count = sum(1 for line in content.splitlines() if line.startswith("file"))
                self.status.emit(f"Found {file_count} re-encoded video files to merge")

            # Ensure output folder exists
            output_path = os.path.join(self.output_folder, "merged_video.mp4")
            if not os.path.exists(self.output_folder):
                os.makedirs(self.output_folder)

            # Get total duration of all re-encoded videos for progress estimation
            total_duration = 0
            for video in reencoded_files:
                try:
                    cmd = [
                        self.ffmpeg_path, "-i", video,
                        "-f", "null", "-"
                    ]
                    result = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                    )
                    for line in result.stderr.splitlines():
                        if "Duration" in line:
                            time_str = line.split("Duration: ")[1].split(",")[0]
                            h, m, s = map(float, time_str.split(":"))
                            total_duration += h * 3600 + m * 60 + s
                            break
                except Exception as e:
                    self.status.emit(f"Warning: Error reading duration of {video}: {str(e)}")
                    continue

            if total_duration == 0:
                self.status.emit("Error: Could not determine video durations")
                self.finished.emit()
                return

            self.status.emit("Concatenating videos...")

            # FFmpeg command to concatenate videos
            cmd = [
                self.ffmpeg_path,
                "-f", "concat",
                "-safe", "0",
                "-i", temp_file,
                "-c:v", "copy",  # Use copy since we already re-encoded
                "-c:a", "copy",
                "-y",
                output_path
            ]

            # Run FFmpeg command with detailed error logging
            start_time = time.time()
            process = subprocess.Popen(
                cmd,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            )
            error_output = []
            while process.poll() is None:
                line = process.stderr.readline()
                if line:
                    error_output.append(line)
                    self.status.emit(f"FFmpeg Output: {line.strip()}")
                elapsed = time.time() - start_time
                progress = 50 + min(int((elapsed / (total_duration * 1.5)) * 50), 49)  # 50-99% for merging
                self.progress.emit(progress)
                self.status.emit(f"Processing videos ({progress}%)")
                time.sleep(0.1)
                QApplication.processEvents()

            # Check final output and errors
            if process.returncode != 0:
                self.status.emit(f"Error during video merging: {' '.join(error_output)}")
                self.progress.emit(0)
                self.finished.emit()
                return

            # Clean up temporary files
            if os.path.exists(temp_file):
                os.remove(temp_file)
            # Clean up re-encoded files
            for reencoded_file in reencoded_files:
                if os.path.exists(reencoded_file):
                    os.remove(reencoded_file)
            if os.path.exists(temp_dir):
                os.rmdir(temp_dir)

            self.progress.emit(100)
            self.status.emit("Video merging completed!")

        except Exception as e:
            self.status.emit(f"Error: {str(e)}")
            self.progress.emit(0)

        finally:
            self.finished.emit()

class VideoMergerApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.thread = None
        self.cpu_cores = 4  # Default to 4 cores
        self.initUI()
        self.apply_styles()

    def initUI(self):
        self.setWindowTitle("Video Processing")
        self.setGeometry(100, 100, 600, 700)

        main_widget = QWidget(self)
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        title_label = QLabel("🎬 Video Merge", self)
        title_label.setFont(QFont("Segoe UI", 18))
        title_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title_label)

        input_layout = QHBoxLayout()
        self.input_path = QLineEdit(self)
        self.input_path.setPlaceholderText("Select input video folder")
        self.input_btn = QPushButton("Browse", self)
        self.input_btn.clicked.connect(self.browse_input)
        input_layout.addWidget(self.input_path)
        input_layout.addWidget(self.input_btn)
        main_layout.addLayout(input_layout)

        output_layout = QHBoxLayout()
        self.output_path = QLineEdit(self)
        self.output_path.setPlaceholderText("Select output video folder")
        self.output_btn = QPushButton("Browse", self)
        self.output_btn.clicked.connect(self.browse_output)
        output_layout.addWidget(self.output_path)
        output_layout.addWidget(self.output_btn)
        main_layout.addLayout(output_layout)

        cores_layout = QHBoxLayout()
        cores_label = QLabel("CPU Cores:", self)
        self.cores_spinbox = QSpinBox(self)
        self.cores_spinbox.setRange(1, os.cpu_count() or 4)
        self.cores_spinbox.setValue(self.cpu_cores)
        self.cores_spinbox.valueChanged.connect(self.update_cpu_cores)
        cores_layout.addWidget(cores_label)
        cores_layout.addWidget(self.cores_spinbox)
        main_layout.addLayout(cores_layout)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        main_layout.addWidget(self.progress_bar)

        self.process_btn = QPushButton("Process Videos", self)
        self.process_btn.setFont(QFont("Segoe UI", 12, QFont.Bold))
        self.process_btn.clicked.connect(self.process_videos)
        main_layout.addWidget(self.process_btn)

        self.status_label = QLabel("Status: Ready", self)
        self.status_label.setFont(QFont("Segoe UI", 10))
        self.status_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(self.status_label)

        main_layout.addStretch()

    def apply_styles(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1e1e2f;
                border: 2px solid #4a4a6a;
            }
            QWidget {
                color: #e0e0ff;
                border: none;
            }
            QLabel {
                color: #e0e0ff;
                font-size: 14px;
                font-weight: bold;
                border: 1px solid #4a4a6a;
                padding: 8px;
                background-color: #2a2a3f;
                border-radius: 5px;
            }
            QLineEdit {
                background-color: #2a2a3f;
                color: #e0e0ff;
                padding: 12px;
                border: 1px solid #4a4a6a;
                border-radius: 8px;
                font-size: 15px;
            }
            QLineEdit:focus {
                border: 2px solid #6a6aff;
            }
            QLineEdit::placeholder {
                color: #a0a0cc;
                font-style: italic;
                font-size: 15px;
            }
            QPushButton {
                background-color: #6a6aff;
                color: #e0e0ff;
                padding: 12px 20px;
                border: 1px solid #4a4a6a;
                border-radius: 8px;
                font-size: 15px;
                font-weight: bold;
                box-shadow: 0 3px 8px rgba(0,0,0,0.3);
            }
            QPushButton:hover {
                background-color: #8787ff;
                box-shadow: 0 5px 12px rgba(0,0,0,0.4);
            }
            QPushButton:pressed {
                background-color: #4a4aff;
                box-shadow: 0 2px 5px rgba(0,0,0,0.2);
            }
            QPushButton:disabled {
                background-color: #4a4a6a;
                color: #a0a0cc;
                box-shadow: none;
            }
            QProgressBar {
                background-color: #2a2a3f;
                color: #e0e0ff;
                height: 26px;
                border: 1px solid #4a4a6a;
                border-radius: 8px;
                text-align: center;
                font-size: 14px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #6aff6a;
                border-radius: 6px;
            }
            QSpinBox {
                background-color: #2a2a3f;
                color: #e0e0ff;
                padding: 5px;
                border: 1px solid #4a4a6a;
                border-radius: 5px;
                font-size: 14px;
            }
            QSpinBox:focus {
                border: 2px solid #6a6aff;
            }
            QSpinBox::up-button, QSpinBox::down-button {
                background-color: #6a6aff;
                border: 1px solid #4a4a6a;
                width: 20px;
            }
            QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                background-color: #8787ff;
            }
            QSpinBox::up-button:pressed, QSpinBox::down-button:pressed {
                background-color: #4a4aff;
            }
        """)

    def browse_input(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Input Folder")
        if folder:
            self.input_path.setText(folder)
            self.status_label.setText("Status: Input folder selected")

    def browse_output(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if folder:
            self.output_path.setText(folder)
            self.status_label.setText("Status: Output folder selected")

    def update_cpu_cores(self, value):
        self.cpu_cores = value

    def process_videos(self):
        input_folder = self.input_path.text()
        output_folder = self.output_path.text()

        if not input_folder or not output_folder:
            self.status_label.setText("Status: Please select input and output folders")
            return

        self.process_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.status_label.setText("Status: Initializing...")

        self.thread = VideoMergeThread(input_folder, output_folder, self.cpu_cores)
        self.thread.progress.connect(self.progress_bar.setValue)
        self.thread.status.connect(self.status_label.setText)
        self.thread.finished.connect(self.on_finished)
        self.thread.start()

    def on_finished(self):
        self.process_btn.setEnabled(True)
        self.thread = None

# if __name__ == '__main__':
#     app = QApplication(sys.argv)
#     app.setFont(QFont("Segoe UI", 10))
#     ex = VideoMergerApp()
#     ex.show()
#     sys.exit(app.exec_())