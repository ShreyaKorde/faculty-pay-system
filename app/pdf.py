import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

def payslip_pdf(p, fac, month):
    st = getSampleStyleSheet()
    rows = [["Item", "Qty", "Amount"]]
    for name, l in p.breakdown["classes"].items():
        rows.append([f"Classes - {name}", l["count"], f"{l['amount']:.2f}"])
    for d in p.breakdown["duties"]:
        rows.append([d["duty"], d["units"], f"{d['amount']:.2f}"])
    rows += [["Gross", "", f"{p.gross:.2f}"], ["Deductions", "", f"{p.deductions:.2f}"], ["Net pay", "", f"{p.net:.2f}"]]
    t = Table(rows, colWidths=[300, 60, 100])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2b59c3")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                           ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                           ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4).build([
        Paragraph("Payslip", st["Title"]),
        Paragraph(f"{fac.name} &nbsp;|&nbsp; {fac.designation}, {fac.department}", st["Normal"]),
        Paragraph(f"Month: {month}", st["Normal"]), Spacer(1, 16), t])
    return buf.getvalue()
