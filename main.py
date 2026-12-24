import os
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QThread, QTime, QUrl, Signal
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
    QTextEdit,
    QTimeEdit,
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


def qtime_to_ms(t: QTime) -> int:
    return (t.hour() * 3600 + t.minute() * 60 + t.second()) * 1000


def qtime_to_str(t: QTime) -> str:
    return t.toString("HH:mm:ss")


class PreviewUrlWorker(QThread):
    resolved_signal = Signal(bool, str)

    def __init__(self, url: str):
        super().__init__()
        self.url = url

    def run(self):
        try:
            result = subprocess.run(
                [sys.executable, "-m", "yt_dlp", "-g", "-f", "bestaudio", self.url],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=True,
            )
            stream_url = result.stdout.strip().splitlines()[0]
            self.resolved_signal.emit(True, stream_url)
        except subprocess.CalledProcessError as e:
            err = e.stderr.strip() or str(e)
            self.resolved_signal.emit(False, f"미리듣기 스트림을 가져오지 못했습니다:\n{err}")
        except Exception as e:
            self.resolved_signal.emit(False, f"미리듣기 스트림을 가져오지 못했습니다: {e}")


class ExtractWorker(QThread):
    log_signal = Signal(str)
    finished_signal = Signal(bool, str)

    def __init__(
        self,
        source: str,
        output_dir: str,
        full_extract: bool,
        start_time: str,
        end_time: str,
        format_key: str,
    ):
        super().__init__()
        self.source = source.strip()
        self.output_dir = output_dir.strip()
        self.full_extract = full_extract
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

        cmd = [
            sys.executable,
            "-m",
            "yt_dlp",
            "-x",
            "--audio-format",
            ext,
            "--audio-quality",
            "0",
            "--ffmpeg-location",
            str(Path(ffmpeg_path).parent) if os.path.isabs(ffmpeg_path) else "",
            "-o",
            output_template,
        ]
        # 빈 --ffmpeg-location 인자 제거
        if not os.path.isabs(ffmpeg_path):
            idx = cmd.index("--ffmpeg-location")
            del cmd[idx : idx + 2]

        if not self.full_extract:
            cmd.extend(["--download-sections", f"*{self.start_time}-{self.end_time}"])

        cmd.append(self.source)

        self.log_signal.emit(f"실행 명령어: {' '.join(cmd)}\n")
        self._run_process(cmd, f"URL 오디오 추출 완료 (저장 폴더: {self.output_dir})")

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
        self.setMinimumWidth(620)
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
        section_header.addWidget(QLabel("2. 추출 구간 설정 (시:분:초)"))
        self.full_extract_chk = QCheckBox("전체 구간 추출")
        self.full_extract_chk.setChecked(False)
        self.full_extract_chk.toggled.connect(self._on_full_extract_toggled)
        section_header.addStretch()
        section_header.addWidget(self.full_extract_chk)
        layout.addLayout(section_header)

        time_row = QHBoxLayout()
        self.start_time_edit = QTimeEdit(QTime(0, 0, 0))
        self.start_time_edit.setDisplayFormat("HH:mm:ss")
        self.start_time_edit.setMinimumWidth(130)

        self.end_time_edit = QTimeEdit(QTime(0, 1, 0))
        self.end_time_edit.setDisplayFormat("HH:mm:ss")
        self.end_time_edit.setMinimumWidth(130)

        time_row.addWidget(QLabel("시작:"))
        time_row.addWidget(self.start_time_edit)
        time_row.addSpacing(16)
        time_row.addWidget(QLabel("종료:"))
        time_row.addWidget(self.end_time_edit)
        time_row.addStretch()
        layout.addLayout(time_row)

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
        layout.addWidget(self.format_combo)

        # 4. 저장 폴더
        layout.addWidget(QLabel("4. 저장 폴더"))
        out_row = QHBoxLayout()
        default_out = str(Path.home() / "Downloads")
        self.output_input = QLineEdit(default_out)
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
        self.start_time_edit.setEnabled(not checked)
        self.end_time_edit.setEnabled(not checked)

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

    def _start_preview(self):
        source = self.source_input.text().strip()
        if not source:
            QMessageBox.warning(self, "입력 오류", "영상 파일 또는 URL을 입력해주세요.")
            return

        if self.full_extract_chk.isChecked():
            self.preview_start_ms = 0
            self.preview_end_ms = None
        else:
            start_qtime = self.start_time_edit.time()
            end_qtime = self.end_time_edit.time()
            self.preview_start_ms = qtime_to_ms(start_qtime)
            self.preview_end_ms = qtime_to_ms(end_qtime)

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
                f"미리듣기 재생 시작 ({qtime_to_str(self.start_time_edit.time())} ~ "
                f"{qtime_to_str(self.end_time_edit.time())})"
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

        start_str = qtime_to_str(self.start_time_edit.time())
        end_str = qtime_to_str(self.end_time_edit.time())

        if not full_extract and qtime_to_ms(self.end_time_edit.time()) <= qtime_to_ms(
            self.start_time_edit.time()
        ):
            QMessageBox.warning(self, "구간 오류", "종료 시간은 시작 시간보다 커야 합니다.")
            return

        if not os.path.isdir(output_dir):
            QMessageBox.warning(self, "폴더 오류", "유효한 저장 폴더를 선택해주세요.")
            return

        self.log_box.clear()
        self.extract_btn.setEnabled(False)
        self.extract_btn.setText("추출 중...")

        self.worker = ExtractWorker(
            source=source,
            output_dir=output_dir,
            full_extract=full_extract,
            start_time=start_str,
            end_time=end_str,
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
