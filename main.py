import os
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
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

TIME_PATTERN = re.compile(r"^\d{2}:\d{2}:\d{2}(\.\d+)?$")


def is_url(text: str) -> bool:
    return text.startswith("http://") or text.startswith("https://")


class ExtractWorker(QThread):
    log_signal = Signal(str)
    finished_signal = Signal(bool, str)

    def __init__(
        self,
        source: str,
        output_dir: str,
        start_time: str,
        end_time: str,
        format_key: str,
    ):
        super().__init__()
        self.source = source.strip()
        self.output_dir = output_dir.strip()
        self.start_time = start_time.strip()
        self.end_time = end_time.strip()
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
                "FFmpeg 또는 yt-dlp가 설치되어 있는지 확인해주세요.",
            )
        except Exception as e:
            self.finished_signal.emit(False, f"오류 발생: {e}")

    def _extract_from_file(self, ext: str, ffmpeg_audio_args: list[str]):
        input_path = Path(self.source)
        if not input_path.exists():
            self.finished_signal.emit(False, "입력 영상 파일을 찾을 수 없습니다.")
            return

        suffix = ""
        if self.start_time or self.end_time:
            suffix = "_clip"
        output_path = Path(self.output_dir) / f"{input_path.stem}{suffix}.{ext}"

        cmd = ["ffmpeg", "-y"]
        if self.start_time:
            cmd.extend(["-ss", self.start_time])
        if self.end_time:
            cmd.extend(["-to", self.end_time])

        cmd.extend(["-i", str(input_path), "-vn", *ffmpeg_audio_args, str(output_path)])

        self.log_signal.emit(f"실행 명령어: {' '.join(cmd)}\n")
        self._run_process(cmd, f"추출 완료: {output_path}")

    def _extract_from_url(self, ext: str):
        output_template = str(Path(self.output_dir) / "%(title)s.%(ext)s")

        cmd = [
            "yt-dlp",
            "-x",
            "--audio-format",
            ext,
            "--audio-quality",
            "0",
            "-o",
            output_template,
        ]

        if self.start_time or self.end_time:
            start = self.start_time if self.start_time else "00:00:00"
            end = self.end_time if self.end_time else "inf"
            cmd.extend(["--download-sections", f"*{start}-{end}"])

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

        # 2. 구간 지정
        layout.addWidget(QLabel("2. 추출 구간 (비워두면 전체 추출, 형식: HH:MM:SS)"))
        time_row = QHBoxLayout()
        self.start_input = QLineEdit()
        self.start_input.setPlaceholderText("시작 시간 (예: 00:01:10)")
        self.end_input = QLineEdit()
        self.end_input.setPlaceholderText("종료 시간 (예: 00:02:30)")
        time_row.addWidget(QLabel("시작:"))
        time_row.addWidget(self.start_input)
        time_row.addWidget(QLabel("종료:"))
        time_row.addWidget(self.end_input)
        layout.addLayout(time_row)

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

    def _validate_time(self, text: str) -> bool:
        if not text:
            return True
        return bool(TIME_PATTERN.match(text))

    def _start_extraction(self):
        source = self.source_input.text().strip()
        start_time = self.start_input.text().strip()
        end_time = self.end_input.text().strip()
        output_dir = self.output_input.text().strip()

        if not source:
            QMessageBox.warning(self, "입력 오류", "영상 파일 또는 URL을 입력해주세요.")
            return

        if not self._validate_time(start_time) or not self._validate_time(end_time):
            QMessageBox.warning(
                self,
                "시간 형식 오류",
                "시간은 HH:MM:SS 형식(예: 00:01:10)으로 입력해주세요.",
            )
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
            start_time=start_time,
            end_time=end_time,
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
