# 고음질 오디오 추출기 & 일괄 변환기 (macOS / Windows / uv)

로컬 영상 파일 또는 유튜브 URL에서 원하는 구간의 오디오를 고음질로 추출하고, 여러 음원 파일을 원하는 포맷으로 일괄 변환할 수 있는 데스크톱 프로그램입니다.

## 주요 기능

1. **영상 / 유튜브 오디오 추출**
   * 로컬 영상 파일(드래그 앤 드롭 지원) 및 유튜브 URL 지원
   * **구간 지정:** `전체 구간 추출` 또는 `시 / 분 / 초` 단위로 시작·종료 시간 지정
   * **구간 미리듣기:** 추출 전 지정한 구간만 바로 재생 및 정지
2. **음원 일괄 변환**
   * 여러 음원 파일(`.mp3`, `.flac`, `.wav`, `.m4a`, `.aac`, `.ogg` 등) 또는 폴더 전체를 드래그 앤 드롭으로 추가
   * 원본과 같은 폴더 또는 별도 지정 폴더에 일괄 변환 저장
3. **지원 음원 포맷**
   * `MP3` (320kbps 고음질)
   * `FLAC` (무손실 압축)
   * `WAV` (무손실 비압축)
   * `M4A / AAC` (256kbps)
4. **설정 자동 저장**
   * 마지막으로 선택한 저장 폴더와 출력 포맷을 앱 재실행 시에도 그대로 유지

---

## macOS에서 사용하기

### 1. 사전 준비
```bash
brew install ffmpeg uv
```

### 2. 실행 방법
```bash
git clone https://github.com/twmllsh/audio-extractor.git
cd audio-extractor
uv run main.py
```

### 3. macOS 앱(`.app`)으로 패키징하기
```bash
uv run --with pyinstaller pyinstaller --windowed --name "AudioExtractor" main.py
```
빌드가 완료되면 `dist/AudioExtractor.app` 파일을 `응용 프로그램(Applications)` 폴더로 옮겨서 일반 맥 앱처럼 실행할 수 있습니다.

---

## Windows에서 사용하기

> PyInstaller는 실행한 OS에 맞는 실행 파일만 생성하므로, 윈도우용 `.exe` 파일은 윈도우 PC에서 빌드해야 합니다.

### 1. 사전 준비 (PowerShell)
```powershell
winget install astral-sh.uv
winget install Gyan.FFmpeg
```
*(설치 후 터미널을 한 번 껐다 켜주세요.)*

### 2. 실행 방법
```powershell
git clone https://github.com/twmllsh/audio-extractor.git
cd audio-extractor
uv run main.py
```

### 3. Windows 실행 파일(`.exe`)로 패키징하기
```powershell
uv run --with pyinstaller pyinstaller --windowed --name "AudioExtractor" main.py
```
빌드가 완료되면 `dist\AudioExtractor\AudioExtractor.exe` 파일이 생성됩니다.
