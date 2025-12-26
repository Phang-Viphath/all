import sys
import os
import multiprocessing
import uuid
import time
import psutil
import shutil
import gc
from PIL import Image
from PIL.Image import Resampling
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QFileDialog, QVBoxLayout,
    QLineEdit, QHBoxLayout, QComboBox, QColorDialog, QProgressBar, QTextEdit, QTabWidget
)
from PyQt5.QtGui import QColor, QImage, QPixmap
from PyQt5.QtCore import QThread, pyqtSignal, Qt, QTimer
from moviepy.editor import (
    VideoFileClip, ImageClip, CompositeVideoClip, AudioFileClip, ColorClip, TextClip
)
from moviepy.config import change_settings
from moviepy.video.fx.all import speedx, crop, resize, colorx, gamma_corr, mirror_x, mirror_y
import numpy as np
from pydub import AudioSegment
import tempfile
import unicodedata

change_settings({
    "IMAGEMAGICK_BINARY": r"library/magick.exe",
    "FFMPEG_BINARY": r"library/ffmpeg.exe"
})

class VideoProcessor(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(str)
    error = pyqtSignal(str)
    log = pyqtSignal(str)

    def __init__(self, editor):
        super().__init__()
        self.editor = editor

    def modify_audio(self, audio_path, pitch, speed, volume):
        """Modify audio with pitch, speed, and volume adjustments using pydub."""
        try:
            audio_path = os.path.normpath(audio_path)

            valid_extensions = ('.mp3', '.wav')
            if not audio_path.lower().endswith(valid_extensions):
                error_msg = f"Unsupported audio format: {audio_path}. Use MP3 or WAV."
                self.log.emit(error_msg)
                raise ValueError(error_msg)

            if not os.path.isfile(audio_path):
                error_msg = f"Audio file not found: {audio_path}"
                self.log.emit(error_msg)
                raise FileNotFoundError(error_msg)

            if not os.access(audio_path, os.R_OK):
                error_msg = f"No read permission for audio file: {audio_path}"
                self.log.emit(error_msg)
                raise PermissionError(error_msg)

            file_size = os.path.getsize(audio_path) / (1024 * 1024)
            max_size_mb = 100
            if file_size > max_size_mb:
                error_msg = f"Audio file too large: {file_size:.2f} MB (max {max_size_mb} MB)"
                self.log.emit(error_msg)
                raise ValueError(error_msg)

            self.log.emit(f"Loading audio file: {audio_path} ({file_size:.2f} MB)")

            AudioSegment.converter = ffmpeg_path = change_settings["FFMPEG_BINARY"]
            if not os.path.isfile(ffmpeg_path):
                error_msg = f"FFmpeg not found at {ffmpeg_path}"
                self.log.emit(error_msg)
                raise FileNotFoundError(error_msg)
            if not os.access(ffmpeg_path, os.X_OK):
                error_msg = f"No execute permission for ffmpeg: {ffmpeg_path}"
                self.log.emit(error_msg)
                raise PermissionError(error_msg)

            try:
                audio = AudioSegment.from_file(audio_path)
                self.log.emit(f"Audio loaded: {audio_path}, duration={audio.duration_seconds:.2f}s, sample_rate={audio.frame_rate}Hz")
            except Exception as e:
                error_msg = f"Failed to load audio file {audio_path}: {str(e)}"
                self.log.emit(error_msg)
                raise ValueError(error_msg)

            if volume != 0:
                audio = audio + volume
                self.log.emit(f"Applied volume change: {volume} dB")

            if pitch != 0:
                try:
                    speed_factor = 2 ** (pitch / 12.0)
                    new_sample_rate = int(audio.frame_rate * speed_factor)
                    if new_sample_rate <= 0 or new_sample_rate > 192000:
                        error_msg = f"Invalid sample rate after pitch adjustment: {new_sample_rate}Hz"
                        self.log.emit(error_msg)
                        raise ValueError(error_msg)
                    audio = audio._spawn(audio.raw_data, overrides={'frame_rate': new_sample_rate})
                    audio = audio.set_frame_rate(audio.frame_rate)
                    self.log.emit(f"Applied pitch change: {pitch} semitones (new sample rate: {new_sample_rate}Hz)")
                except Exception as e:
                    error_msg = f"Failed to apply pitch change: {str(e)}"
                    self.log.emit(error_msg)
                    raise

            if speed != 1.0:
                try:
                    if speed <= 0:
                        error_msg = f"Invalid speed factor: {speed}"
                        self.log.emit(error_msg)
                        raise ValueError(error_msg)
                    new_audio = audio.speedup(playback_speed=1/speed) if speed < 1 else audio.speedup(playback_speed=speed)
                    audio = new_audio
                    self.log.emit(f"Applied audio speed change: {speed}x")
                except Exception as e:
                    error_msg = f"Failed to apply speed change: {str(e)}"
                    self.log.emit(error_msg)
                    raise

            try:
                temp_fd, temp_audio_path = tempfile.mkstemp(suffix=".mp3")
                audio.export(temp_audio_path, format="mp3")
                os.close(temp_fd)
                self.log.emit(f"Exported modified audio to: {temp_audio_path}")
                return temp_audio_path
            except Exception as e:
                error_msg = f"Failed to export audio: {str(e)}"
                self.log.emit(error_msg)
                raise

        except Exception as e:
            error_msg = f"Error modifying audio: {str(e)}"
            self.log.emit(error_msg)
            raise

    def run(self):
        try:
            top_space = int(self.editor.top_space_input.text() or "0")
            bottom_space = int(self.editor.bottom_space_input.text() or "0")
            left_space = int(self.editor.left_space_input.text() or "0")
            right_space = int(self.editor.right_space_input.text() or "0")
            speed = float(self.editor.speed_selector.currentText())
            brightness = float(self.editor.brightness_selector.currentText())
            contrast = float(self.editor.contrast_selector.currentText())
            aspect_ratio = self.editor.aspect_ratio_selector.currentText()
            flip_option = self.editor.flip_selector.currentText()
            voice_pitch = float(self.editor.voice_pitch_selector.currentText())
            voice_speed = float(self.editor.voice_speed_selector.currentText())
            voice_volume = float(self.editor.voice_volume_selector.currentText())
        except ValueError as e:
            self.error.emit(f"Invalid input: {str(e)}")
            self.log.emit(f"Error: Invalid input: {str(e)}")
            return

        output_folder = self.editor.folder_label.text()
        if not os.path.isdir(output_folder):
            self.error.emit("Invalid output folder.")
            self.log.emit("Error: Invalid output folder.")
            return

        disk_usage = shutil.disk_usage(output_folder)
        if disk_usage.free < 1_000_000_000:
            self.error.emit("Insufficient disk space.")
            self.log.emit("Error: Insufficient disk space.")
            return

        input_folder = self.editor.video_path
        video_files = [f for f in os.listdir(input_folder) if f.lower().endswith(('.mp4', '.avi', '.mov'))]
        self.log.emit(f"Video files to process: {video_files}")

        if not video_files:
            self.error.emit("No video files found.")
            self.log.emit("Error: No video files found.")
            return

        try:
            cores = int(self.editor.cpu_selector.currentText())
            threads = min(cores, 4)
            total_videos = len(video_files)

            for i, video_file in enumerate(video_files):
                if self.isInterruptionRequested():
                    self.log.emit("Thread interruption requested, stopping.")
                    return

                try:
                    progress_percent = int((i / total_videos) * 100)
                    self.progress.emit(progress_percent)
                    self.log.emit(f"Processing video {i+1}/{total_videos}: {video_file} ({progress_percent}%)")
                    video_path = os.path.join(input_folder, video_file)

                    memory_info = psutil.virtual_memory()
                    self.log.emit(f"Memory usage: {memory_info.percent}%")
                    if memory_info.percent > 90:
                        self.log.emit("High memory usage, cleaning up...")
                        gc.collect()

                    video = VideoFileClip(video_path)
                    clips = []
                    try:
                        self.log.emit(f"Input dimensions: width={video.w}, height={video.h}")

                        crop_width = video.w - left_space - right_space
                        crop_height = video.h - top_space - bottom_space
                        if crop_width <= 0 or crop_height <= 0:
                            self.error.emit(f"Invalid cropping dimensions for {video_file}: width={crop_width}, height={crop_height}")
                            self.log.emit(f"Error: Invalid cropping dimensions: width={crop_width}, height={crop_height}")
                            continue

                        self.log.emit(f"Cropping: x1={left_space}, y1={top_space}, x2={video.w - right_space}, y2={video.h - bottom_space}")
                        video = crop(video, x1=left_space, y1=top_space, x2=video.w - right_space, y2=video.h - bottom_space)
                        self.log.emit(f"Cropped dimensions: width={video.w}, height={video.h}")

                        if speed != 1.0:
                            self.log.emit(f"Applying speed factor: {speed}")
                            video = speedx(video, factor=speed)

                        if brightness != 1.0:
                            self.log.emit(f"Applying brightness: {brightness}")
                            video = colorx(video, factor=brightness)
                        if contrast != 1.0:
                            self.log.emit(f"Applying contrast: {contrast}")
                            video = gamma_corr(video, gamma=contrast)

                        if flip_option == "Horizontal":
                            self.log.emit(f"Applying horizontal flip")
                            video = mirror_x(video)
                        elif flip_option == "Vertical":
                            self.log.emit(f"Applying vertical flip")
                            video = mirror_y(video)

                        if aspect_ratio != "Original":
                            try:
                                if aspect_ratio == "16:9":
                                    target_ratio = 16 / 9
                                elif aspect_ratio == "4:3":
                                    target_ratio = 4 / 3
                                elif aspect_ratio == "1:1":
                                    target_ratio = 1 / 1
                                else:
                                    raise ValueError(f"Unknown aspect ratio: {aspect_ratio}")

                                current_ratio = video.w / video.h
                                if abs(current_ratio - target_ratio) > 0.01:
                                    new_width = int(video.h * target_ratio)
                                    new_height = video.h
                                    if new_width <= 0 or new_height <= 0:
                                        raise ValueError(f"Invalid dimensions: width={new_width}, height={new_height}")
                                    self.log.emit(f"Resizing to {aspect_ratio}: width={new_width}, height={new_height}")
                                    video = resize(video, (new_width, new_height))
                                else:
                                    self.log.emit(f"Aspect ratio {aspect_ratio} matches, skipping resize")
                            except Exception as e:
                                self.error.emit(f"Failed to apply aspect ratio for {video_file}: {str(e)}")
                                self.log.emit(f"Error: Failed to apply aspect ratio: {str(e)}")
                                continue

                        self.log.emit(f"Final video dimensions: width={video.w}, height={video.h}")

                        clips = [video]
                        new_width = video.w + left_space + right_space
                        new_height = video.h + top_space + bottom_space

                        try:
                            opacity = float(self.editor.opacity_selector.currentText())
                        except ValueError:
                            opacity = 0.5
                            self.log.emit("Warning: Invalid opacity, defaulting to 0.5")

                        if self.editor.selected_color:
                            rgb = self.editor.selected_color.getRgb()[:3]
                            self.log.emit(f"Applying tint color {rgb} with opacity {opacity}")
                            overlay = ColorClip(size=(video.w, video.h), color=rgb).set_opacity(opacity).set_duration(video.duration)
                            clips.append(overlay)

                        if self.editor.top_image_path:
                            top_img = ImageClip(self.editor.top_image_path).set_duration(video.duration).resize(width=video.w)
                            top_img = top_img.set_position(("center", 0))
                            clips.append(top_img)

                        if self.editor.bottom_image_path:
                            bottom_img = ImageClip(self.editor.bottom_image_path).set_duration(video.duration).resize(width=video.w)
                            bottom_img = bottom_img.set_position(("center", video.h + top_space))
                            clips.append(bottom_img)

                        if self.editor.left_image_path:
                            left_img = ImageClip(self.editor.left_image_path).set_duration(video.duration).resize(height=video.h)
                            left_img = left_img.set_position((0, top_space))
                            clips.append(left_img)

                        if self.editor.right_image_path:
                            right_img = ImageClip(self.editor.right_image_path).set_duration(video.duration).resize(height=video.h)
                            right_img = right_img.set_position((video.w + left_space, top_space))
                            clips.append(right_img)

                        if self.editor.logo_path:
                            try:
                                logo_size = float(self.editor.logo_size_selector.currentText().replace("%", "")) / 100
                                logo_position = self.editor.logo_position_selector.currentText().lower()
                                logo_img = ImageClip(self.editor.logo_path).set_duration(video.duration)
                                logo_img = logo_img.resize(width=int(video.w * logo_size))
                                
                                position_map = {
                                    "top left": (70, -10),
                                    "top center": ("center", 10),
                                    "top right": (new_width - logo_img.w - 10, 10),
                                    "left center": (10, new_height / 2 - logo_img.h / 2),
                                    "center": ("center", "center"),
                                    "right center": (new_width - logo_img.w - 10, new_height / 2 - logo_img.h / 2),
                                    "bottom left": (15, new_height - logo_img.h - 15),
                                    "bottom center": ("center", new_height - logo_img.h - 10),
                                    "bottom right": (new_width - logo_img.w - 10, new_height - logo_img.h - 10)
                                }
                                logo_pos = position_map.get(logo_position, ("center", "center"))
                                
                                self.log.emit(f"Applying logo: size={logo_size*100}%, position={logo_position}")
                                logo_img = logo_img.set_position(logo_pos)
                                clips.append(logo_img)
                            except Exception as e:
                                self.error.emit(f"Failed to apply logo for {video_file}: {str(e)}")
                                self.log.emit(f"Error: Failed to apply logo: {str(e)}")
                                continue

                        text = self.editor.text_input.text()
                        if text:
                            try:
                                text_size = int(self.editor.text_size_selector.currentText().replace("px", ""))
                                text_color = self.editor.text_color.name() if self.editor.text_color else "white"
                                text_position = self.editor.text_position_selector.currentText().lower()

                                position_map = {
                                    "top left": (15, 15),
                                    "top center": ("center", 10),
                                    "top right": (new_width - 100, 10),
                                    "left center": (10, new_height / 2 - text_size / 2),
                                    "center": ("center", "center"),
                                    "right center": (new_width - 100, new_height / 2 - text_size / 2),
                                    "bottom left": (15, new_height - text_size - 15),
                                    "bottom center": ("center", new_height - text_size - 10),
                                    "bottom right": (new_width - 100, new_height - text_size - 10)
                                }
                                moviepy_position = position_map.get(text_position, ("center", "center"))

                                self.log.emit(f"Applying text overlay: '{text}'")
                                text_clip = TextClip(
                                    text, 
                                    fontsize=text_size, 
                                    color=text_color,
                                    font="Arial",
                                    method="label"
                                ).set_position(moviepy_position).set_duration(video.duration)
                                clips.append(text_clip)
                                text_clip.close()
                            except Exception as e:
                                self.error.emit(f"Failed to apply text overlay for {video_file}: {str(e)}")
                                self.log.emit(f"Error: Failed to apply text overlay: {str(e)}")
                                continue

                        final = CompositeVideoClip(clips, size=(new_width, new_height))

                        if self.editor.audio_path:
                            try:
                                modified_audio_path = self.modify_audio(
                                    self.editor.audio_path,
                                    pitch=voice_pitch,
                                    speed=voice_speed,
                                    volume=voice_volume
                                )
                                new_audio = AudioFileClip(modified_audio_path).subclip(0, final.duration)
                                self.log.emit(f"Applied modified audio from {modified_audio_path}")
                                final = final.set_audio(new_audio)
                                new_audio.close()
                                try:
                                    os.remove(modified_audio_path)
                                    self.log.emit(f"Cleaned up temp audio: {modified_audio_path}")
                                except Exception as ex:
                                    self.log.emit(f"Warning: Failed to clean up {modified_audio_path}: {str(ex)}")
                            except Exception as e:
                                self.log.emit(f"Warning: Skipping audio due to error: {str(e)}")

                        filename = os.path.basename(video_path).rsplit('.', 1)[0] + "_edited.mp4"
                        output_path = os.path.join(output_folder, filename)

                        self.log.emit(f"Writing output to {output_path}")
                        max_retries = 3
                        for attempt in range(max_retries):
                            try:
                                final.write_videofile(output_path, threads=threads, logger=None, temp_audiofile=f"temp_audio_{i}.mp3")
                                self.log.emit(f"Saved: {output_path}")
                                break
                            except Exception as e:
                                if attempt < max_retries - 1:
                                    self.log.emit(f"Retry {attempt + 1}/{max_retries}: Failed to write: {str(e)}")
                                    time.sleep(1)
                                else:
                                    self.error.emit(f"Failed to write {video_file}: {str(e)}")
                                    self.log.emit(f"Error: Failed to write: {str(e)}")
                                    continue
                    finally:
                        video.close()
                        if 'final' in locals():
                            final.close()
                        for clip in clips:
                            clip.close()
                        temp_files = [f for f in os.listdir() if f.startswith("temp_audio_") or "TEMP_MPY" in f]
                        for temp_file in temp_files:
                            try:
                                os.remove(temp_file)
                                self.log.emit(f"Cleaned up temp file: {temp_file}")
                            except Exception as ex:
                                self.log.emit(f"Failed to clean up {temp_file}: {str(ex)}")
                        time.sleep(0.5)
                except Exception as e:
                    self.error.emit(f"Unexpected error with {video_file}: {str(e)}")
                    self.log.emit(f"Error: Unexpected error: {str(e)}")
                    continue

            self.progress.emit(100)
            self.finished.emit(f"{total_videos} videos processed.")
            self.log.emit(f"Completed: {total_videos} videos processed (100%)")

        except Exception as e:
            self.error.emit(f"Processing error: {str(e)}")
            self.log.emit(f"Error: Processing error: {str(e)}")

class PreviewProcessor(QThread):
    finished = pyqtSignal(np.ndarray)
    error = pyqtSignal(str)

    def __init__(self, editor):
        super().__init__()
        self.editor = editor

    def run(self):
        try:
            input_folder = self.editor.video_path
            video_files = [f for f in os.listdir(input_folder) if f.lower().endswith(('.mp4', '.avi', '.mov'))]
            if not video_files:
                self.error.emit("No video files found.")
                return

            video_path = os.path.join(input_folder, video_files[0])
            video = VideoFileClip(video_path)
            try:
                top_space = int(self.editor.top_space_input.text() or "0")
                bottom_space = int(self.editor.bottom_space_input.text() or "0")
                left_space = int(self.editor.left_space_input.text() or "0")
                right_space = int(self.editor.right_space_input.text() or "0")
                speed = float(self.editor.speed_selector.currentText())
                brightness = float(self.editor.brightness_selector.currentText())
                contrast = float(self.editor.contrast_selector.currentText())
                aspect_ratio = self.editor.aspect_ratio_selector.currentText()
                flip_option = self.editor.flip_selector.currentText()

                crop_width = video.w - left_space - right_space
                crop_height = video.h - top_space - bottom_space
                if crop_width <= 0 or crop_height <= 0:
                    self.error.emit(f"Invalid cropping dimensions: width={crop_width}, height={crop_height}")
                    return

                video = crop(video, x1=left_space, y1=top_space, x2=video.w - right_space, y2=video.h - bottom_space)

                if speed != 1.0:
                    video = speedx(video, factor=speed)

                if brightness != 1.0:
                    video = colorx(video, factor=brightness)
                if contrast != 1.0:
                    video = gamma_corr(video, gamma=contrast)

                if flip_option == "Horizontal":
                    video = mirror_x(video)
                elif flip_option == "Vertical":
                    video = mirror_y(video)

                if aspect_ratio != "Original":
                    if aspect_ratio == "16:9":
                        target_ratio = 16 / 9
                    elif aspect_ratio == "4:3":
                        target_ratio = 4 / 3
                    elif aspect_ratio == "1:1":
                        target_ratio = 1 / 1
                    else:
                        raise ValueError(f"Unknown aspect ratio: {aspect_ratio}")

                    current_ratio = video.w / video.h
                    if abs(current_ratio - target_ratio) > 0.01:
                        new_width = int(video.h * target_ratio)
                        new_height = video.h
                        if new_width <= 0 or new_height <= 0:
                            raise ValueError(f"Invalid dimensions: width={new_width}, height={new_height}")
                        video = resize(video, (new_width, new_height))

                clips = [video]
                new_width = video.w + left_space + right_space
                new_height = video.h + top_space + bottom_space

                try:
                    opacity = float(self.editor.opacity_selector.currentText())
                except ValueError:
                    opacity = 0.5

                if self.editor.selected_color:
                    rgb = self.editor.selected_color.getRgb()[:3]
                    overlay = ColorClip(size=(video.w, video.h), color=rgb).set_opacity(opacity).set_duration(video.duration)
                    clips.append(overlay)

                if self.editor.top_image_path:
                    top_img = ImageClip(self.editor.top_image_path).set_duration(video.duration).resize(width=video.w)
                    top_img = top_img.set_position(("center", 0))
                    clips.append(top_img)

                if self.editor.bottom_image_path:
                    bottom_img = ImageClip(self.editor.bottom_image_path).set_duration(video.duration).resize(width=video.w)
                    bottom_img = bottom_img.set_position(("center", video.h + top_space))
                    clips.append(bottom_img)

                if self.editor.left_image_path:
                    left_img = ImageClip(self.editor.left_image_path).set_duration(video.duration).resize(height=video.h)
                    left_img = left_img.set_position((0, top_space))
                    clips.append(left_img)

                if self.editor.right_image_path:
                    right_img = ImageClip(self.editor.right_image_path).set_duration(video.duration).resize(height=video.h)
                    right_img = right_img.set_position((video.w + left_space, top_space))
                    clips.append(right_img)

                if self.editor.logo_path:
                    logo_size = float(self.editor.logo_size_selector.currentText().replace("%", "")) / 100
                    logo_position = self.editor.logo_position_selector.currentText().lower()
                    logo_img = ImageClip(self.editor.logo_path).set_duration(video.duration)
                    logo_img = logo_img.resize(width=int(video.w * logo_size))
                    
                    position_map = {
                        "top left": (70, -10),
                        "top center": ("center", 10),
                        "top right": (new_width - logo_img.w - 10, 10),
                        "left center": (10, new_height / 2 - logo_img.h / 2),
                        "center": ("center", "center"),
                        "right center": (new_width - logo_img.w - 10, new_height / 2 - logo_img.h / 2),
                        "bottom left": (15, new_height - logo_img.h - 15),
                        "bottom center": ("center", new_height - logo_img.h - 10),
                        "bottom right": (new_width - logo_img.w - 10, new_height - logo_img.h - 10)
                    }
                    logo_pos = position_map.get(logo_position, ("center", "center"))
                    logo_img = logo_img.set_position(logo_pos)
                    clips.append(logo_img)

                text = self.editor.text_input.text()
                if text:
                    text_size = int(self.editor.text_size_selector.currentText().replace("px", ""))
                    text_color = self.editor.text_color.name() if self.editor.text_color else "white"
                    text_position = self.editor.text_position_selector.currentText().lower()

                    position_map = {
                        "top left": (15, 15),
                        "top center": ("center", 10),
                        "top right": (new_width - 100, 10),
                        "left center": (10, new_height / 2 - text_size / 2),
                        "center": ("center", "center"),
                        "right center": (new_width - left_space - 100, new_height / 2 - text_size / 2),
                        "bottom left": (15, new_height - text_size - 15),
                        "bottom center": ("center", new_height - text_size - 10),
                        "bottom right": (new_width - 100, new_height - text_size - 10)
                    }
                    moviepy_position = position_map.get(text_position, ("center", "center"))

                    text_clip = TextClip(
                        text, 
                        fontsize=text_size, 
                        color=text_color,
                        font="Arial",
                        method="label"
                    ).set_position(moviepy_position).set_duration(video.duration)
                    clips.append(text_clip)
                    text_clip.close()

                final = CompositeVideoClip(clips, size=(new_width, new_height))
                frame = final.get_frame(1)
                self.finished.emit(frame)
            finally:
                video.close()
                if 'final' in locals():
                    final.close()
                for clip in clips:
                    clip.close()
        except Exception as e:
            self.error.emit(f"Preview error: {str(e)}")

class VideoEditor(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Video Editor - Advanced with Logo, Flip, Voice Edit, and Live Preview")
        self.resize(600, 500)

        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self._start_preview_worker)

        layout = QVBoxLayout()

        tabs = QTabWidget()
        layout.addWidget(tabs)

        input_tab = QWidget()
        input_layout = QVBoxLayout()

        video_layout = QHBoxLayout()
        self.video_label = QLabel("No video folder selected")
        self.video_button = QPushButton("Choose Video Folder")
        self.video_button.clicked.connect(self.choose_video_folder)
        video_layout.addWidget(self.video_label)
        video_layout.addWidget(self.video_button)
        input_layout.addLayout(video_layout)

        folder_layout = QHBoxLayout()
        self.folder_label = QLabel("No output folder selected")
        self.folder_button = QPushButton("Choose Output Folder")
        self.folder_button.clicked.connect(self.choose_folder)
        folder_layout.addWidget(self.folder_label)
        folder_layout.addWidget(self.folder_button)
        input_layout.addLayout(folder_layout)

        top_image_layout = QHBoxLayout()
        self.top_image_label = QLabel("No top image selected")
        self.top_image_button = QPushButton("Choose Top Image")
        self.top_image_button.clicked.connect(self.choose_top_image)
        top_image_layout.addWidget(self.top_image_label)
        top_image_layout.addWidget(self.top_image_button)
        input_layout.addLayout(top_image_layout)

        bottom_image_layout = QHBoxLayout()
        self.bottom_image_label = QLabel("No bottom image selected")
        self.bottom_image_button = QPushButton("Choose Bottom Image")
        self.bottom_image_button.clicked.connect(self.choose_bottom_image)
        bottom_image_layout.addWidget(self.bottom_image_label)
        bottom_image_layout.addWidget(self.bottom_image_button)
        input_layout.addLayout(bottom_image_layout)

        left_image_layout = QHBoxLayout()
        self.left_image_label = QLabel("No left image selected")
        self.left_image_button = QPushButton("Choose Left Image")
        self.left_image_button.clicked.connect(self.choose_left_image)
        left_image_layout.addWidget(self.left_image_label)
        left_image_layout.addWidget(self.left_image_button)
        input_layout.addLayout(left_image_layout)

        right_image_layout = QHBoxLayout()
        self.right_image_label = QLabel("No right image selected")
        self.right_image_button = QPushButton("Choose Right Image")
        self.right_image_button.clicked.connect(self.choose_right_image)
        right_image_layout.addWidget(self.right_image_label)
        right_image_layout.addWidget(self.right_image_button)
        input_layout.addLayout(right_image_layout)

        audio_layout = QHBoxLayout()
        self.audio_label = QLabel("No audio selected")
        self.audio_button = QPushButton("Choose Audio")
        self.audio_button.clicked.connect(self.choose_audio)
        audio_layout.addWidget(self.audio_label)
        audio_layout.addWidget(self.audio_button)
        input_layout.addLayout(audio_layout)

        top_space_layout = QHBoxLayout()
        self.top_space_input = QLineEdit()
        self.top_space_input.setPlaceholderText("Top space in pixels")
        self.top_space_input.textChanged.connect(self.schedule_preview_update)
        top_space_layout.addWidget(self.top_space_input)
        input_layout.addLayout(top_space_layout)

        bottom_space_layout = QHBoxLayout()
        self.bottom_space_input = QLineEdit()
        self.bottom_space_input.setPlaceholderText("Bottom space in pixels")
        self.bottom_space_input.textChanged.connect(self.schedule_preview_update)
        bottom_space_layout.addWidget(self.bottom_space_input)
        input_layout.addLayout(bottom_space_layout)

        left_space_layout = QHBoxLayout()
        self.left_space_input = QLineEdit()
        self.left_space_input.setPlaceholderText("Left space in pixels")
        self.left_space_input.textChanged.connect(self.schedule_preview_update)
        left_space_layout.addWidget(self.left_space_input)
        input_layout.addLayout(left_space_layout)

        right_space_layout = QHBoxLayout()
        self.right_space_input = QLineEdit()
        self.right_space_input.setPlaceholderText("Right space in pixels")
        self.right_space_input.textChanged.connect(self.schedule_preview_update)
        right_space_layout.addWidget(self.right_space_input)
        input_layout.addLayout(right_space_layout)

        input_layout.addStretch()
        input_tab.setLayout(input_layout)
        tabs.addTab(input_tab, "Input")

        video_adjustments_tab = QWidget()
        video_adjustments_layout = QVBoxLayout()

        aspect_ratio_layout = QHBoxLayout()
        self.aspect_ratio_label = QLabel("Select Aspect Ratio:")
        self.aspect_ratio_selector = QComboBox()
        aspect_ratios = ["Original", "16:9", "4:3", "1:1"]
        self.aspect_ratio_selector.addItems(aspect_ratios)
        self.aspect_ratio_selector.setToolTip("Choose the aspect ratio for the output video")
        self.aspect_ratio_selector.currentIndexChanged.connect(self.schedule_preview_update)
        aspect_ratio_layout.addWidget(self.aspect_ratio_label)
        aspect_ratio_layout.addWidget(self.aspect_ratio_selector)
        video_adjustments_layout.addLayout(aspect_ratio_layout)

        brightness_layout = QHBoxLayout()
        self.brightness_label = QLabel("Select Brightness:")
        self.brightness_selector = QComboBox()
        brightness_options = ["1.0", "1.1", "1.2", "1.3", "1.4", "1.5"]
        self.brightness_selector.addItems(brightness_options)
        self.brightness_selector.currentIndexChanged.connect(self.schedule_preview_update)
        brightness_layout.addWidget(self.brightness_label)
        brightness_layout.addWidget(self.brightness_selector)
        video_adjustments_layout.addLayout(brightness_layout)

        contrast_layout = QHBoxLayout()
        self.contrast_label = QLabel("Select Contrast:")
        self.contrast_selector = QComboBox()
        contrast_options = ["1.0", "1.1", "1.2", "1.3", "1.4", "1.5"]
        self.contrast_selector.addItems(contrast_options)
        self.contrast_selector.currentIndexChanged.connect(self.schedule_preview_update)
        contrast_layout.addWidget(self.contrast_label)
        contrast_layout.addWidget(self.contrast_selector)
        video_adjustments_layout.addLayout(contrast_layout)

        flip_layout = QHBoxLayout()
        self.flip_label = QLabel("Select Flip:")
        self.flip_selector = QComboBox()
        flip_options = ["None", "Horizontal", "Vertical"]
        self.flip_selector.addItems(flip_options)
        self.flip_selector.setToolTip("Choose to flip the video horizontally or vertically")
        self.flip_selector.currentIndexChanged.connect(self.schedule_preview_update)
        flip_layout.addWidget(self.flip_label)
        flip_layout.addWidget(self.flip_selector)
        video_adjustments_layout.addLayout(flip_layout)

        speed_layout = QHBoxLayout()
        self.speed_label = QLabel("Select Speed Factor:")
        self.speed_selector = QComboBox()
        speed_options = ["0.25", "0.5", "0.75", "1.0", "1.5", "2.0", "3.0", "4.0"]
        self.speed_selector.addItems(speed_options)
        self.speed_selector.currentIndexChanged.connect(self.schedule_preview_update)
        speed_layout.addWidget(self.speed_label)
        speed_layout.addWidget(self.speed_selector)
        video_adjustments_layout.addLayout(speed_layout)

        opacity_layout = QHBoxLayout()
        self.opacity_label = QLabel("Select Opacity:")
        self.opacity_selector = QComboBox()
        opacity_options = ["0.0", "0.2", "0.4", "0.5", "0.6", "0.8", "1.0"]
        self.opacity_selector.addItems(opacity_options)
        self.opacity_selector.currentIndexChanged.connect(self.schedule_preview_update)
        opacity_layout.addWidget(self.opacity_label)
        opacity_layout.addWidget(self.opacity_selector)
        video_adjustments_layout.addLayout(opacity_layout)

        color_button_layout = QHBoxLayout()
        self.color_button = QPushButton("Choose Tint Color")
        self.color_button.clicked.connect(self.choose_color)
        color_button_layout.addWidget(self.color_button)
        video_adjustments_layout.addLayout(color_button_layout)

        video_adjustments_layout.addStretch()
        video_adjustments_tab.setLayout(video_adjustments_layout)
        tabs.addTab(video_adjustments_tab, "Adjustments")

        text_audio_tab = QWidget()
        text_audio_layout = QVBoxLayout()

        text_layout = QHBoxLayout()
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Text overlay")
        self.text_input.textChanged.connect(self.schedule_preview_update)
        text_layout.addWidget(self.text_input)
        text_audio_layout.addLayout(text_layout)

        text_position_layout = QHBoxLayout()
        self.text_position_label = QLabel("Text Position:")
        self.text_position_selector = QComboBox()
        positions = [
            "top left", "top center", "top right",
            "left center", "center", "right center",
            "bottom left", "bottom center", "bottom right"
        ]
        self.text_position_selector.addItems(positions)
        self.text_position_selector.setToolTip("Choose where the text overlay appears on the video")
        self.text_position_selector.currentIndexChanged.connect(self.schedule_preview_update)
        text_position_layout.addWidget(self.text_position_label)
        text_position_layout.addWidget(self.text_position_selector)
        text_audio_layout.addLayout(text_position_layout)

        text_size_layout = QHBoxLayout()
        self.text_size_label = QLabel("Select Text Size:")
        self.text_size_selector = QComboBox()
        text_size_options = ["10px", "20px", "30px", "40px", "50px", "60px", "70px", "80px"]
        self.text_size_selector.addItems(text_size_options)
        self.text_size_selector.currentIndexChanged.connect(self.schedule_preview_update)
        text_size_layout.addWidget(self.text_size_label)
        text_size_layout.addWidget(self.text_size_selector)
        text_audio_layout.addLayout(text_size_layout)

        text_color_layout = QHBoxLayout()
        self.text_color_button = QPushButton("Choose Text Color")
        self.text_color_button.clicked.connect(self.choose_text_color)
        text_color_layout.addWidget(self.text_color_button)
        text_audio_layout.addLayout(text_color_layout)

        logo_layout = QHBoxLayout()
        self.logo_label = QLabel("No logo selected")
        self.logo_button = QPushButton("Choose Logo")
        self.logo_button.clicked.connect(self.choose_logo)
        logo_layout.addWidget(self.logo_label)
        logo_layout.addWidget(self.logo_button)
        text_audio_layout.addLayout(logo_layout)

        logo_position_layout = QHBoxLayout()
        self.logo_position_label = QLabel("Logo Position:")
        self.logo_position_selector = QComboBox()
        self.logo_position_selector.addItems(positions)
        self.logo_position_selector.setToolTip("Choose where the logo appears on the video")
        self.logo_position_selector.currentIndexChanged.connect(self.schedule_preview_update)
        logo_position_layout.addWidget(self.logo_position_label)
        logo_position_layout.addWidget(self.logo_position_selector)
        text_audio_layout.addLayout(logo_position_layout)

        logo_size_layout = QHBoxLayout()
        self.logo_size_label = QLabel("Logo Size:")
        self.logo_size_selector = QComboBox()
        logo_size_options = ["10%", "20%", "30%", "40%", "50%"]
        self.logo_size_selector.addItems(logo_size_options)
        self.logo_size_selector.currentIndexChanged.connect(self.schedule_preview_update)
        logo_size_layout.addWidget(self.logo_size_label)
        logo_size_layout.addWidget(self.logo_size_selector)
        text_audio_layout.addLayout(logo_size_layout)

        voice_pitch_layout = QHBoxLayout()
        self.voice_pitch_label = QLabel("Voice Pitch (semitones):")
        self.voice_pitch_selector = QComboBox()
        voice_pitch_options = ["-12", "-6", "-3", "0", "3", "6", "12"]
        self.voice_pitch_selector.addItems(voice_pitch_options)
        self.voice_pitch_selector.setToolTip("Adjust the pitch of the audio (positive for higher, negative for lower)")
        voice_pitch_layout.addWidget(self.voice_pitch_label)
        voice_pitch_layout.addWidget(self.voice_pitch_selector)
        text_audio_layout.addLayout(voice_pitch_layout)

        voice_speed_layout = QHBoxLayout()
        self.voice_speed_label = QLabel("Voice Speed:")
        self.voice_speed_selector = QComboBox()
        voice_speed_options = ["0.5", "0.75", "1.0", "1.25", "1.5", "2.0"]
        self.voice_speed_selector.addItems(voice_speed_options)
        self.voice_speed_selector.setToolTip("Adjust the speed of the audio")
        voice_speed_layout.addWidget(self.voice_speed_label)
        voice_speed_layout.addWidget(self.voice_speed_selector)
        text_audio_layout.addLayout(voice_speed_layout)

        voice_volume_layout = QHBoxLayout()
        self.voice_volume_label = QLabel("Voice Volume (dB):")
        self.voice_volume_selector = QComboBox()
        voice_volume_options = ["-6", "-3", "0", "3", "6"]
        self.voice_volume_selector.addItems(voice_volume_options)
        self.voice_volume_selector.setToolTip("Adjust the volume of the audio (positive to increase, negative to decrease)")
        voice_volume_layout.addWidget(self.voice_volume_label)
        voice_volume_layout.addWidget(self.voice_volume_selector)
        text_audio_layout.addLayout(voice_volume_layout)

        text_audio_layout.addStretch()
        text_audio_tab.setLayout(text_audio_layout)
        tabs.addTab(text_audio_tab, "Text & Audio")

        processing_tab = QWidget()
        processing_layout = QVBoxLayout()

        cpu_layout = QHBoxLayout()
        self.cpu_label = QLabel("Choose CPU Cores:")
        self.cpu_selector = QComboBox()
        cpu_count = multiprocessing.cpu_count()
        for i in range(1, cpu_count + 1):
            self.cpu_selector.addItem(str(i))
        cpu_layout.addWidget(self.cpu_label)
        cpu_layout.addWidget(self.cpu_selector)
        processing_layout.addLayout(cpu_layout)

        output_panel_layout = QVBoxLayout()
        self.output_panel_label = QLabel("Processing Log:")
        self.output_panel = QTextEdit()
        self.output_panel.setReadOnly(True)
        self.output_panel.setPlaceholderText("Processing details will appear here...")
        self.output_panel.setMinimumHeight(250)
        output_panel_layout.addWidget(self.output_panel_label)
        output_panel_layout.addWidget(self.output_panel)
        processing_layout.addLayout(output_panel_layout)

        self.status_label = QLabel("")
        processing_layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(800)
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setVisible(False)
        processing_layout.addWidget(self.progress_bar)

        button_layout = QHBoxLayout()
        self.process_button = QPushButton("Process Video")
        self.process_button.clicked.connect(self.process_video)
        button_layout.addWidget(self.process_button)

        self.reset_button = QPushButton("Reset History")
        self.reset_button.clicked.connect(self.reset_history)
        button_layout.addWidget(self.reset_button)

        processing_layout.addLayout(button_layout)

        processing_layout.addStretch()
        processing_tab.setLayout(processing_layout)
        tabs.addTab(processing_tab, "Processing")

        preview_tab = QWidget()
        preview_layout = QVBoxLayout()

        self.preview_label = QLabel("")
        self.preview_label.setMinimumSize(400, 300)
        self.preview_label.setScaledContents(True)
        preview_layout.addWidget(self.preview_label)

        preview_layout.addStretch()
        preview_tab.setLayout(preview_layout)
        tabs.addTab(preview_tab, "Preview")

        self.setLayout(layout)

        self.video_path = None
        self.audio_path = None
        self.top_image_path = None
        self.bottom_image_path = None
        self.left_image_path = None
        self.right_image_path = None
        self.logo_path = None
        self.selected_color = None
        self.text_color = None

        self.apply_styles()

    def apply_styles(self):
        self.setStyleSheet("""
            QWidget { background-color: #1b1b2f; color: #eaeaea; font-family: 'Segoe UI'; font-size: 13px; }
            QLabel { color: #ffeb3b; }
            QPushButton {
                background-color: #00bcd4; color: #ffffff;
                border: 1px solid #00acc1; padding: 6px; border-radius: 5px;
            }
            QPushButton:hover { background-color: #26c6da; }
            QPushButton:pressed { background-color: #0097a7; }
            QLineEdit {
                background-color: #4a148c; color: #ffffff;
                border: 1px solid #7b1fa2; padding: 5px; border-radius: 4px;
            }
            QLineEdit:focus { border: 1px solid #d500f9; }
            QComboBox {
                background-color: #2e7d32; color: #ffffff;
                border: 1px solid #388e3c; padding: 5px; border-radius: 4px;
            }
            QComboBox:focus { border: 1px solid #66bb6a; }
            QComboBox QAbstractItemView {
                background-color: #1b5e20; color: #ffffff;
                selection-background-color: #66bb6a; selection-color: #000000;
            }
            QProgressBar {
                background-color: #263238;
                border: 1px solid #37474f; height: 15px;
                border-radius: 5px; text-align: center;
            }
            QProgressBar::chunk { background-color: #ff5722; width: 10px; }
            QTextEdit {
                background-color: #263238; color: #ffffff;
                border: 1px solid #37474f; padding: 5px; border-radius: 4px;
            }
            QTabWidget::pane {
                border: 1px solid #37474f;
                background-color: #263238;
            }
            QTabBar::tab {
                background-color: #1b1b2f;
                color: #eaeaea;
                min-width: 82px;
                max-width: 90px;
                padding: 8px 30px;
                border: 1px solid #37474f;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background-color: #263238;
                color: #ffeb3b;
            }
            QTabBar::tab:hover {
                background-color: #37474f;
            }
        """)

    def reset_history(self):
        """Reset the processing history and UI elements."""
        self.output_panel.clear()
        self.output_panel.append("Processing history cleared.")
        self.status_label.setText("")
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if folder:
            self.folder_label.setText(folder)

    def choose_video_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Video Folder")
        if folder:
            self.video_path = folder
            self.video_label.setText(f"Folder: {folder}")
            self.schedule_preview_update()

    def choose_top_image(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Top Image", "", "Image Files (*.png *.jpg *.jpeg)")
        if file:
            self.top_image_path = file
            self.top_image_label.setText(file)
            self.schedule_preview_update()

    def choose_bottom_image(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Bottom Image", "", "Image Files (*.png *.jpg *.jpeg)")
        if file:
            self.bottom_image_path = file
            self.bottom_image_label.setText(file)
            self.schedule_preview_update()

    def choose_left_image(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Left Image", "", "Image Files (*.png *.jpg *.jpeg)")
        if file:
            self.left_image_path = file
            self.left_image_label.setText(file)
            self.schedule_preview_update()

    def choose_right_image(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Right Image", "", "Image Files (*.png *.jpg *.jpeg)")
        if file:
            self.right_image_path = file
            self.right_image_label.setText(file)
            self.schedule_preview_update()

    def choose_audio(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Audio File", "", "Audio Files (*.mp3 *.wav)")
        if file:
            if any(c in '#%<>|*?' for c in file):
                self.status_label.setText("Warning: Avoid special characters (#%<>|*?) in audio file names")
            if not os.path.isfile(file):
                self.status_label.setText(f"Error: Audio file not found: {file}")
                self.audio_label.setText("No audio selected")
                return
            if not os.access(file, os.R_OK):
                self.status_label.setText(f"Error: No read permission for audio file: {file}")
                self.audio_label.setText("No audio selected")
                return
            self.audio_path = file
            self.audio_label.setText(file)
            self.status_label.setText(f"Selected audio: {file}")

    def choose_logo(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select Logo Image", "", "Image Files (*.png *.jpg *.jpeg)")
        if file:
            self.logo_path = file
            self.logo_label.setText(file)
            self.schedule_preview_update()

    def choose_color(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self.selected_color = color
            self.color_button.setText(f"Color: {color.name()}")
            self.schedule_preview_update()
        else:
            self.selected_color = None
            self.color_button.setText("Choose Tint Color")

    def choose_text_color(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self.text_color = color
            self.text_color_button.setText(f"Text Color: {color.name()}")
            self.schedule_preview_update()
        else:
            self.text_color = None
            self.text_color_button.setText("Choose Text Color")

    def process_video(self):
        if not self.video_path:
            self.status_label.setText("Please select a video folder!")
            self.output_panel.append("Error: Please select a video folder!")
            return

        if not self.audio_path:
            self.output_panel.append("Warning: No audio file selected, proceeding without audio.")

        self.status_label.setText("Processing videos...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.output_panel.clear()
        self.output_panel.append("Starting video processing...")
        self.reset_button.setEnabled(False)

        self.worker = VideoProcessor(self)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.finished.connect(self.on_processing_finished)
        self.worker.error.connect(self.on_processing_error)
        self.worker.log.connect(self.output_panel.append)
        self.worker.start()

    def schedule_preview_update(self):
        if self.video_path:
            self.preview_timer.start(500)

    def _start_preview_worker(self):
        if not self.video_path:
            self.preview_label.setText("Please select a video folder!")
            return

        self.preview_label.setText("Updating preview...")
        self.preview_worker = PreviewProcessor(self)
        self.preview_worker.finished.connect(self.display_preview)
        self.preview_worker.error.connect(self.on_preview_error)
        self.preview_worker.start()

    def display_preview(self, frame):
        height, width, channel = frame.shape
        bytes_per_line = 3 * width
        q_image = QImage(frame.data, width, height, bytes_per_line, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(q_image)
        self.preview_label.setPixmap(pixmap.scaled(self.preview_label.size(), Qt.KeepAspectRatio))
        self.preview_label.setText("")

    def on_preview_error(self, message):
        self.preview_label.setText(f"Error: {message}")

    def on_processing_finished(self, message):
        self.status_label.setText("Processing complete!")
        self.progress_bar.setVisible(False)
        self.output_panel.append(f"Finished: {message}")
        self.reset_button.setEnabled(True)

    def on_processing_error(self, message):
        self.status_label.setText(f"Error: {message}")
        self.progress_bar.setVisible(False)
        self.output_panel.append(f"Error: {message}")
        self.reset_button.setEnabled(True)
        if "audio" in message.lower():
            self.status_label.setText(f"Audio error: {message}. Video saved without audio.")

# if __name__ == "__main__":
#     app = QApplication(sys.argv)
#     editor = VideoEditor()
#     editor.show()
#     sys.exit(app.exec_())