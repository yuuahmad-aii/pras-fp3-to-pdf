import os
import sys
import xml.etree.ElementTree as ET
import tempfile
import ctypes
import html
import threading
import queue
from reportlab.pdfgen import canvas
from reportlab.lib.colors import Color as RLColor
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER, TA_JUSTIFY
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Windows Startup GDI+ structs for ctypes
class GdiplusStartupInput(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", ctypes.c_uint32),
        ("DebugEventCallback", ctypes.c_void_p),
        ("SuppressBackgroundThread", ctypes.c_long),
        ("SuppressExternalCodecs", ctypes.c_long)
    ]

class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8)
    ]

CLSID_PNG = GUID(
    0x557cf406, 0x1a04, 0x11d3,
    (ctypes.c_ubyte * 8)(0x9a, 0x73, 0x00, 0x00, 0xf8, 0x1e, 0xf3, 0x2e)
)

def register_arial():
    """Tries to register system Arial fonts in ReportLab."""
    try:
        font_dir = os.path.join(os.environ.get('SystemRoot', 'C:\\Windows'), 'Fonts')
        arial_path = os.path.join(font_dir, 'arial.ttf')
        arial_bold_path = os.path.join(font_dir, 'arialbd.ttf')
        arial_italic_path = os.path.join(font_dir, 'ariali.ttf')
        arial_bi_path = os.path.join(font_dir, 'arialbi.ttf')
        
        if os.path.exists(arial_path):
            pdfmetrics.registerFont(TTFont('Arial', arial_path))
            pdfmetrics.registerFont(TTFont('Arial-Bold', arial_bold_path))
            pdfmetrics.registerFont(TTFont('Arial-Italic', arial_italic_path))
            pdfmetrics.registerFont(TTFont('Arial-BoldItalic', arial_bi_path))
            return True
    except Exception:
        pass
    return False

def convert_wmf_to_png(wmf_bytes):
    """Converts WMF bytes to a temporary PNG file using Windows GDI+."""
    if sys.platform != "win32":
        raise NotImplementedError("WMF image conversion is only supported on Windows.")
        
    temp_dir = tempfile.gettempdir()
    wmf_fd, wmf_path = tempfile.mkstemp(suffix=".wmf", dir=temp_dir)
    os.close(wmf_fd)
    
    png_path = wmf_path[:-4] + ".png"
    
    with open(wmf_path, "wb") as f:
        f.write(wmf_bytes)
        
    try:
        gdiplus = ctypes.windll.gdiplus
        token = ctypes.c_size_t(0)
        input_struct = GdiplusStartupInput(1, None, False, False)
        status = gdiplus.GdiplusStartup(ctypes.byref(token), ctypes.byref(input_struct), None)
        if status != 0:
            raise Exception(f"GdiplusStartup failed with status {status}")
            
        try:
            image = ctypes.c_void_p(0)
            status = gdiplus.GdipLoadImageFromFile(ctypes.c_wchar_p(wmf_path), ctypes.byref(image))
            if status != 0:
                raise Exception(f"GdipLoadImageFromFile failed with status {status}")
                
            try:
                status = gdiplus.GdipSaveImageToFile(image, ctypes.c_wchar_p(png_path), ctypes.byref(CLSID_PNG), None)
                if status != 0:
                    raise Exception(f"GdipSaveImageToFile failed with status {status}")
            finally:
                gdiplus.GdipDisposeImage(image)
        finally:
            gdiplus.GdiplusShutdown(token)
            
        try:
            os.remove(wmf_path)
        except Exception:
            pass
            
        return png_path
    except Exception as e:
        for p in [wmf_path, png_path]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass
        raise e

def prepare_text(text):
    """Escapes text for ReportLab Paragraph format and handles newlines."""
    if not text:
        return ""
    escaped = html.escape(text)
    escaped = escaped.replace("\r\n", "<br/>").replace("\n", "<br/>")
    return escaped

class FP3Converter:
    def __init__(self, fp3_path, output_pdf_path, log_callback=None):
        self.fp3_path = fp3_path
        self.output_pdf_path = output_pdf_path
        self.log_callback = log_callback or (lambda msg: print(msg))
        self.temp_images = []
        
        # Register Arial if available
        self.arial_available = register_arial()
        if self.arial_available:
            self.log_callback("Registered system Arial fonts successfully.")
        else:
            self.log_callback("Arial fonts not found or could not be loaded. Falling back to Helvetica.")

    def log(self, msg):
        self.log_callback(msg)

    def convert(self):
        try:
            self.log(f"Reading FP3 file: {self.fp3_path}")
            tree = ET.parse(self.fp3_path)
            root = tree.getroot()
            
            # 1. Parse Dictionary
            self.log("Parsing report dictionary...")
            short_to_name = {}
            dictionary_elem = root.find("dictionary")
            if dictionary_elem is not None:
                for item in dictionary_elem:
                    short_tag = item.tag
                    name_attr = item.attrib.get("name", "")
                    if "." in name_attr:
                        name_attr = name_attr.split(".")[-1]
                    short_to_name[short_tag] = name_attr
            
            # 2. Parse Source Pages (Templates)
            self.log("Parsing source page templates...")
            components_dict = {}
            source_pages = root.find("sourcepages")
            
            # Default Page Properties (A4)
            paper_width = 210.0
            paper_height = 297.0
            margin_left = 10.0
            margin_right = 10.0
            margin_top = 10.0
            margin_bottom = 10.0
            
            if source_pages is not None:
                page_def = source_pages.find("TfrxReportPage")
                if page_def is not None:
                    paper_width = float(page_def.attrib.get('PaperWidth', '210'))
                    paper_height = float(page_def.attrib.get('PaperHeight', '297'))
                    margin_left = float(page_def.attrib.get('LeftMargin', '10'))
                    margin_right = float(page_def.attrib.get('RightMargin', '10'))
                    margin_top = float(page_def.attrib.get('TopMargin', '10'))
                    margin_bottom = float(page_def.attrib.get('BottomMargin', '10'))
                
                # Catalog all views and bands by Name attribute
                for elem in source_pages.iter():
                    name_attr = elem.attrib.get("Name")
                    if name_attr:
                        components_dict[name_attr] = elem

            # Conversion factor: 1 mm = 72.0 / 25.4 points
            mm_to_pts = 72.0 / 25.4
            # FP3 screen pixels to ReportLab points (96 DPI screen pixels -> 72 DPI points)
            px_to_pts = 0.75
            
            page_width_pts = paper_width * mm_to_pts
            page_height_pts = paper_height * mm_to_pts
            margin_left_pts = margin_left * mm_to_pts
            margin_top_pts = margin_top * mm_to_pts
            
            self.log(f"Page dimensions: {paper_width}mm x {paper_height}mm (A4 size = {page_width_pts:.1f}pt x {page_height_pts:.1f}pt)")
            
            # 3. Parse Picture Cache
            self.log("Extracting picture cache...")
            pictures_list = []
            picture_cache = root.find("picturecache")
            if picture_cache is not None:
                for item in picture_cache.findall("item"):
                    stream_hex = item.attrib.get("stream", "")
                    if stream_hex:
                        pictures_list.append(bytes.fromhex(stream_hex))
            
            # Convert WMF images to PNG
            converted_images = {}
            for idx, img_bytes in enumerate(pictures_list):
                self.log(f"Converting embedded image {idx+1}/{len(pictures_list)} from WMF to PNG...")
                try:
                    png_path = convert_wmf_to_png(img_bytes)
                    converted_images[idx + 1] = png_path
                    self.temp_images.append(png_path)
                except Exception as e:
                    self.log(f"Failed to convert image {idx+1}: {e}")

            # 4. Parse and Render Preview Pages
            preview_pages = root.find("previewpages")
            if preview_pages is None:
                raise ValueError("No previewpages section found in FP3 report file.")
            
            pages = list(preview_pages)
            total_pages = len(pages)
            self.log(f"Found {total_pages} pages to render.")
            
            self.log(f"Creating PDF: {self.output_pdf_path}")
            pdf_canvas = canvas.Canvas(self.output_pdf_path, pagesize=(page_width_pts, page_height_pts))
            
            for page_idx, page_elem in enumerate(pages):
                self.log(f"Rendering page {page_idx + 1} of {total_pages}...")
                
                # Render bands on the page
                for band_elem in page_elem:
                    band_tag = band_elem.tag
                    if band_tag not in short_to_name:
                        # Ignore TfrxNullBand and other unknown tags
                        continue
                        
                    band_name = short_to_name[band_tag]
                    band_def = components_dict.get(band_name)
                    if band_def is None:
                        continue
                        
                    # Calculate band offsets
                    band_l = float(band_elem.attrib.get('l', band_def.attrib.get('Left', '0')))
                    band_t = float(band_elem.attrib.get('t', band_def.attrib.get('Top', '0')))
                    
                    band_l_pts = band_l * px_to_pts
                    band_t_pts = band_t * px_to_pts
                    
                    # Process child views of the band
                    for child_elem in band_elem:
                        child_tag = child_elem.tag
                        if child_tag not in short_to_name:
                            continue
                            
                        elem_name = short_to_name[child_tag]
                        elem_def = components_dict.get(elem_name)
                        if elem_def is None:
                            continue
                            
                        # Layout coordinates relative to band
                        elem_l = float(elem_def.attrib.get('Left', '0'))
                        elem_t = float(elem_def.attrib.get('Top', '0'))
                        elem_w = float(elem_def.attrib.get('Width', '0'))
                        elem_h = float(elem_def.attrib.get('Height', '0'))
                        
                        # Apply element scale
                        x_pts = margin_left_pts + band_l_pts + (elem_l * px_to_pts)
                        y_from_top_pts = margin_top_pts + band_t_pts + (elem_t * px_to_pts)
                        w_pts = elem_w * px_to_pts
                        h_pts = elem_h * px_to_pts
                        
                        # Convert Y coordinate to ReportLab system (starts at bottom left)
                        y_pts = page_height_pts - y_from_top_pts - h_pts
                        
                        elem_type = elem_def.tag
                        
                        if elem_type in ("TfrxMemoView", "TfrxSysMemoView"):
                            text = child_elem.attrib.get("u")
                            if text is None:
                                text = elem_def.attrib.get("Text", "")
                            
                            self.draw_text_memo(pdf_canvas, text, x_pts, y_pts, w_pts, h_pts, elem_def, total_pages)
                            
                        elif elem_type == "TfrxLineView":
                            self.draw_line_view(pdf_canvas, x_pts, y_from_top_pts, w_pts, h_pts, elem_def, page_height_pts)
                            
                        elif elem_type == "TfrxPictureView":
                            img_idx_str = child_elem.attrib.get("ImageIndex")
                            if img_idx_str and img_idx_str.isdigit():
                                img_idx = int(img_idx_str)
                                png_file = converted_images.get(img_idx)
                                if png_file and os.path.exists(png_file):
                                    pdf_canvas.drawImage(png_file, x_pts, y_pts, width=w_pts, height=h_pts)
                                else:
                                    self.log(f"Warning: Image index {img_idx} not found in cache.")
                
                pdf_canvas.showPage()
                
            pdf_canvas.save()
            self.log("Conversion complete! PDF successfully created.")
            return True
            
        except Exception as e:
            self.log(f"Error during conversion: {e}")
            import traceback
            traceback.print_exc(file=sys.stdout)
            return False
        finally:
            self.cleanup()

    def draw_text_memo(self, pdf_canvas, text, x, y_bottom, width, height, elem_def, total_pages):
        if not text:
            return
            
        text = text.replace('[TotalPages#]', str(total_pages))
        if not text.strip():
            return
            
        # Parse font properties
        font_height = float(elem_def.attrib.get("Font.Height", "-12"))
        font_size = abs(font_height) * 0.75 # px to pts
        
        font_style = elem_def.attrib.get("Font.Style", "0")
        is_bold = False
        is_italic = False
        is_underline = False
        
        if font_style.isdigit():
            val = int(font_style)
            is_bold = bool(val & 1)
            is_italic = bool(val & 2)
            is_underline = bool(val & 4)
        else:
            is_bold = "fsBold" in font_style
            is_italic = "fsItalic" in font_style
            is_underline = "fsUnderline" in font_style
            
        # Select appropriate registered/standard font
        if self.arial_available:
            if is_bold and is_italic:
                font_name = "Arial-BoldItalic"
            elif is_bold:
                font_name = "Arial-Bold"
            elif is_italic:
                font_name = "Arial-Italic"
            else:
                font_name = "Arial"
        else:
            if is_bold and is_italic:
                font_name = "Helvetica-BoldOblique"
            elif is_bold:
                font_name = "Helvetica-Bold"
            elif is_italic:
                font_name = "Helvetica-Oblique"
            else:
                font_name = "Helvetica"
                
        # Parse text color (BGR in Delphi)
        color_int = int(elem_def.attrib.get("Font.Color", "0"))
        if color_int < 0:
            r, g, b = 0.0, 0.0, 0.0
        else:
            b_val = (color_int >> 16) & 0xFF
            g_val = (color_int >> 8) & 0xFF
            r_val = color_int & 0xFF
            r, g, b = r_val / 255.0, g_val / 255.0, b_val / 255.0
            
        # Horizontal Alignments
        halign_str = elem_def.attrib.get("HAlign", "haLeft")
        if halign_str == "haCenter":
            align = TA_CENTER
        elif halign_str == "haRight":
            align = TA_RIGHT
        elif halign_str == "haBlock":
            align = TA_JUSTIFY
        else:
            align = TA_LEFT
            
        # Prepare text for ReportLab
        formatted_text = prepare_text(text)
        if is_underline:
            formatted_text = f"<u>{formatted_text}</u>"
            
        # Create a style
        style = ParagraphStyle(
            name=f"style_{id(elem_def)}_{hash(text)}",
            fontName=font_name,
            fontSize=font_size,
            leading=max(font_size * 1.2, font_size + 2),
            textColor=RLColor(r, g, b),
            alignment=align
        )
        
        p = Paragraph(formatted_text, style)
        
        # Determine wrapped size of paragraph
        w_wrapped, h_wrapped = p.wrap(width, height)
        
        # Vertical alignment
        valign_str = elem_def.attrib.get("VAlign", "vaTop")
        if valign_str == "vaCenter":
            draw_y = y_bottom + (height - h_wrapped) / 2
        elif valign_str == "vaBottom":
            draw_y = y_bottom
        else: # vaTop
            draw_y = y_bottom + height - h_wrapped
            
        p.drawOn(pdf_canvas, x, draw_y)

    def draw_line_view(self, pdf_canvas, x1, y1_from_top, w_pts, h_pts, elem_def, page_height_pts):
        # Translate endpoints relative to page height
        # Width and height of line determines endpoints
        # Horizontal line has h_pts = 0
        # Vertical line has w_pts = 0
        x2 = x1 + w_pts
        y2_from_top = y1_from_top + h_pts
        
        y1 = page_height_pts - y1_from_top
        y2 = page_height_pts - y2_from_top
        
        # Line width
        width_val = float(elem_def.attrib.get("Frame.Width", "1"))
        width_pts = width_val * 0.75
        
        # Color
        color_str = elem_def.attrib.get("Frame.Color", "0")
        color_int = int(color_str)
        if color_int < 0:
            r, g, b = 0.0, 0.0, 0.0
        else:
            b_val = (color_int >> 16) & 0xFF
            g_val = (color_int >> 8) & 0xFF
            r_val = color_int & 0xFF
            r, g, b = r_val / 255.0, g_val / 255.0, b_val / 255.0
            
        pdf_canvas.saveState()
        pdf_canvas.setLineWidth(width_pts)
        pdf_canvas.setStrokeColor(RLColor(r, g, b))
        pdf_canvas.line(x1, y1, x2, y2)
        pdf_canvas.restoreState()

    def cleanup(self):
        """Removes temporary converted image files."""
        for path in self.temp_images:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except Exception:
                    pass

# --- GUI Application Implementation ---
def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    
    root = tk.Tk()
    root.title("FP3 to PDF Converter")
    root.geometry("680x480")
    root.minsize(600, 400)
    
    # Modern dark theme styles
    bg_dark = "#1e1e1e"
    bg_card = "#252526"
    fg_white = "#ffffff"
    fg_gray = "#8e8e93"
    accent_blue = "#007acc"
    accent_hover = "#1f97e8"
    accent_green = "#2ea44f"
    
    root.configure(bg=bg_dark)
    
    style = ttk.Style()
    style.theme_use("clam")
    
    # Configure colors
    style.configure(".", background=bg_dark, foreground=fg_white)
    style.configure("TFrame", background=bg_dark)
    style.configure("Card.TFrame", background=bg_card, borderwidth=1, relief="solid")
    
    style.configure("TLabel", background=bg_dark, foreground=fg_white, font=("Segoe UI", 10))
    style.configure("Header.TLabel", background=bg_dark, foreground=fg_white, font=("Segoe UI Semibold", 16))
    style.configure("Sub.TLabel", background=bg_dark, foreground=fg_gray, font=("Segoe UI", 9))
    style.configure("Card.TLabel", background=bg_card, foreground=fg_white, font=("Segoe UI", 10))
    
    # Text Field styling
    style.configure("TEntry", fieldbackground=bg_card, foreground=fg_white, bordercolor="#3e3e3e", lightcolor="#3e3e3e", darkcolor="#3e3e3e", font=("Segoe UI", 10))
    
    # Button styling
    style.configure("TButton", background="#333333", foreground=fg_white, borderwidth=0, font=("Segoe UI Semibold", 10), padding=6)
    style.map("TButton", background=[("active", "#444444")])
    
    style.configure("Action.TButton", background=accent_blue, foreground=fg_white, borderwidth=0, font=("Segoe UI Semibold", 11), padding=10)
    style.map("Action.TButton", background=[("active", accent_hover)])
    
    # Layout Grid Configuration
    root.rowconfigure(1, weight=1)
    root.columnconfigure(0, weight=1)
    
    # Header Area
    header_frame = ttk.Frame(root, padding=15)
    header_frame.grid(row=0, column=0, sticky="ew")
    
    title_label = ttk.Label(header_frame, text="FastReport FP3 to PDF Converter", style="Header.TLabel")
    title_label.pack(anchor="w")
    desc_label = ttk.Label(header_frame, text="Native offline conversion for FastReport prepared reports (.fp3) on Windows", style="Sub.TLabel")
    desc_label.pack(anchor="w", pady=(2, 0))
    
    # Main Content Area
    content_frame = ttk.Frame(root, padding=15)
    content_frame.grid(row=1, column=0, sticky="nsew")
    content_frame.columnconfigure(0, weight=1)
    content_frame.rowconfigure(2, weight=1)
    
    # File pickers inside a Card Frame
    card_frame = ttk.Frame(content_frame, style="Card.TFrame", padding=15)
    card_frame.grid(row=0, column=0, sticky="ew", pady=(0, 15))
    card_frame.columnconfigure(1, weight=1)
    
    # Border styling for card
    # ttk.Frame does not support bordercolor directly; use style settings instead.
    
    # Input File Picker
    lbl_input = ttk.Label(card_frame, text="Source FP3 File:", style="Card.TLabel")
    lbl_input.grid(row=0, column=0, sticky="w", pady=5)
    
    val_input = tk.StringVar()
    entry_input = ttk.Entry(card_frame, textvariable=val_input, font=("Segoe UI", 10))
    entry_input.grid(row=0, column=1, sticky="ew", padx=(10, 5), pady=5)
    
    def browse_input():
        filepath = filedialog.askopenfilename(
            filetypes=[("FastReport Prepared Report", "*.fp3"), ("All Files", "*.*")]
        )
        if filepath:
            val_input.set(filepath)
            # Propose default output path if empty
            if not val_output.get():
                base, _ = os.path.splitext(filepath)
                val_output.set(base + ".pdf")
                
    btn_browse_in = ttk.Button(card_frame, text="Browse...", command=browse_input)
    btn_browse_in.grid(row=0, column=2, pady=5)
    
    # Output File Picker
    lbl_output = ttk.Label(card_frame, text="Destination PDF:", style="Card.TLabel")
    lbl_output.grid(row=1, column=0, sticky="w", pady=5)
    
    val_output = tk.StringVar()
    entry_output = ttk.Entry(card_frame, textvariable=val_output, font=("Segoe UI", 10))
    entry_output.grid(row=1, column=1, sticky="ew", padx=(10, 5), pady=5)
    
    def browse_output():
        filepath = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF Document", "*.pdf"), ("All Files", "*.*")]
        )
        if filepath:
            val_output.set(filepath)
            
    btn_browse_out = ttk.Button(card_frame, text="Browse...", command=browse_output)
    btn_browse_out.grid(row=1, column=2, pady=5)
    
    # Log / Status Box
    log_label = ttk.Label(content_frame, text="Process Output Log:")
    log_label.grid(row=1, column=0, sticky="w", pady=(0, 5))
    
    log_text = tk.Text(
        content_frame,
        height=10,
        bg="#181818",
        fg="#e1e1e1",
        insertbackground="white",
        font=("Consolas", 9),
        borderwidth=1,
        relief="solid",
        padx=5,
        pady=5
    )
    log_text.grid(row=2, column=0, sticky="nsew", pady=(0, 15))
    
    # Log scrollbar
    scrollbar = ttk.Scrollbar(content_frame, orient="vertical", command=log_text.yview)
    scrollbar.grid(row=2, column=0, sticky="nes", pady=(0, 15))
    log_text.configure(yscrollcommand=scrollbar.set)
    
    # Thread communication queue
    log_queue = queue.Queue()
    
    def log_gui(message):
        log_queue.put(message)
        
    def check_log_queue():
        while not log_queue.empty():
            msg = log_queue.get_nowait()
            log_text.insert(tk.END, msg + "\n")
            log_text.see(tk.END)
        root.after(100, check_log_queue)
        
    root.after(100, check_log_queue)
    
    # Convert execution
    is_converting = False
    
    def start_conversion():
        nonlocal is_converting
        if is_converting:
            return
            
        fp3_path = val_input.get().strip()
        pdf_path = val_output.get().strip()
        
        if not fp3_path:
            messagebox.showerror("Missing Information", "Please select a source FP3 file to convert.")
            return
        if not pdf_path:
            messagebox.showerror("Missing Information", "Please specify a destination PDF file path.")
            return
            
        is_converting = True
        btn_convert.configure(state="disabled", text="Converting...")
        log_text.delete("1.0", tk.END)
        
        def run_thread():
            try:
                converter = FP3Converter(fp3_path, pdf_path, log_callback=log_gui)
                success = converter.convert()
                if success:
                    log_gui("\nSUCCESS: PDF Generated successfully.")
                    # Show complete popup
                    root.after(100, lambda: messagebox.showinfo("Conversion Complete", f"PDF successfully generated:\n{pdf_path}"))
                else:
                    log_gui("\nFAILURE: PDF generation encountered errors.")
                    root.after(100, lambda: messagebox.showerror("Conversion Failed", "PDF conversion failed. Check the log for details."))
            except Exception as ex:
                log_gui(f"\nCRITICAL ERROR: {ex}")
                root.after(100, lambda: messagebox.showerror("Error", f"An unexpected error occurred:\n{ex}"))
            finally:
                nonlocal is_converting
                is_converting = False
                root.after(100, lambda: btn_convert.configure(state="normal", text="Convert to PDF"))
                
        threading.Thread(target=run_thread, daemon=True).start()
        
    btn_convert = ttk.Button(content_frame, text="Convert to PDF", style="Action.TButton", command=start_conversion)
    btn_convert.grid(row=3, column=0, sticky="ew")
    
    log_gui("Ready to convert. Choose a file and click 'Convert to PDF'.")
    root.mainloop()

# --- Main CLI Entrypoint ---
if __name__ == "__main__":
    # If no arguments provided, or --gui argument is present, launch the desktop app
    if len(sys.argv) == 1 or "--gui" in sys.argv:
        try:
            run_gui()
        except ImportError as err:
            print(f"Error loading GUI (Tkinter might not be installed): {err}")
            print("Running in CLI fallback mode.")
            print("Usage: python fp3_to_pdf.py <input.fp3> [output.pdf]")
    else:
        # CLI Mode
        input_file = sys.argv[1]
        if input_file in ("-h", "--help"):
            print("FP3 to PDF Converter CLI")
            print("Usage: python fp3_to_pdf.py <input.fp3> [output.pdf] [--gui]")
            sys.exit(0)
            
        if not os.path.exists(input_file):
            print(f"Error: Input file '{input_file}' does not exist.")
            sys.exit(1)
            
        if len(sys.argv) >= 3 and not sys.argv[2].startswith("--"):
            output_file = sys.argv[2]
        else:
            base, _ = os.path.splitext(input_file)
            output_file = base + ".pdf"
            
        print(f"Starting conversion of '{input_file}' to '{output_file}'...")
        converter = FP3Converter(input_file, output_file)
        success = converter.convert()
        if not success:
            sys.exit(1)
