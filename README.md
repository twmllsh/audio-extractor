# 고음질 오디오 추출기 (macOS / uv)

로컬 영상 파일(드래그 앤 드롭 지원) 또는 유튜브 URL에서 원하는 구간의 오디오를 고음질(MP3 320kbps, FLAC, WAV, M4A)로 추출하는 프로그램입니다.

## 1. 사전 준비 (macOS)

```bash
# FFmpeg 및 uv 설치 (Homebrew 필요)
brew install ffmpeg uv
```

## 2. 실행 방법

`uv`가 자동으로 가상환경과 필요한 패키지를 설치한 뒤 실행합니다.

```bash
uv run main.py
```

## 3. macOS 앱(`.app`)으로 패키징하기

```bash
uv add --dev pyinstaller
uv run pyinstaller --windowed --name "AudioExtractor" main.py
```

빌드가 완료되면 `dist/AudioExtractor.app` 파일을 `응용 프로그램(Applications)` 폴더로 옮겨서 일반 맥 앱처럼 실행할 수 있습니다.
