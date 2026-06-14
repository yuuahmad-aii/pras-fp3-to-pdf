# FP3 to PDF Converter

A lightweight Python application to convert FastReport prepared report files (`.fp3`) into standard PDF documents. 

This tool is designed to work offline on Windows, utilizing native Windows APIs (GDI+) via python's `ctypes` to convert embedded vector images (like Levey-Jennings charts in WMF format) into high-quality PNGs, and accurately reconstructing the text layout and lines onto a PDF canvas.

## Features

- **High Fidelity**: Recreates the exact layout of text, alignments, font styles, colors, and line coordinates.
- **Embedded Graphic Conversion**: Extracts WMF/EMF charts from the FP3 cache and converts them into standard raster PNGs using native GDI+ (Windows platform).
- **Dual Mode**:
  - **Graphical User Interface (GUI)**: A modern dark-themed window for easy browsing and conversion.
  - **Command-Line Interface (CLI)**: For quick conversions or automated scripts.
- **Font Optimization**: Automatically links Windows' native Arial font family for exact visual representation, falling back to Helvetica if unavailable.

## Requirements

The application runs on Windows (due to native GDI+ graphics extraction) and requires Python 3.x.

Install dependencies using:
```bash
pip install -r requirements.txt
```

## Usage

### 1. Graphical Interface (GUI)
Simply run the script with no arguments to launch the modern dark-themed converter window:
```bash
python fp3_to_pdf.py
```
1. Click **Browse** to select your `.fp3` file.
2. The destination PDF path will be populated automatically (or you can customize it).
3. Click **Convert to PDF** to run the conversion.

### 2. Command Line Interface (CLI)
Specify the input `.fp3` file. The output PDF path is optional and defaults to the same name:
```bash
python fp3_to_pdf.py "2jpp juli 2025.fp3"
```

To specify a custom output path:
```bash
python fp3_to_pdf.py "2jpp juli 2025.fp3" "C:\path\to\output.pdf"
```

## License
MIT
