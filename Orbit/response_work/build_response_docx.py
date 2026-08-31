from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUTPUT = Path(r"E:\MyPaper\20260828_Mobicom_Demo_SDCTwin\Response_to_Prof_Wen.docx")


NAVY = "1F4E79"
BLUE = "2E74B5"
INK = "1F2937"
MUTED = "5B6573"
LIGHT_FILL = "F3F6F9"
EXCERPT_FILL = "F7FAFC"
GREEN = "2E7D32"
AMBER = "8A5A00"
RED = "B42318"
RULE = "D7DEE8"


def set_run_font(run, name="Calibri", size=None, color=None, bold=None, italic=None):
    run.font.name = name
    run._element.get_or_add_rPr()
    run._element.rPr.rFonts.set(qn("w:ascii"), name)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), name)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_paragraph_shading(paragraph, fill):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = p_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        p_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_left_border(paragraph, color, size=12, space=8):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    left = p_bdr.find(qn("w:left"))
    if left is None:
        left = OxmlElement("w:left")
        p_bdr.append(left)
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), str(size))
    left.set(qn("w:space"), str(space))
    left.set(qn("w:color"), color)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_table_geometry(table, widths_dxa):
    total = sum(widths_dxa)
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), "120")
    tbl_ind.set(qn("w:type"), "dxa")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(width))
        grid.append(grid_col)

    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths_dxa[idx]))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("Page ")
    set_run_font(run, size=9, color=MUTED)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_separate = OxmlElement("w:fldChar")
    fld_separate.set(qn("w:fldCharType"), "separate")
    value = OxmlElement("w:t")
    value.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_begin, instr, fld_separate, value, fld_end])


def add_label_paragraph(doc, label, text, color=INK, italic=False, before=0, after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.1
    p.paragraph_format.keep_together = label.startswith("Response.")
    r = p.add_run(label)
    set_run_font(r, size=10.5, color=NAVY, bold=True)
    r = p.add_run(text)
    set_run_font(r, size=10.5, color=color, italic=italic)
    return p


def add_status(doc, status):
    color = {"Addressed": GREEN, "Partially addressed": AMBER, "Pending": RED}[status]
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    r = p.add_run("STATUS  ")
    set_run_font(r, size=9, color=MUTED, bold=True)
    r = p.add_run(status.upper())
    set_run_font(r, size=9, color=color, bold=True)
    return p


def add_comment_box(doc, comment):
    blocks = [x.strip() for x in comment.split("\n\n") if x.strip()]
    for idx, block in enumerate(blocks):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.18)
        p.paragraph_format.right_indent = Inches(0.12)
        p.paragraph_format.space_before = Pt(5 if idx == 0 else 0)
        p.paragraph_format.space_after = Pt(5 if idx == len(blocks) - 1 else 3)
        p.paragraph_format.line_spacing = 1.06
        set_paragraph_shading(p, LIGHT_FILL)
        set_left_border(p, BLUE, size=12, space=8)
        r = p.add_run(block)
        set_run_font(r, size=9.5, color=MUTED, italic=True)


def add_excerpt(doc, location, excerpt):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run("Location: ")
    set_run_font(r, size=9.5, color=NAVY, bold=True)
    r = p.add_run(location)
    set_run_font(r, size=9.5, color=MUTED)

    for idx, block in enumerate([x.strip() for x in excerpt.split("\n\n") if x.strip()]):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.right_indent = Inches(0.12)
        p.paragraph_format.space_before = Pt(2 if idx == 0 else 0)
        p.paragraph_format.space_after = Pt(6 if idx == len(excerpt.split("\n\n")) - 1 else 3)
        p.paragraph_format.line_spacing = 1.06
        set_paragraph_shading(p, EXCERPT_FILL)
        set_left_border(p, RULE, size=8, space=8)
        r = p.add_run(block)
        set_run_font(r, size=9.5, color=INK, italic=True)


def add_item(doc, title, comment, status, response, location=None, excerpt=None, remaining=None):
    h = doc.add_paragraph(style="Heading 2")
    h.paragraph_format.keep_with_next = True
    h.add_run(title)
    add_comment_box(doc, comment)
    add_status(doc, status)
    add_label_paragraph(doc, "Response. ", response)
    if location and excerpt:
        add_excerpt(doc, location, excerpt)
    if remaining:
        add_label_paragraph(doc, "Remaining action. ", remaining, color=RED, before=1, after=8)


doc = Document()
section = doc.sections[0]
section.page_width = Inches(8.5)
section.page_height = Inches(11)
section.top_margin = Inches(0.82)
section.bottom_margin = Inches(0.78)
section.left_margin = Inches(0.9)
section.right_margin = Inches(0.9)
section.header_distance = Inches(0.38)
section.footer_distance = Inches(0.4)

styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Calibri"
normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
normal.font.size = Pt(10.5)
normal.font.color.rgb = RGBColor.from_string(INK)
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.1

for style_name, size, color, before, after in (
    ("Heading 1", 16, NAVY, 16, 8),
    ("Heading 2", 12.5, BLUE, 12, 5),
    ("Heading 3", 11, NAVY, 8, 4),
):
    style = styles[style_name]
    style.font.name = "Calibri"
    style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    style.font.size = Pt(size)
    style.font.bold = True
    style.font.color.rgb = RGBColor.from_string(color)
    style.paragraph_format.space_before = Pt(before)
    style.paragraph_format.space_after = Pt(after)
    style.paragraph_format.keep_with_next = True

if "Response Meta" not in styles:
    meta_style = styles.add_style("Response Meta", WD_STYLE_TYPE.PARAGRAPH)
else:
    meta_style = styles["Response Meta"]
meta_style.font.name = "Calibri"
meta_style.font.size = Pt(10)
meta_style.font.color.rgb = RGBColor.from_string(MUTED)
meta_style.paragraph_format.space_after = Pt(2)

header = section.header
hp = header.paragraphs[0]
hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
hp.paragraph_format.space_after = Pt(0)
r = hp.add_run("RESPONSE TO PROF. WEN'S COMMENTS")
set_run_font(r, size=8.5, color=MUTED, bold=True)

footer = section.footer
fp = footer.paragraphs[0]
add_page_number(fp)

title = doc.add_paragraph()
title.paragraph_format.space_before = Pt(12)
title.paragraph_format.space_after = Pt(3)
r = title.add_run("Point-by-Point Response to Prof. Wen's Comments")
set_run_font(r, size=22, color=NAVY, bold=True)

subtitle = doc.add_paragraph()
subtitle.paragraph_format.space_after = Pt(14)
r = subtitle.add_run("Manuscript: “Demo: OrbitWiz — A Cognitive Digital Twin for Space Data Center Design and Evaluation”")
set_run_font(r, size=11.5, color=MUTED, italic=True)

for label, value in (
    ("To", "Prof. Wen"),
    ("From", "The authors"),
    ("Date", "29 August 2026"),
    ("Document status", "Revised draft with outstanding actions explicitly identified"),
):
    p = doc.add_paragraph(style="Response Meta")
    r = p.add_run(f"{label}: ")
    set_run_font(r, size=10, color=INK, bold=True)
    r = p.add_run(value)
    set_run_font(r, size=10, color=MUTED)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(12)
p.paragraph_format.space_after = Pt(7)
p.paragraph_format.line_spacing = 1.12
r = p.add_run("Dear Professor Wen,")
set_run_font(r, size=10.5, color=INK)

p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(7)
p.paragraph_format.line_spacing = 1.12
r = p.add_run(
    "Thank you for your detailed and constructive comments. We have carefully revised the manuscript point by point. "
    "The revised version now foregrounds the accelerator-swap scenario, removes the misleading orbit-position error, "
    "adds implementation and serving details, and states the use of NVIDIA Omniverse explicitly. The responses below "
    "also identify the issues that are not yet fully resolved in the current three-page draft."
)
set_run_font(r, size=10.5, color=INK)

p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(10)
r = p.add_run("Status key: ")
set_run_font(r, size=9.5, color=MUTED, bold=True)
for idx, (label, color) in enumerate((("Addressed", GREEN), ("Partially addressed", AMBER), ("Pending", RED))):
    if idx:
        sep = p.add_run("   |   ")
        set_run_font(sep, size=9.5, color=RULE)
    rr = p.add_run(label)
    set_run_font(rr, size=9.5, color=color, bold=True)

doc.add_heading("Overall Assessment", level=1)
add_comment_box(
    doc,
    "This is a solid, well-scoped demo with a real artifact behind it, and the topic is timely for MobiCom. "
    "My honest read is borderline accept as submitted — the concept and system are strong, but the write-up undersells "
    "the contribution and the validation has one claim that will actively hurt your credibility with a careful reviewer. "
    "Most of the problems are fixable inside the page limit.\n\n"
    "The single biggest issue: Section 3 does not demonstrate the thing you claim is novel."
)
add_status(doc, "Partially addressed")
add_label_paragraph(
    doc,
    "Response. ",
    "We appreciate this candid assessment. We revised the manuscript to make the main contribution more concrete and auditable. "
    "In particular, Section 3 now demonstrates accelerator replacement on a fixed satellite platform and reports the resulting "
    "thermal-throttling and sustained-throughput behavior. We also replaced the uninformative orbit-position agreement with "
    "eclipse and access-window timing errors. Independent thermal validation and several reporting details still require completion, "
    "as stated below."
)

doc.add_heading("Major Issues", level=1)

add_item(
    doc,
    "Comment 1. Demonstration and contribution are mismatched",
    "Your stated delta over prior work — especially over Rhone, which was a MobiCom demo last year — is generalization: "
    "assembling arbitrary satellite/accelerator combinations from SimReady assets and rebuilding the coupled models automatically. "
    "That is the one column in Table 1 where you claim a clear win.\n\n"
    "But the demo you describe is a DD-SSO vs. Walker energy-harvest comparison. A reviewer will immediately note that STK can do "
    "orbit and rough power, and it already gets ✓ in your own table for orbit. You are showcasing the least differentiated capability "
    "you have. Meanwhile the two features that would actually prove generalization — radiator-coating comparison at satellite level, "
    "and LLM inference under thermal throttling at task level — are promised in the abstract and then never shown.\n\n"
    "Restructure Section 3 around a swap: same bus, swap H100 → GB200, watch the thermal network rebuild, watch the radiator saturate, "
    "watch token throughput collapse. That is the demo only you can run, and it is the one that will draw a crowd at the booth.",
    "Partially addressed",
    "We agree that the previous constellation comparison did not demonstrate OrbitWiz's main differentiating capability. We therefore "
    "restructured Section 3 around an accelerator swap on the same satellite platform. Figure 2 now compares an H200 and a V100 under "
    "the same Llama-3.3-70B workload. The simulation shows that the higher-power H200 reaches the thermal-throttling threshold, reduces "
    "its clock frequency, and delivers lower sustained throughput than the lower-power V100. This directly demonstrates the coupled "
    "effects between the computing payload and the satellite thermal system. We also added the workstation configuration used for the demo.",
    "Page 2, Section 3, Figure 2",
    "Figure 2 compares the H200 and V100 running the same Llama-3.3-70B workload on the same satellite platform. The higher-power H200 "
    "reached the 85 °C thermal-throttling threshold, which reduced its clock frequency and limited sustained utilization to 40%. In contrast, "
    "the lower-power V100 stabilized at 41 °C, sustained 69% utilization without throttling, and achieved higher sustained throughput. "
    "Thus, despite its lower peak compute capability, the V100 performed better under the platform's thermal constraints. This experiment "
    "highlights the necessity of system level iterative design.",
    "Add a concise walk-up interaction script and explicitly state the booth power and network requirements. The current manuscript gives the "
    "workstation specifications but does not yet state these operational requirements."
)

add_item(
    doc,
    "Comment 2. Orbit validation number is self-defeating",
    "Reporting agreement with STK to 2.9 × 10⁻¹⁰ km does not read as high fidelity — it reads as evidence that you and STK are running the "
    "same public SGP4 propagator, so the comparison validates nothing. Worse, quoting sub-picometre agreement as a validation result signals "
    "to a reviewer that the paper's other error figures may be similarly uninterrogated. Say plainly that the orbit model is SGP4 and therefore "
    "matches STK by construction, and spend the space on the numbers that are informative: the eclipse-entry/exit and access-window deltas, which "
    "reflect your shadow geometry and station-visibility logic. Also drop the “(0.01%)” on the 0.017° sun-direction figure — a percentage of an angle "
    "has no defensible denominator.",
    "Addressed",
    "We agree. We removed the 2.9 × 10⁻¹⁰ km position-agreement claim and the percentage attached to the angular error. The revised validation now "
    "focuses on quantities that test the surrounding geometry and visibility logic. It reports the Sun-elevation-angle error and the eclipse- and "
    "access-window timing errors over a 24-hour Sun-synchronous-orbit scenario, using GMAT as the reference.",
    "Page 2, Section 3",
    "The orbit dynamics model is compared with the GMAT predictions over 24 h for a representative Sun-synchronous orbit. The error is bounded by "
    "0.017° for the Sun elevation angle, 0.82 s for eclipse-window timing, and 0.91 s for communication access-window timing."
)

add_item(
    doc,
    "Comment 3. Thermal model is central but unvalidated",
    "Every headline claim — throttling, radiator coatings, integrated solar/radiator panels — rests on the thermal network, and it is the one model "
    "with no validation of any kind. Orbit is checked against STK, communication against STK, computing against an H200. Thermal gets nothing. A reviewer "
    "with any aerospace background will stop there. Even a modest check against Thermal Desktop or ESATAN on one canonical geometry, or against published "
    "on-orbit telemetry, would close this. If you cannot get one before the deadline, say explicitly in the paper that thermal validation is ongoing and "
    "name the reference tool you are validating against — an acknowledged gap costs far less than an unnoticed one.",
    "Pending",
    "We agree that independent thermal validation is necessary because the accelerator-swap conclusion depends directly on the thermal model. The current "
    "revised PDF does not yet report an independent thermal comparison or explicitly acknowledge thermal validation as ongoing. We therefore do not consider "
    "this concern resolved.",
    remaining="Before submission, add the available COMSOL comparison and its verified error bound, or state explicitly that thermal validation is ongoing and name "
    "the intended reference tool. The broad statement that the coupled model is validated should be narrowed until this evidence appears in the manuscript."
)

add_item(
    doc,
    "Comment 4. Decode throughput configuration is incomplete",
    "Figure 3 shows decode at roughly 10–35 tok/s for Qwen2.5-7B on an H200. Single-stream decode for a 7B model on that hardware is typically an order of "
    "magnitude higher. If this is per-request at batch size 1 with some unusual serving configuration, or a normalized quantity, you must say so. As printed, "
    "an LLM-systems reviewer — and MobiCom has plenty — will read it as a measurement error and discount the 2.4%/4.2% MAPE along with it. Specify the serving "
    "framework, batch size, input/output sequence lengths, and precision.",
    "Partially addressed",
    "We agree that the serving configuration must be stated for the throughput values to be interpretable. The revised manuscript now specifies FP16 precision, "
    "a prefill batch size of 2 with 4,096 input tokens, and a decode batch size of 4 with a 32K-token context. These additions substantially clarify the scale of "
    "the reported throughput.",
    "Page 2, Section 3, Figure 3",
    "As shown in Figure 3, the token throughput model is compared with the hardware implementations of Qwen2.5-7B-Instruct (FP16) on the NVIDIA H200. Prefill is "
    "configured with a batch size of 2 and an input length of 4,096 tokens, and decode with a batch size of 4 and a context length of 32K tokens.",
    "Add the serving framework and the output sequence length or generation length. If the plotted value is per request, per sequence, or otherwise normalized, "
    "state this explicitly in the text or figure caption."
)

add_item(
    doc,
    "Comment 5. Calibration and validation may use the same data",
    "You write that the computing model is “calibrated against published power capping measurements” and then validate it against a power-capping sweep. If the "
    "H200/Qwen2.5-7B measurement is held out from calibration, state that explicitly. If it is not, the MAPE is a fit residual, not a validation, and should not be "
    "presented as one.",
    "Partially addressed",
    "We agree that calibration and validation must not be conflated. The revised manuscript removes the statement that the computing model is calibrated against "
    "published power-capping measurements and now describes the comparison directly as a comparison with hardware measurements. However, the current text still "
    "does not state whether the H200/Qwen2.5-7B sweep was held out from model construction.",
    "Page 2, Section 3, Figure 3",
    "The coupled system dynamic model is validated against established simulators or measurements on hardware. As shown in Figure 3, the token throughput model is "
    "compared with the hardware implementations of Qwen2.5-7B-Instruct (FP16) on the NVIDIA H200.",
    "Confirm the data split. If the sweep was held out, state this explicitly. If the same measurements were used to fit the model, describe the 2.4% and 4.2% values "
    "as fitting errors or residuals rather than validation errors."
)

doc.add_heading("Medium Issues", level=1)

add_item(
    doc,
    "Comment 6. MobiCom framing remains weak",
    "Your motivation is a networking argument — Earth-observation data outstripping downlink capacity — but nothing in the demo closes that loop. The most MobiCom-native "
    "result you could show is the downlink-versus-on-orbit-compute tradeoff: how many GB of downlink does a given inference workload displace, and how does that shift with "
    "ISL topology or ground-station placement? You have all the models to compute it. Right now the demo reads as an aerospace mission-analysis tool at a networking conference.",
    "Pending",
    "We agree that a quantitative downlink-versus-on-orbit-compute result would strengthen the connection to MobiCom. The revised manuscript retains the downlink-capacity "
    "motivation and includes communication access windows and link bandwidth in the coupled model, but it does not yet report the suggested networking tradeoff.",
    remaining="If space permits, add one compact metric linking on-orbit inference to displaced downlink volume, ISL topology, or ground-station access. Otherwise, narrow the "
    "networking motivation so that it does not promise an evaluation that the demo does not show."
)

add_item(
    doc,
    "Comment 7. Table 1 needs operational criteria",
    "✓/◦/– are undefined for every column, and SDCTwin takes ✓ across the board. That pattern is always read as self-serving unless the bar is stated. One sentence per "
    "column defining what earns a ✓ would make the table persuasive instead of defensive. Separately, marking STK “–” on thermal is arguably unfair framing, since thermal is "
    "out of scope for STK by design rather than a deficiency; and your dismissal of Rhone rests on a single sentence about fixed geometry, which is thin for your closest competitor "
    "at your own venue.",
    "Partially addressed",
    "We added a legend defining the three symbols and revised the surrounding text to explain the scope of each simulator, including the fact that Rhone builds its models from "
    "measurements of existing satellites and chips. This improves readability, but it does not yet define the operational threshold for each capability column or fully resolve the "
    "fairness concern about out-of-scope features.",
    "Page 1, Table 1 and the paragraph below it",
    "The ✓ stands for supported. The ◦ stands for partial supported. The – stands for absent.\n\n"
    "COTE and Rhone model computing and power, but COTE has no thermal model and Rhone builds its models from measurements of existing satellites and chips.",
    "Replace “partial supported” with “partially supported,” define what earns each mark for every column, and state that the table compares functional coverage rather than product quality. "
    "Clarify that STK's thermal entry reflects scope, not a deficiency, and give a more evidence-based distinction from Rhone."
)

add_item(
    doc,
    "Comment 8. State the implementation base plainly",
    "RTX, USD, SimReady, and Kit App Streaming make it clear this is built on NVIDIA Omniverse, but the paper never says so. Reviewers dislike inferring the platform from the "
    "reference list. Say what is Omniverse, what is yours, and — importantly for a demo — whether others can obtain and run it. The GitHub link currently offers videos only; "
    "if code or the asset library will be released, say so.",
    "Partially addressed",
    "We now state explicitly that NVIDIA Omniverse provides modular asset management, real-time rendering, and interactive visualization. The subsequent paragraphs separately "
    "describe OrbitWiz's component asset database, coupled sub-models, dependency-based model construction, hot reload, and evaluation metrics. This makes the platform boundary "
    "substantially clearer.",
    "Page 2, opening paragraph of Section 2",
    "The NVIDIA Omniverse is utilized for basic functions, including modular asset management, real-time rendering, and interactive visualization.",
    "Confirm the software-release plan. The current GitHub link is described as hosting experiments and demonstration videos, but the manuscript does not say whether the code or "
    "asset library will be released or how another group could run the system."
)

add_item(
    doc,
    "Comment 9. Real-time and accelerated execution are muddled",
    "You say models update “per second” and that the physics engine is real-time, but also that a configuration change updates 24-hour constellation results “within seconds.” Those are "
    "different regimes. Give the time-step, the wall-clock-to-sim-time ratio, and the scale ceiling (how many satellites before it stops being interactive?).",
    "Partially addressed",
    "We removed the conflicting statements that models update “per second” and that a 24-hour result updates “within seconds.” The revised manuscript now reports the hardware used for "
    "the demonstration and avoids a quantitative acceleration claim. This removes the direct inconsistency, but the execution regime is not yet fully characterized.",
    "Page 2, first paragraph of Section 3",
    "We implemented the developed OrbitWiz on a Windows 11 desktop equipped with an AMD Ryzen 5 8400F CPU (6 cores, 12 threads), 32 GB of RAM, and an NVIDIA GeForce RTX 5060 GPU "
    "(8 GB VRAM).",
    "If “real-time” remains in Figure 1 or the demonstration description, add the simulation time step, wall-clock-to-simulated-time ratio, and interactive constellation-size limit, or use a "
    "more conservative term."
)

add_item(
    doc,
    "Comment 10. Unsupported motivational threads",
    "Radiation tolerance is raised as a key challenge in the introduction and never modeled. Battery lifecycle and photovoltaic degradation appear in Figure 1 but are never described or "
    "validated. Either bring them into the text or remove them, since a reviewer will notice both gaps.",
    "Partially addressed",
    "We removed radiation tolerance and battery-lifecycle claims from the main text. The revised power-model description is limited to time-varying available power under illumination and the "
    "solar-array configuration. However, Figure 1 still includes “Photovoltaic & Degradation,” which is not described or validated in the text.",
    remaining="Remove “& Degradation” from Figure 1 unless photovoltaic degradation is actually implemented and can be described and validated within the paper."
)

add_item(
    doc,
    "Comment 11. Soften absolute claims",
    "“None of them provide a sandbox” invites a reviewer to produce one counterexample and reject the framing. “To our knowledge, no existing simulator supports…” costs nothing and is defensible.",
    "Partially addressed",
    "We replaced the broad sandbox claim with a qualified statement that defines the specific missing capability as simulation of on-orbit SDC operation with critical multiphysics coupling. This "
    "is narrower and more defensible.",
    "Page 1, paragraph below Table 1",
    "To the best of our knowledge, no existing simulator supports simulation of SDC on-orbit operations while capturing the critical coupled multiphysics.",
    "The later sentence “None of the established simulators supports hot reload” remains absolute. Qualify it with “To the best of our knowledge” or “Among the simulators surveyed in Table 1.”"
)

doc.add_heading("Minor and Presentational Comments", level=1)

add_item(
    doc,
    "Comment 12. Author information",
    "Authors are placeholders. Check the CFP — MobiCom demo submissions are typically single-blind and expect real author names. If so, this looks like an incomplete submission.",
    "Addressed",
    "The placeholder author block has been replaced with the full author names and institutional affiliation, and the corresponding author is identified.",
    "Page 1, author block",
    "Xiyuan Liu, Qingang Zhang, Jiahao Qin, Yonggang Wen; Nanyang Technological University, Singapore."
)

add_item(
    doc,
    "Comment 13. Figure 1 readability",
    "Figure 1 is dense; the module text will be unreadable at print size. Also “Communicatio” is truncated.",
    "Partially addressed",
    "The truncated “Communicatio” label has been corrected to “Communication.” The architecture figure is now complete, but it remains visually dense at the final two-column print size.",
    "Page 2, Figure 1",
    "Figure 1: Overall architecture of OrbitWiz",
    "Increase the size of essential module labels or simplify the internal text so the figure remains readable in print."
)

add_item(
    doc,
    "Comment 14. Figure 2 contrast and cropping",
    "Figure 2 is very dark. The interesting content (the plots on the right) is small and low-contrast. Consider cropping to the plots and putting the 3D view in a single wide panel.",
    "Pending",
    "Figure 2 has been repurposed to show the GPU-swap experiment, but the current figure still uses a dark interface screenshot with small plots. The readability concern is therefore not yet fully addressed.",
    remaining="Redesign Figure 2 so the H200-versus-V100 temperature, utilization, and throughput traces are the dominant visual evidence. Retain the 3D interface only as a compact context panel."
)

add_item(
    doc,
    "Comment 15. Missing article in the utility-module description",
    "Missing article in “In the utility module, orbit model propagates…” → “the orbit model.”",
    "Partially addressed",
    "The sentence has been rewritten to use “The orbit sub-model,” which resolves the missing-article problem and clarifies the model's role.",
    "Page 2, utility-module paragraph",
    "The orbit sub-model provides high precision orbit prediction and sun ephemeris, which determine eclipse and illumination.",
    "Correct the new subject-verb error in the opening sentence from “The utility module implement” to “The utility module implements.”"
)

add_item(
    doc,
    "Comment 16. Awkward description of the Qwen measurement",
    "Awkward phrasing in “a Qwen2.5-7B measured on an NVIDIA H200” — the model isn't measured on the GPU; the throughput is.",
    "Partially addressed",
    "The body text now states that the token-throughput model is compared with a hardware implementation of Qwen2.5-7B-Instruct on the NVIDIA H200, which correctly identifies throughput as the measured quantity.",
    "Page 2, Section 3",
    "The token throughput model is compared with the hardware implementations of Qwen2.5-7B-Instruct (FP16) on the NVIDIA H200.",
    "Revise the Figure 3 caption from “measurements of Qwen2.5-7B on an NVIDIA H200” to “measured Qwen2.5-7B throughput on an NVIDIA H200,” and use singular “implementation” if only one setup was measured."
)

add_item(
    doc,
    "Comment 17. Citation placement",
    "Citation placement: “…integrated solar and radiator panels. [20].” — the bracket falls after the period and reads as orphaned.",
    "Addressed",
    "The problematic sentence and orphaned citation have been removed from the revised manuscript. The SimReady citation is now attached directly to the asset-database description.",
    "Page 2, asset-database paragraph",
    "The asset database provides a library of major SDC components following the SimReady specification [20]."
)

add_item(
    doc,
    "Comment 18. Abstract filler and quantitative result",
    "The abstract's “closes this gap” and “gives the community a flexible testbed” are both filler; that space would be better spent naming one concrete quantitative result.",
    "Partially addressed",
    "We removed both filler phrases. The revised abstract now states the configuration workflow, coupled system-level modeling, validation against domain-specific simulators, and the system-level implication of the configuration comparison. However, it still describes the validation only as showing a “small discrepancy” and does not include a concrete numerical result.",
    "Page 1, Abstract",
    "The coupled system dynamic model is validated against multiple established domain-specific simulators, and shows small discrepancy. The comparison between multiple SDC configurations further reveal the effects of multiphysics coupling, and highlights the necessity for rapid system-level iterative design and evaluation.",
    "Replace “small discrepancy” with one compact verified error bound, and correct “comparison ... reveal” to “comparison ... reveals.”"
)

doc.add_heading("Revision Priorities and Title", level=1)
add_comment_box(
    doc,
    "Revision priority, if you're short on time\n\n"
    "1. Rewrite Section 3 around the accelerator-swap / thermal-throttling scenario, with a concrete walk-up interaction script and the booth requirements (workstation, power, whether it needs network).\n"
    "2. Fix or remove the 10⁻¹⁰ km orbit claim.\n"
    "3. Add or explicitly acknowledge thermal validation.\n"
    "4. Add the serving configuration for Figure 3.\n"
    "5. Define the Table 1 criteria in one sentence."
)
add_status(doc, "Partially addressed")
add_label_paragraph(
    doc,
    "Response. ",
    "Priority 2 has been completed. Priority 1 has been completed at the scientific-scenario level and the workstation is specified, but the walk-up script and booth power/network "
    "requirements remain. Priority 4 is partially complete because precision, batch sizes, input length, and context length are reported, while the serving framework and generation length "
    "remain absent. Priorities 3 and 5 remain outstanding and should be completed before submission."
)

add_comment_box(
    doc,
    "On the title, given what the paper actually contains, I'd now lean toward something that names the swap capability, since that's your real contribution — e.g. “Demo: SDCTwin: "
    "Swapping Accelerators in Orbit with a Multi-Physics Digital Twin” or “Demo: SDCTwin: What-If Analysis for Space Data Center Design Before Launch.”"
)
add_status(doc, "Pending")
add_label_paragraph(
    doc,
    "Response. ",
    "We have retained the current OrbitWiz title in the revised PDF because the system supports configuration, simulation, and evaluation beyond the GPU-swap case. However, the accelerator-swap "
    "scenario is now the central demonstration, so a swap-oriented title would better foreground the paper's most differentiated contribution. We would appreciate Prof. Wen's guidance on whether "
    "to adopt the suggested framing."
)

doc.add_heading("Actions Required Before Final Submission", level=1)
actions = [
    ("Thermal validation", "Add the available independent thermal comparison and its verified error, or explicitly acknowledge ongoing validation and narrow the validation claim."),
    ("Demonstration protocol", "Add a walk-up interaction script and state workstation, power, and network requirements."),
    ("Figure 3 configuration", "Add the serving framework, generation/output length, normalization basis, and calibration-versus-validation split."),
    ("Table 1", "Define the operational criterion for each column and clarify that absent functionality can reflect product scope rather than deficiency."),
    ("MobiCom positioning", "Add a compact downlink-versus-compute metric or narrow the networking motivation."),
    ("Presentation", "Improve Figures 1 and 2, remove or support photovoltaic degradation, and correct the remaining grammar issues identified above."),
    ("Title and release plan", "Confirm the final title and whether code or the asset library will be released."),
]

for label, action in actions:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.12)
    p.paragraph_format.first_line_indent = Inches(-0.12)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.04
    p.paragraph_format.keep_together = True
    rr = p.add_run(f"{label}. ")
    set_run_font(rr, size=9.6, color=NAVY, bold=True)
    rr = p.add_run(action)
    set_run_font(rr, size=9.6, color=INK)

doc.core_properties.title = "Point-by-Point Response to Prof. Wen's Comments"
doc.core_properties.subject = "OrbitWiz manuscript revision response"
doc.core_properties.author = "The authors"
doc.core_properties.keywords = "OrbitWiz, response, revision, Prof. Wen"

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUTPUT)
print(OUTPUT)
