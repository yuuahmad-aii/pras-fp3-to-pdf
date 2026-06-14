# FP3 to PDF Converter

A lightweight Windows application to convert FastReport prepared report files (`.fp3`) into standard PDF documents.

This repository contains both the Python source and a standalone Windows executable build. The script uses native Windows APIs (GDI+) via Python's `ctypes` to convert embedded WMF/EMF images into PNGs and re-create report layouts in PDF using ReportLab.

## Features

- **Windows-native conversion** from `.fp3` to `.pdf`
- **Standalone executable** available for Windows without requiring Python
- **GUI mode** with a modern dark-themed converter window
- **CLI mode** for automated or scripted use
- **Embedded graphic conversion** from WMF/EMF images to PNG
- **Font fallback logic**: uses Arial if available, otherwise Helvetica

## Using the Standalone `.exe`

If you already have the built executable, use it directly on any Windows machine:

1. Copy `dist\fp3_to_pdf.exe` to the target computer.
2. Double-click the executable to launch the GUI.
3. Or run from command prompt:

```powershell
cd path\to\dist
fp3_to_pdf.exe
```

4. To use CLI mode:

```powershell
fp3_to_pdf.exe "C:\path\to\input.fp3" "C:\path\to\output.pdf"
```

> Note: The standalone executable does not require a separate Python installation on the target machine.

## Running from source

If you want to run the application from source or rebuild it yourself, install the dependencies first.

```bash
pip install -r requirements.txt
```

Then run the GUI:

```bash
python fp3_to_pdf.py
```

Or use CLI mode:

```bash
python fp3_to_pdf.py "input.fp3" "output.pdf"
```

## Building the standalone executable

This project was packaged using PyInstaller from a local Python environment.

```powershell
python -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install pyinstaller reportlab
venv\Scripts\python.exe -m pyinstaller --onefile --windowed --name fp3_to_pdf fp3_to_pdf.py
```

The generated executable will be placed in `dist\fp3_to_pdf.exe`.

## License
MIT
