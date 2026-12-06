# Resolve Media Assistant

A guided Linux desktop utility for preparing media for DaVinci Resolve Free. Built around Python, Qt (PySide6), FFmpeg and FFprobe.

## Status

Initial project specification; not yet an installable release.

## Planned workflow

1. Select or drop files and folders.
2. Inspect media and choose a plain-language conversion purpose (automatic, editing, lightweight proxies, existing transparency, or audio).
3. Review proposed conversions, estimated storage and warnings.
4. Convert selected files with per-file and overall progress, cancellation, readable errors and technical logs.
5. Review results, retry failures and open the output folder.

## Safety and compatibility

Originals are never modified. Existing outputs are never silently overwritten. Incomplete outputs are removed on failure or cancellation. Compatibility is conservative and must be validated against the installed Resolve version. Planned formats include DNxHR MOV, ProRes 4444 MOV for existing alpha, and PCM WAV. Still images and unsupported inputs must be identified without destructive conversion. Estimates are approximate.

## Architecture

- Python media inspection and conversion planning, independent of the GUI.
- PySide6 desktop UI and QProcess asynchronous FFmpeg execution.
- FFprobe JSON metadata and FFmpeg progress protocol.
- SQLite history and QSettings preferences.
- Ubuntu/KDE installer and application launcher.
- Automated tests and manual Resolve import verification.

## Release criteria

Working batch conversion, dependency checks, file selection, plain-language guidance, disk checks, real progress, cancellation, retry, output verification, persistent preferences, history, and installation documentation. Test ordinary video, audio, alpha, corrupt inputs, duplicate names and cancellation before calling the application ready.
