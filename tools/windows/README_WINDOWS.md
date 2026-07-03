# NyelvKert Windows Helpers

These files make NyelvKert easy to run and test on Windows. You do not need to manually activate `.venv`, and you do not need to remember long PowerShell commands.

## Recommended Startup

Double-click:

```text
Launch_NyelvKert.bat
```

This sets up the local environment if needed and then starts the app.

Legacy aliases such as `Launch_Langfocus.bat` and `Launch_HungarianTutor.bat` still work, but they only call the new NyelvKert files.

## First Setup and Start

Double-click:

```text
Setup_And_Start_NyelvKert.bat
```

This creates `.venv` with Python 3.12, installs core requirements, runs a smoke test, and starts the app.
The smoke test also validates the playable curriculum and the 168-unit Hungarian course spine.

## Later Runs

Double-click:

```text
Start_NyelvKert.bat
```

This starts the app using `.venv\Scripts\python.exe`.

## Run Tests

Double-click:

```text
Run_NyelvKert_Tests.bat
```

This installs development requirements if needed and runs:

```text
.venv\Scripts\python.exe -m pytest
```

## Import Unit Packets

`Import_Unit_Packet.bat` and `Import_Unit_Packet_Dry_Run.bat` use the shared importer and allow updating existing units after validation and dry run.

## Optional Audio Features

Double-click:

```text
Install_Audio_Features.bat
```

Audio features include TTS playback, microphone recording, and local transcription if supported. If optional audio installation fails, the core app can still work.

For a fuller development setup, double-click:

```text
Setup_Full_NyelvKert.bat
```

## Diagnostics

When something fails, double-click:

```text
Create_Diagnostic_Report.bat
```

Send:

```text
diagnostics\latest_diagnostic_report.txt
```

Also send the visible error and `diagnostics\last_run_error.log` if it exists. Diagnostic reports do not include API keys, local secret file contents, SQLite database contents, microphone recordings, or audio cache files.

## Clean Reinstall

Double-click:

```text
Clean_Reinstall_NyelvKert.bat
```

This removes generated development files such as `.venv`, caches, `build`, and `dist`, then recreates the environment. It does not delete user progress unless you run `tools\windows\clean_dev_windows.ps1 -IncludeUserData` manually and confirm.

## Clean Source Zip

Do not zip or share `.venv`, `data`, `build`, `dist`, `diagnostics`, or audio cache folders as source.

Double-click:

```text
Create_Source_Package.bat
```

Output:

```text
release_source\NyelvKert_Source.zip
```

## Build an Executable

During active development, use `Launch_NyelvKert.bat`.

For shareable executable testing:

1. Double-click `Build_NyelvKert_EXE.bat`.
2. Double-click `Test_NyelvKert_EXE.bat`.

Output:

```text
dist\NyelvKert\NyelvKert.exe
```

For console-visible debug builds, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\windows\build_exe_windows.ps1 -DebugConsole
```

## Build an Installer

Only build the installer after the EXE works.

1. Install Inno Setup 6.
2. Double-click `Build_NyelvKert_Installer.bat`.

Output:

```text
installer_output\NyelvKert_Setup.exe
```

## Notes

- Setup forces Python 3.12 through `py -3.12`.
- Existing `.venv` environments with the wrong Python version are recreated.
- Normal use does not require manual virtual environment activation.
- The Course Roadmap screen shows planned metadata and marks units that are currently playable.
- API keys are not included in source packages, executables, or installers.
- User progress remains local under `data/`.
- The app is a local desktop app and does not require a server.
