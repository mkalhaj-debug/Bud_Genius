import os
import sys

# Ensure headless Qt offscreen platform if running in CI / non-GUI shell
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import FreeCAD
    import Part
    import TechDraw
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QPdfWriter, QPageSize, QPageLayout, QPainter
    from PySide6.QtCore import QSizeF, QMarginsF
    from PySide6.QtSvg import QSvgRenderer
    FREECAD_MODULES_AVAILABLE = True
except ImportError as e:
    FREECAD_MODULES_AVAILABLE = False


def create_engineering_drawing_pdf():
    output_dir = os.path.join(
        os.environ.get("BUD_TOOL_OUTPUT_DIR", r"./workspace_data/Desktop_Outputs"),
        "CAD_Drawings",
    )
    os.makedirs(output_dir, exist_ok=True)
    
    fcstd_path = os.path.join(output_dir, "Mechanical_Mount_Bracket.FCStd")
    dxf_path = os.path.join(output_dir, "Mechanical_Mount_Bracket.dxf")
    svg_path = os.path.join(output_dir, "Mechanical_Mount_Bracket_Drawing.svg")
    pdf_path = os.path.join(output_dir, "Mechanical_Mount_Bracket_Drawing.pdf")

    # 1. Create FreeCAD Document
    doc = FreeCAD.newDocument("Mechanical_Bracket")

    # 2. Construct 3D Parametric Solid Part (Flanged Mounting Bracket)
    # Base flange: 120mm x 80mm x 15mm
    base_plate = Part.makeBox(120, 80, 15)
    # Vertical upright: 25mm x 80mm x 65mm
    upright = Part.makeBox(25, 80, 65, FreeCAD.Vector(0, 0, 15))
    bracket = base_plate.fuse(upright)

    # Main bore in upright (diameter 30mm, radius 15mm)
    bore = Part.makeCylinder(15, 60, FreeCAD.Vector(0, 40, 50), FreeCAD.Vector(1, 0, 0))
    bracket = bracket.cut(bore)

    # 4 Bolt mounting holes in base (diameter 10mm, radius 5mm)
    for bx, by in [(45, 20), (105, 20), (45, 60), (105, 60)]:
        hole = Part.makeCylinder(5, 30, FreeCAD.Vector(bx, by, -5), FreeCAD.Vector(0, 0, 1))
        bracket = bracket.cut(hole)

    # Add 3D Part feature to Document
    part_obj = doc.addObject("Part::Feature", "MountingBracket")
    part_obj.Shape = bracket
    doc.recompute()

    # 3. Setup TechDraw Page with Standard ISO Template
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    
    res_dir = FreeCAD.getResourceDir()
    iso_template = os.path.join(res_dir, "Mod", "TechDraw", "Templates", "ISO", "A4_Landscape_ISO5457_minimal.svg")
    if not os.path.exists(iso_template):
        iso_template = os.path.join(res_dir, "Mod", "TechDraw", "Templates", "Default_Template_A4_Landscape.svg")
    
    template.Template = iso_template
    page.Template = template

    # 4. Create Orthographic & Isometric 2D Projections (Hidden Line Removal / HLR)
    # Front View (along Y axis)
    view_front = doc.addObject("TechDraw::DrawViewPart", "FrontView")
    view_front.Source = [part_obj]
    view_front.Direction = FreeCAD.Vector(0, -1, 0)
    view_front.X = 75
    view_front.Y = 85
    view_front.Scale = 0.75
    page.addView(view_front)

    # Top View (along Z axis)
    view_top = doc.addObject("TechDraw::DrawViewPart", "TopView")
    view_top.Source = [part_obj]
    view_top.Direction = FreeCAD.Vector(0, 0, 1)
    view_top.X = 75
    view_top.Y = 150
    view_top.Scale = 0.75
    page.addView(view_top)

    # Right Side View (along X axis)
    view_right = doc.addObject("TechDraw::DrawViewPart", "RightView")
    view_right.Source = [part_obj]
    view_right.Direction = FreeCAD.Vector(1, 0, 0)
    view_right.X = 165
    view_right.Y = 85
    view_right.Scale = 0.75
    page.addView(view_right)

    # Isometric View
    view_iso = doc.addObject("TechDraw::DrawViewPart", "IsoView")
    view_iso.Source = [part_obj]
    view_iso.Direction = FreeCAD.Vector(1, -1, 1)
    view_iso.X = 210
    view_iso.Y = 150
    view_iso.Scale = 0.6
    page.addView(view_iso)

    doc.recompute()

    # 5. Save FreeCAD Native 3D Project File (.FCStd)
    doc.saveAs(fcstd_path)
    print(f"✓ FreeCAD 3D Model Saved: {fcstd_path}")

    # 6. Export Universal 2D CAD File (.dxf)
    TechDraw.writeDXFPage(page, dxf_path)
    print(f"✓ 2D CAD DXF Exported: {dxf_path} ({os.path.getsize(dxf_path)} bytes)")

    # 7. Assemble Complete ISO 5457 Vector SVG
    with open(iso_template, "r", encoding="utf-8") as tf:
        template_svg = tf.read()

    # Extract views SVG and embed with proper translations
    views_content = []
    # Add annotations and labels
    views_content.append('''
    <g id="DrawingTitles" font-family="Arial, Helvetica, sans-serif" font-size="3.5" font-weight="bold" fill="#000000">
        <text x="75" y="45" text-anchor="middle">FRONT VIEW (1:1.33)</text>
        <text x="75" y="112" text-anchor="middle">TOP VIEW (1:1.33)</text>
        <text x="165" y="45" text-anchor="middle">RIGHT VIEW (1:1.33)</text>
        <text x="210" y="112" text-anchor="middle">ISOMETRIC VIEW</text>
    </g>
    <g id="TitleBlockInfo" font-family="Arial, Helvetica, sans-serif" font-size="3" fill="#000000">
        <text x="195" y="196">TITLE: MOUNTING BRACKET FLANGE</text>
        <text x="195" y="200">DESIGNER: MK-Al-Haj (MK-PC)</text>
        <text x="195" y="204">ENGINE: BudGenius / FreeCAD 1.1</text>
        <text x="260" y="200">SIZE: A4</text>
        <text x="260" y="204">UNITS: mm</text>
    </g>
    ''')

    for v in page.Views:
        v_svg = TechDraw.viewPartAsSvg(v)
        # TechDraw coordinate system: Y is inverted from SVG origin (210mm total height)
        v_x = float(v.X.Value) if hasattr(v.X, 'Value') else float(v.X)
        v_y = float(v.Y.Value) if hasattr(v.Y, 'Value') else float(v.Y)
        svg_y = 210.0 - v_y
        scale_val = float(v.Scale)
        views_content.append(f'<g id="{v.Name}" transform="translate({v_x}, {svg_y}) scale({scale_val})">\n{v_svg}\n</g>')

    # Inject views before closing </svg>
    svg_final = template_svg.replace("</svg>", "\n".join(views_content) + "\n</svg>")
    with open(svg_path, "w", encoding="utf-8") as sf:
        sf.write(svg_final)
    print(f"✓ Vector SVG Assembled: {svg_path} ({os.path.getsize(svg_path)} bytes)")

    # 8. Convert to Crisp Engineering Vector PDF via PySide6
    app = QApplication.instance() or QApplication(sys.argv)
    renderer = QSvgRenderer(svg_path)
    
    writer = QPdfWriter(pdf_path)
    writer.setPageSize(QPageSize(QSizeF(297, 210), QPageSize.Millimeter))
    layout = QPageLayout(
        QPageSize(QSizeF(297, 210), QPageSize.Millimeter),
        QPageLayout.Landscape,
        QMarginsF(0, 0, 0, 0),
        QPageLayout.Millimeter
    )
    writer.setPageLayout(layout)
    writer.setResolution(300) # 300 DPI vector rendering

    painter = QPainter(writer)
    page_rect = layout.paintRectPixels(300)
    renderer.render(painter, page_rect)
    painter.end()

    print(f"✓ Publication Engineering PDF Exported: {pdf_path} ({os.path.getsize(pdf_path)} bytes)")
    FreeCAD.closeDocument(doc.Name)
    return pdf_path

if __name__ == "__main__":
    if not FREECAD_MODULES_AVAILABLE:
        print("[NOTICE] FreeCAD 1.1 Python environment not detected. Run with FreeCAD embedded Python:")
        print(r'  "C:\Program Files\FreeCAD 1.1\bin\python.exe" test_freecad_cad_pdf.py')
        sys.exit(0)
    create_engineering_drawing_pdf()