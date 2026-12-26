import os
import shutil
import subprocess
import sys
from pathlib import Path

for _bin_dir in ("/opt/homebrew/bin", "/usr/local/bin"):
    if os.path.isdir(_bin_dir) and _bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = f"{_bin_dir}:{os.environ.get('PATH', '')}"

import yt_dlp
from yt_dlp.utils import download_range_func
from PySide6.QtCore import QSettings, QThread, QUrl, Signal, Qt
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QSlider,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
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

AUDIO_EXTENSIONS = {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".wma", ".opus"}

FORMAT_PRESETS = {
    "MP3 (320kbps 고음질)": ("mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
    "FLAC (무손실)": ("flac", ["-c:a", "flac"]),
    "WAV (무손실 비압축)": ("wav", ["-c:a", "pcm_s16le"]),
    "M4A / AAC (256kbps)": ("m4a", ["-c:a", "aac", "-b:a", "256k"]),
    "아이폰 벨소리 (.m4r)": ("m4r", ["-c:a", "aac", "-b:a", "256k", "-f", "mp4"]),
    "안드로이드 벨소리 (.mp3)": ("mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
}

def _extract_from_url(self, ext: str):
    output_template = str(Path(self.output_dir) / "%(title)s.%(ext)s")
    ffmpeg_path = find_ffmpeg()
    ydl_codec = "m4a" if ext == "m4r" else ext

    def _rename_m4r_hook(d):
        if ext == "m4r" and d.get("status") == "finished":
            filepath = d.get("info_dict", {}).get("filepath")
            if filepath and filepath.endswith(".m4a") and os.path.exists(filepath):
                m4r_path = filepath[:-4] + ".m4r"
                os.replace(filepath, m4r_path)
                self.log_signal.emit(f"아이폰 벨소리 변환 완료: {m4r_path}")

        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": output_template,
            "noplaylist": True,
            "logger": QtYdlLogger(self.log_signal),
            "postprocessor_hooks": [_rename_m4r_hook],
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": ydl_codec,
                    "preferredquality": "0",
                }
            ],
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
def format_ms(ms: int) -> str:
    total_sec = max(0, ms // 1000)
    h = total_sec // 3600
    m = (total_sec % 3600) // 60
    s = total_sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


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


class BatchConvertWorker(QThread):
    log_signal = Signal(str)
    finished_signal = Signal(bool, str)

    def __init__(
        self,
        files: list[str],
        format_key: str,
        same_folder: bool,
        output_dir: str,
    ):
        super().__init__()
        self.files = files
        self.format_key = format_key
        self.same_folder = same_folder
        self.output_dir = output_dir

    def run(self):
        ext, ffmpeg_audio_args = FORMAT_PRESETS[self.format_key]
        ffmpeg_bin = find_ffmpeg()
        total = len(self.files)
        success_count = 0
        fail_count = 0

        for idx, file_str in enumerate(self.files, start=1):
            src = Path(file_str)
            if not src.exists():
                self.log_signal.emit(f"[{idx}/{total}] 건너뜀 (파일 없음): {src.name}")
                fail_count += 1
                continue

            target_dir = src.parent if self.same_folder else Path(self.output_dir)
            out_path = target_dir / f"{src.stem}.{ext}"
            if out_path.resolve() == src.resolve():
                out_path = target_dir / f"{src.stem}_converted.{ext}"

            cmd = [ffmpeg_bin, "-y", "-i", str(src), "-vn", *ffmpeg_audio_args, str(out_path)]
            self.log_signal.emit(f"[{idx}/{total}] 변환 중: {src.name} -> {out_path.name}")

            try:
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if result.returncode == 0:
                    success_count += 1
                else:
                    fail_count += 1
                    self.log_signal.emit(f"  [실패] {result.stderr.splitlines()[-1] if result.stderr else ''}")
            except Exception as e:
                fail_count += 1
                self.log_signal.emit(f"  [오류] {e}")

        msg = f"일괄 변환 완료! (성공: {success_count}개, 실패: {fail_count}개)"
        self.log_signal.emit(f"\n{msg}")
        self.finished_signal.emit(fail_count == 0, msg)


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


class DropAudioListWidget(QListWidget):
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        paths = []
        for url in event.mimeData().urls():
            local_path = url.toLocalFile()
            if local_path:
                paths.append(local_path)
        if paths:
            self.files_dropped.emit(paths)


class AudioExtractorWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("고음질 오디오 추출기 & 일괄 변환기")
        self.setMinimumWidth(660)
        self.settings = QSettings("AudioExtractor", "AudioExtractor")
        self.worker: ExtractWorker | None = None
        self.preview_worker: PreviewUrlWorker | None = None
        self.batch_worker: BatchConvertWorker | None = None
        
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(1.0)

        self.preview_start_ms: int = 0
        self.preview_end_ms: int | None = None
        self._pending_seek_on_load: bool = False

        self.player.positionChanged.connect(self._on_player_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)

        self._init_ui()

    def _init_ui(self):
        tabs = QTabWidget()
        tabs.addTab(self._build_extract_tab(), "영상 / 유튜브 오디오 추출")
        tabs.addTab(self._build_batch_tab(), "음원 일괄 변환")
        self.setCentralWidget(tabs)

    def _build_extract_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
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

        self._on_full_extract_toggled(True)

        preview_row = QHBoxLayout()
        seek_row = QHBoxLayout()
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderMoved.connect(self._on_slider_moved)
        self.time_label = QLabel("00:00:00 / 00:00:00")
        self.time_label.setMinimumWidth(130)
        seek_row.addWidget(self.seek_slider)
        seek_row.addWidget(self.time_label)
        layout.addLayout(seek_row)
        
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
        self.log_box.setMinimumHeight(160)
        layout.addWidget(self.log_box)

        return tab

    def _build_batch_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        layout.addWidget(QLabel("1. 변환할 음원 파일 목록 (드래그 앤 드롭 가능)"))
        self.batch_list = DropAudioListWidget()
        self.batch_list.setMinimumHeight(160)
        self.batch_list.files_dropped.connect(self._add_batch_paths)
        layout.addWidget(self.batch_list)

        btn_row = QHBoxLayout()
        add_files_btn = QPushButton("파일 추가")
        add_files_btn.clicked.connect(self._browse_batch_files)
        add_folder_btn = QPushButton("폴더 추가")
        add_folder_btn.clicked.connect(self._browse_batch_folder)
        remove_btn = QPushButton("선택 삭제")
        remove_btn.clicked.connect(self._remove_selected_batch)
        clear_btn = QPushButton("전체 비우기")
        clear_btn.clicked.connect(self.batch_list.clear)
        btn_row.addWidget(add_files_btn)
        btn_row.addWidget(add_folder_btn)
        btn_row.addWidget(remove_btn)
        btn_row.addWidget(clear_btn)
        layout.addLayout(btn_row)

        layout.addWidget(QLabel("2. 변환할 음원 포맷"))
        self.batch_format_combo = QComboBox()
        self.batch_format_combo.addItems(list(FORMAT_PRESETS.keys()))
        layout.addWidget(self.batch_format_combo)

        folder_header = QHBoxLayout()
        folder_header.addWidget(QLabel("3. 저장 위치"))
        self.same_folder_chk = QCheckBox("원본과 같은 폴더에 저장")
        self.same_folder_chk.setChecked(True)
        self.same_folder_chk.toggled.connect(self._on_same_folder_toggled)
        folder_header.addStretch()
        folder_header.addWidget(self.same_folder_chk)
        layout.addLayout(folder_header)

        batch_out_row = QHBoxLayout()
        default_out = str(Path.home() / "Downloads")
        saved_out = str(self.settings.value("output_dir", default_out))
        self.batch_output_input = QLineEdit(saved_out if os.path.isdir(saved_out) else default_out)
        self.batch_out_btn = QPushButton("폴더 변경")
        self.batch_out_btn.clicked.connect(self._browse_batch_output_dir)
        batch_out_row.addWidget(self.batch_output_input)
        batch_out_row.addWidget(self.batch_out_btn)
        layout.addLayout(batch_out_row)
        self._on_same_folder_toggled(True)

        self.batch_convert_btn = QPushButton("일괄 변환 시작")
        self.batch_convert_btn.setFixedHeight(40)
        self.batch_convert_btn.clicked.connect(self._start_batch_convert)
        layout.addWidget(self.batch_convert_btn)

        layout.addWidget(QLabel("변환 진행 로그"))
        self.batch_log_box = QTextEdit()
        self.batch_log_box.setReadOnly(True)
        self.batch_log_box.setMinimumHeight(140)
        layout.addWidget(self.batch_log_box)

        return tab

    def _on_same_folder_toggled(self, checked: bool):
        self.batch_output_input.setEnabled(not checked)
        self.batch_out_btn.setEnabled(not checked)

    def _add_batch_paths(self, paths: list[str]):
        existing = {self.batch_list.item(i).text() for i in range(self.batch_list.count())}
        for p in paths:
            path_obj = Path(p)
            if path_obj.is_dir():
                for child in sorted(path_obj.iterdir()):
                    if child.is_file() and child.suffix.lower() in AUDIO_EXTENSIONS:
                        s = str(child)
                        if s not in existing:
                            self.batch_list.addItem(s)
                            existing.add(s)
            elif path_obj.is_file() and path_obj.suffix.lower() in AUDIO_EXTENSIONS:
                s = str(path_obj)
                if s not in existing:
                    self.batch_list.addItem(s)
                    existing.add(s)

    def _browse_batch_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "변환할 음원 파일 선택",
            str(Path.home()),
            "Audio Files (*.mp3 *.flac *.wav *.m4a *.aac *.ogg *.wma *.opus);;All Files (*)",
        )
        if files:
            self._add_batch_paths(files)

    def _browse_batch_folder(self):
        dir_path = QFileDialog.getExistingDirectory(self, "음원 폴더 선택", str(Path.home()))
        if dir_path:
            self._add_batch_paths([dir_path])

    def _remove_selected_batch(self):
        for item in self.batch_list.selectedItems():
            self.batch_list.takeItem(self.batch_list.row(item))

    def _browse_batch_output_dir(self):
        dir_path = QFileDialog.getExistingDirectory(
            self, "저장 폴더 선택", self.batch_output_input.text()
        )
        if dir_path:
            self.batch_output_input.setText(dir_path)

    def _start_batch_convert(self):
        count = self.batch_list.count()
        if count == 0:
            QMessageBox.warning(self, "목록 비어있음", "변환할 음원 파일을 먼저 추가해주세요.")
            return

        same_folder = self.same_folder_chk.isChecked()
        output_dir = self.batch_output_input.text().strip()
        if not same_folder and not os.path.isdir(output_dir):
            QMessageBox.warning(self, "폴더 오류", "유효한 저장 폴더를 선택해주세요.")
            return

        files = [self.batch_list.item(i).text() for i in range(count)]
        self.batch_log_box.clear()
        self.batch_convert_btn.setEnabled(False)
        self.batch_convert_btn.setText("일괄 변환 중...")

        self.batch_worker = BatchConvertWorker(
            files=files,
            format_key=self.batch_format_combo.currentText(),
            same_folder=same_folder,
            output_dir=output_dir,
        )
        self.batch_worker.log_signal.connect(self.batch_log_box.append)
        self.batch_worker.finished_signal.connect(self._on_batch_finished)
        self.batch_worker.start()

    def _on_batch_finished(self, success: bool, message: str):
        self.batch_convert_btn.setEnabled(True)
        self.batch_convert_btn.setText("일괄 변환 시작")
        if success:
            QMessageBox.information(self, "완료", message)
        else:
            QMessageBox.warning(self, "완료 (일부 실패)", message)

    def _on_full_extract_toggled(self, checked: bool):
        self.start_group.set_enabled(not checked)
        self.end_group.set_enabled(not checked)

    def _browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "영상 또는 음원 파일 선택",
            str(Path.home()),
            "Media Files (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mp3 *.flac *.wav *.m4a *.aac *.ogg);;Video Files (*.mp4 *.mov *.mkv *.avi *.webm *.m4v);;Audio Files (*.mp3 *.flac *.wav *.m4a *.aac *.ogg);;All Files (*)",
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
    def _on_duration_changed(self, duration_ms: int):
        self.seek_slider.setRange(0, duration_ms)
        self.time_label.setText(f"{format_ms(self.player.position())} / {format_ms(duration_ms)}")

    def _on_slider_moved(self, position_ms: int):
        self.player.setPosition(position_ms)
        self.time_label.setText(f"{format_ms(position_ms)} / {format_ms(self.player.duration())}")

    def _on_player_position_changed(self, position_ms: int):
        if not self.seek_slider.isSliderDown():
            self.seek_slider.setValue(position_ms)
        self.time_label.setText(f"{format_ms(position_ms)} / {format_ms(self.player.duration())}")
        if self.preview_end_ms is not None and position_ms >= self.preview_end_ms:
            self.player.stop()
            self.log_box.append("지정된 종료 시간에 도달하여 미리듣기를 정지했습니다.")
def main():
    app = QApplication(sys.argv)
    window = AudioExtractorWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
