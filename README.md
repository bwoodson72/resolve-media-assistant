# Resolve Media Assistant

A guided desktop utility for preparing media for DaVinci Resolve Free on Linux. Python, PySide6, FFmpeg and FFprobe.

## Status

Development preview. Initial engine unit tests have passed; actual conversion and GUI integration tests, and import testing in Resolve, remain necessary.

## Installation on Ubuntu Studio

```bash
sudo apt install python3 python3-venv ffmpeg git
git clone https://github.com/bwoodson72/resolve-media-assistant.git
cd resolve-media-assistant
bash install.sh
```

Launch Resolve Media Assistant from the desktop application menu. Keep the cloned directory in place; the launcher points to it.

## Workflow

Add files or folders (or drag and drop), choose a conversion purpose, review the suggested output and approximate size, select files and convert. Leave the output folder blank to create a Resolve Ready folder beside each source. Originals are never modified. Existing output names are skipped, including collisions between sources.

Automatic mode chooses DNxHR MOV for ordinary videos, ProRes 4444 MOV for detected alpha and PCM WAV for audio. Other purposes include lightweight editing copies and audio extraction. Alpha preservation does not create transparency. Still images without duration are not converted. WAV output uses the first audio stream. Compatibility detection is not exhaustive: automatic mode currently transcodes eligible media even if Resolve may already accept it.

The queue shows progress, approximate remaining time and errors. Stop cancels the current conversion and remaining queue; retry runs failed jobs. History and technical diagnostics are stored locally under the XDG data directory (normally ~/.local/share/resolve-media-assistant). Output verification checks for readable streams, not complete frame-by-frame integrity.

## Update

```bash
git pull
bash install.sh
```

## Tests

```bash
.venv/bin/python -m unittest discover -s tests
```

No cloud services are required at runtime. Initial installation downloads Python dependencies.
