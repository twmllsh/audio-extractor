import os
import shutil
import subprocess
import sys
from pathlib import Path

import yt_dlp
from yt_dlp.utils import download_range_func
from PySide6.QtCore import QSettings, QThread, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

FORMAT_PRESETS = {
    "MP3 (320kbps 고음질)": ("mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
    "FLAC (무손실)": ("flac", ["-c:a", "flac"]),
    "WAV (무손실 비압축)": ("wav", ["-c:a", "pcm_s16le"]),
    "M4A / AAC (256kbps)": ("m4a", ["-c:a", "aac", "-b:a", "256k"]),
}


def is_url(text: str) -> bool:
    return text.startswith("http://") or text.startswith("https://")


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.isfile(candidate):
            return candidate
    return "ffmpeg"


class TimeSpinGroup(QHBoxLayout):
    """시 / 분 / 초를 각각 입력할 수 있는 스핀박스 그룹."""

    def __init__(self, hours: int = 0, minutes: int = 0, seconds: int = 0):
        super().__init__()
        self.setSpacing(4)

        self.hour_spin = QSpinBox()
        self.hour_spin.setRange(0, 99)
        self.hour_spin.setValue(hours)
        self.hour_spin.setFixedWidth(55)

        self.min_spin = QSpinBox()
        self.min_spin.setRange(0, 59)
        self.min_spin.setValue(minutes)
        self.min_spin.setFixedWidth(55)

        self.sec_spin = QSpinBox()
        self.sec_spin.setRange(0, 59)
        self.sec_spin.setValue(seconds)
        self.sec_spin.setFixedWidth(55)

        self.addWidget(self.hour_spin)
        self.addWidget(QLabel("시"))
        self.addWidget(self.min_spin)
        self.addWidget(QLabel("분"))
        self.addWidget(self.sec_spin)
        self.addWidget(QLabel("초"))

    def set_enabled(self, enabled: bool):
        self.hour_spin.setEnabled(enabled)
        self.min_spin.setEnabled(enabled)
        self.sec_spin.setEnabled(enabled)

    def to_seconds(self) -> float:
        return float(
            self.hour_spin.value() * 3600
            + self.min_spin.value() * 60
            + self.sec_spin.value()
        )

    def to_ms(self) -> int:
        return int(self.to_seconds() * 1000)

    def to_str(self) -> str:
        return f"{self.hour_spin.value():02d}:{self.min_spin.value():02d}:{self.sec_spin.value():02d}"


class QtYdlLogger:
    def __init__(self, log_signal):
        self.log_signal = log_signal

    def debug(self, msg):
        if not msg.startswith("[debug] "):
            self.log_signal.emit(msg)

    def info(self, msg):
        self.log_signal.emit(msg)

    def warning(self, msg):
        self.log_signal.emit(f"[경고] {msg}")

    def error(self, msg):
        self.log_signal.emit(f"[오류] {msg}")


class PreviewUrlWorker(QThread):
    resolved_signal = Signal(bool, str)

    def __init__(self, url: str):
        super().__init__()
        self.url = url

    def run(self):
        try:
            ydl_opts = {
                "format": "bestaudio/best",
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "extractor_args": {"youtube": {"player_client": ["android", "ios", "web"]}},
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.url, download=False)
                stream_url = info.get("url")
                if not stream_url:
                    raise ValueError("오디오 스트림 URL을 찾을 수 없습니다.")
                self.resolved_signal.emit(True, stream_url)
        except Exception as e:
            self.resolved_signal.emit(False, f"미리듣기 스트림을 가져오지 못했습니다:\n{e}")


class ExtractWorker(QThread):
    log_signal = Signal(str)
    finished_signal = Signal(bool, str)

    def __init__(
        self,
        source: str,
        output_dir: str,
        full_extract: bool,
        start_sec: float,
        end_sec: float,
        start_time: str,
        end_time: str,
        format_key: str,
    ):
        super().__init__()
        self.source = source.strip()
        self.output_dir = output_dir.strip()
        self.full_extract = full_extract
        self.start_sec = start_sec
        self.end_sec = end_sec
        self.start_time = start_time
        self.end_time = end_time
        self.format_key = format_key

    def run(self):
        ext, ffmpeg_audio_args = FORMAT_PRESETS[self.format_key]

        try:
            if is_url(self.source):
                self._extract_from_url(ext)
            else:
                self._extract_from_file(ext, ffmpeg_audio_args)
        except FileNotFoundError as e:
            self.finished_signal.emit(
                False,
                f"실행 파일을 찾을 수 없습니다: {e}\n"
                "FFmpeg가 설치되어 있는지 확인해주세요 (brew install ffmpeg).",
            )
        except Exception as e:
            self.finished_signal.emit(False, f"오류 발생: {e}")

    def _extract_from_file(self, ext: str, ffmpeg_audio_args: list[str]):
        input_path = Path(self.source)
        if not input_path.exists():
            self.finished_signal.emit(False, "입력 영상 파일을 찾을 수 없습니다.")
            return

        suffix = "" if self.full_extract else "_clip"
        output_path = Path(self.output_dir) / f"{input_path.stem}{suffix}.{ext}"

        cmd = [find_ffmpeg(), "-y"]
        if not self.full_extract:
            cmd.extend(["-ss", self.start_time, "-to", self.end_time])

        cmd.extend(["-i", str(input_path), "-vn", *ffmpeg_audio_args, str(output_path)])

        self.log_signal.emit(f"실행 명령어: {' '.join(cmd)}\n")
        self._run_process(cmd, f"추출 완료: {output_path}")

    def _extract_from_url(self, ext: str):
        output_template = str(Path(self.output_dir) / "%(title)s.%(ext)s")
        ffmpeg_path = find_ffmpeg()

        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": output_template,
            "noplaylist": True,
            "logger": QtYdlLogger(self.log_signal),
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": ext,
                    "preferredquality": "0",
                }
            ],
        }

        if os.path.isabs(ffmpeg_path):
            ydl_opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

        if not self.full_extract:
            ydl_opts["download_ranges"] = download_range_func(
                None, [(self.start_sec, self.end_sec)]
            )

        self.log_signal.emit(f"URL 오디오 추출 시작: {self.source}")
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([self.source])

        self.finished_signal.emit(True, f"URL 오디오 추출 완료 (저장 폴더: {self.output_dir})")

    def _run_process(self, cmd: list[str], success_msg: str):
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        for line in process.stdout:
            self.log_signal.emit(line.rstrip())

        return_code = process.wait()
        if return_code == 0:
            self.finished_signal.emit(True, success_msg)
        else:
            self.finished_signal.emit(
                False, f"작업이 실패했습니다 (종료 코드: {return_code}). 로그를 확인하세요."
            )


class DropLineEdit(QLineEdit):
    def __init__(self, placeholder: str = ""):
        super().__init__()
        self.setPlaceholderText(placeholder)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            local_path = urls[0].toLocalFile()
            if local_path:
                self.setText(local_path)
            else:
                self.setText(urls[0].toString())


class AudioExtractorWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("고음질 오디오 추출기 (파일 & 유튜브)")
        self.setMinimumWidth(640)
        self.settings = QSettings("AudioExtractor", "AudioExtractor")
        self.worker: ExtractWorker | None = None
        self.preview_worker: PreviewUrlWorker | None = None

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(1.0)

        self.preview_start_ms: int = 0
        self.preview_end_ms: int | None = None
        self._pending_seek_on_load: bool = False

        self.player.positionChanged.connect(self._on_player_position_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)

        self._init_ui()

    def _init_ui(self):
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        # 1. 입력 소스 (파일 또는 URL)
        layout.addWidget(QLabel("1. 영상 파일(드래그 앤 드롭) 또는 유튜브 URL"))
        source_row = QHBoxLayout()
        self.source_input = DropLineEdit(
            "영상 파일을 여기에 끌어다 놓거나 유튜브 URL을 붙여넣으세요"
        )
        browse_btn = QPushButton("파일 선택")
        browse_btn.clicked.connect(self._browse_file)
        source_row.addWidget(self.source_input)
        source_row.addWidget(browse_btn)
        layout.addLayout(source_row)

        # 2. 구간 지정 및 미리듣기
        section_header = QHBoxLayout()
        section_header.addWidget(QLabel("2. 추출 구간 설정"))
        self.full_extract_chk = QCheckBox("전체 구간 추출 (체크 해제 시 구간 지정)")
        self.full_extract_chk.setChecked(True)
        self.full_extract_chk.toggled.connect(self._on_full_extract_toggled)
        section_header.addStretch()
        section_header.addWidget(self.full_extract_chk)
        layout.addLayout(section_header)

        start_row = QHBoxLayout()
        start_row.addWidget(QLabel("시작 시간:"))
        self.start_group = TimeSpinGroup(0, 0, 0)
        start_row.addLayout(self.start_group)
        start_row.addStretch()
        layout.addLayout(start_row)

        end_row = QHBoxLayout()
        end_row.addWidget(QLabel("종료 시간:"))
        self.end_group = TimeSpinGroup(0, 1, 0)
        end_row.addLayout(self.end_group)
        end_row.addStretch()
        layout.addLayout(end_row)

        # 초기 상태: 전체 구간 추출 체크됨 -> 시분초 비활성화
        self._on_full_extract_toggled(True)

        preview_row = QHBoxLayout()
        self.preview_btn = QPushButton("▶ 구간 미리듣기")
        self.preview_btn.clicked.connect(self._start_preview)
        self.stop_preview_btn = QPushButton("■ 정지")
        self.stop_preview_btn.clicked.connect(self._stop_preview)
        preview_row.addWidget(self.preview_btn)
        preview_row.addWidget(self.stop_preview_btn)
        layout.addLayout(preview_row)

        # 3. 출력 포맷
        layout.addWidget(QLabel("3. 출력 음원 포맷"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(list(FORMAT_PRESETS.keys()))
        saved_format = self.settings.value("format_key", "")
        if saved_format in FORMAT_PRESETS:
            self.format_combo.setCurrentText(saved_format)
        layout.addWidget(self.format_combo)

        # 4. 저장 폴더
        layout.addWidget(QLabel("4. 저장 폴더"))
        out_row = QHBoxLayout()
        default_out = str(Path.home() / "Downloads")
        saved_out = str(self.settings.value("output_dir", default_out))
        self.output_input = QLineEdit(saved_out if os.path.isdir(saved_out) else default_out)
        out_btn = QPushButton("폴더 변경")
        out_btn.clicked.connect(self._browse_output_dir)
        out_row.addWidget(self.output_input)
        out_row.addWidget(out_btn)
        layout.addLayout(out_row)

        # 5. 실행 버튼
        self.extract_btn = QPushButton("오디오 추출 시작")
        self.extract_btn.setFixedHeight(40)
        self.extract_btn.clicked.connect(self._start_extraction)
        layout.addWidget(self.extract_btn)

        # 6. 진행 로그
        layout.addWidget(QLabel("진행 상태 로그"))
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMinimumHeight(180)
        layout.addWidget(self.log_box)

        self.setCentralWidget(central)

    def _on_full_extract_toggled(self, checked: bool):
        self.start_group.set_enabled(not checked)
        self.end_group.set_enabled(not checked)

    def _browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "영상 파일 선택",
            str(Path.home()),
            "Video Files (*.mp4 *.mov *.mkv *.avi *.webm *.m4v);;All Files (*)",
        )
        if file_path:
            self.source_input.setText(file_path)

    def _browse_output_dir(self):
        dir_path = QFileDialog.getExistingDirectory(
            self, "저장 폴더 선택", self.output_input.text()
        )
        if dir_path:
            self.output_input.setText(dir_path)
            self.settings.setValue("output_dir", dir_path)

    def _start_preview(self):
        source = self.source_input.text().strip()
        if not source:
            QMessageBox.warning(self, "입력 오류", "영상 파일 또는 URL을 입력해주세요.")
            return

        if self.full_extract_chk.isChecked():
            self.preview_start_ms = 0
            self.preview_end_ms = None
        else:
            self.preview_start_ms = self.start_group.to_ms()
            self.preview_end_ms = self.end_group.to_ms()

            if self.preview_end_ms <= self.preview_start_ms:
                QMessageBox.warning(self, "구간 오류", "종료 시간은 시작 시간보다 커야 합니다.")
                return

        self.player.stop()

        if is_url(source):
            self.preview_btn.setEnabled(False)
            self.preview_btn.setText("스트림 불러오는 중...")
            self.log_box.append("미리듣기용 오디오 스트림을 가져오는 중...")
            self.preview_worker = PreviewUrlWorker(source)
            self.preview_worker.resolved_signal.connect(self._on_preview_url_resolved)
            self.preview_worker.start()
        else:
            if not Path(source).exists():
                QMessageBox.warning(self, "파일 오류", "입력 영상 파일을 찾을 수 없습니다.")
                return
            self._play_media_source(QUrl.fromLocalFile(source))

    def _on_preview_url_resolved(self, success: bool, result: str):
        self.preview_btn.setEnabled(True)
        self.preview_btn.setText("▶ 구간 미리듣기")
        if success:
            self._play_media_source(QUrl(result))
        else:
            QMessageBox.critical(self, "미리듣기 실패", result)

    def _play_media_source(self, qurl: QUrl):
        self._pending_seek_on_load = True
        self.player.setSource(qurl)
        self.player.play()
        if self.full_extract_chk.isChecked():
            self.log_box.append("미리듣기 재생 시작 (전체 구간)")
        else:
            self.log_box.append(
                f"미리듣기 재생 시작 ({self.start_group.to_str()} ~ {self.end_group.to_str()})"
            )

    def _on_media_status_changed(self, status):
        if (
            self._pending_seek_on_load
            and status
            in (
                QMediaPlayer.MediaStatus.LoadedMedia,
                QMediaPlayer.MediaStatus.BufferedMedia,
            )
        ):
            self._pending_seek_on_load = False
            if self.preview_start_ms > 0:
                self.player.setPosition(self.preview_start_ms)

    def _on_player_position_changed(self, position_ms: int):
        if self.preview_end_ms is not None and position_ms >= self.preview_end_ms:
            self.player.stop()
            self.log_box.append("지정된 종료 시간에 도달하여 미리듣기를 정지했습니다.")

    def _stop_preview(self):
        self.player.stop()
        self.log_box.append("미리듣기를 정지했습니다.")

    def _start_extraction(self):
        self.player.stop()
        source = self.source_input.text().strip()
        output_dir = self.output_input.text().strip()
        full_extract = self.full_extract_chk.isChecked()

        if not source:
            QMessageBox.warning(self, "입력 오류", "영상 파일 또는 URL을 입력해주세요.")
            return

        if not full_extract and self.end_group.to_ms() <= self.start_group.to_ms():
            QMessageBox.warning(self, "구간 오류", "종료 시간은 시작 시간보다 커야 합니다.")
            return

        if not os.path.isdir(output_dir):
            QMessageBox.warning(self, "폴더 오류", "유효한 저장 폴더를 선택해주세요.")
            return

        self.settings.setValue("output_dir", output_dir)
        self.settings.setValue("format_key", self.format_combo.currentText())

        self.log_box.clear()
        self.extract_btn.setEnabled(False)
        self.extract_btn.setText("추출 중...")

        self.worker = ExtractWorker(
            source=source,
            output_dir=output_dir,
            full_extract=full_extract,
            start_sec=self.start_group.to_seconds(),
            end_sec=self.end_group.to_seconds(),
            start_time=self.start_group.to_str(),
            end_time=self.end_group.to_str(),
            format_key=self.format_combo.currentText(),
        )
        self.worker.log_signal.connect(self._append_log)
        self.worker.finished_signal.connect(self._on_finished)
        self.worker.start()

    def _append_log(self, text: str):
        self.log_box.append(text)

    def _on_finished(self, success: bool, message: str):
        self.extract_btn.setEnabled(True)
        self.extract_btn.setText("오디오 추출 시작")
        if success:
            QMessageBox.information(self, "완료", message)
        else:
            QMessageBox.critical(self, "실패", message)


def main():
    app = QApplication(sys.argv)
    window = AudioExtractorWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
