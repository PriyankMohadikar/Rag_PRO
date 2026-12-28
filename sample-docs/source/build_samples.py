"""Builds the three fictional sample PDFs used by the public demo.

Everything in here is invented. Tarnwick Instruments does not exist.

Run:  python sample-docs/source/build_samples.py
Writes to sample-docs/ and frontend/public/samples/.
"""

from pathlib import Path
import shutil

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer,
)

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "sample-docs"
WEB = ROOT / "frontend" / "public" / "samples"

INK = HexColor("#1b1d22")
GREY = HexColor("#6a6f78")

TITLE = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=25, leading=28, textColor=INK, alignment=TA_LEFT)
SUB = ParagraphStyle("sub", fontName="Times-Roman", fontSize=12, leading=17, textColor=GREY, spaceBefore=8)
H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=INK, spaceBefore=4, spaceAfter=7)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11, leading=15, textColor=INK, spaceBefore=9, spaceAfter=3)
P = ParagraphStyle("p", fontName="Times-Roman", fontSize=11.4, leading=16.4, textColor=INK, spaceAfter=6)

HANDBOOK = ("Employee Handbook", "Tarnwick Instruments. Edition 7. Applies to all permanent and fixed-term staff.", [
    ("1. Working hours", [
        ("1.1 Standard week", ["The standard working week is 37.5 hours, Monday to Friday. Core hours are 10:00 to 15:30, and you may arrange the rest of your day around them.",
                               "Lunch is one hour and is unpaid. Please do not book meetings over it."]),
        ("1.2 Remote work", ["You may work remotely up to three days a week. Workshop and calibration staff agree their remote days with their team lead, because some equipment cannot leave the building.",
                             "Remote work from another country is limited to 20 working days a year and needs approval from People Operations at least four weeks ahead."]),
    ]),
    ("2. Leave", [
        ("2.1 Annual leave", ["You receive 26 days of paid annual leave each year, plus public holidays. Leave accrues monthly from your first day.",
                              "Up to five unused days carry over into the next year. Carried days expire on 31 March."]),
        ("2.2 Sick leave", ["Tell your manager before 09:30 on the first day you are ill. You receive full pay for the first 20 days of sickness in any twelve-month period, and half pay for the next 20.",
                            "A doctor's note is required from the fourth consecutive day of absence."]),
        ("2.3 Parental leave", ["Every new parent may take 18 weeks of leave on full pay, including parents who adopt. The leave can be split into two blocks and must be used within a year of the child's arrival."]),
    ]),
    ("3. Probation", [
        ("3.1 Length of probation", ["The first four months of employment are a probation period. Your manager reviews progress with you at the end of month two and again in month four.",
                                     "Probation may be extended once, by no more than two months, and the reasons are given to you in writing."]),
        ("3.2 What changes afterwards", ["When you pass probation you join the profit-share scheme and may apply for the training budget described in section 5."]),
    ]),
    ("4. Leaving Tarnwick", [
        ("4.1 Notice during probation", ["During probation, either you or Tarnwick may end the employment with seven days' written notice."]),
        ("4.2 Notice after probation", ["After probation, the notice period is two months in writing. For team leads and heads of department it is three months.",
                                        "We may ask you to spend some or all of your notice on paid garden leave."]),
        ("4.3 Your last day", ["Return your laptop, badge and any instruments on loan before you leave. Unused annual leave is paid out with your final salary."]),
    ]),
    ("5. Growing here", [
        ("5.1 Training budget", ["Each person has a training budget of 1,200 euros a year for courses, books and conferences. The budget does not roll over.",
                                 "If you leave within six months of a course that cost more than 800 euros, we ask you to repay half of it."]),
        ("5.2 Side projects", ["You may run a side business as long as it does not compete with Tarnwick and does not use company equipment. Declare it to People Operations before you start."]),
    ]),
])

MANUAL = ("Fathom 3 Field Manual", "Handheld groundwater logger by Tarnwick Instruments. Covers firmware 3.2.", [
    ("1. Getting started", [
        ("1.1 In the case", ["The case holds the Fathom 3 logger, a 30 metre sensor cable, a USB-C charging lead, two silicone seals and a calibration bottle."]),
        ("1.2 Charging the battery", ["Charge the logger for four hours before first use. A full charge lasts 60 hours of continuous logging, or about nine months when logging once an hour.",
                                      "The status light is amber while the battery charges and turns green when it is full. Do not charge the logger below 0 degrees Celsius, because the battery can be permanently damaged."]),
    ]),
    ("2. Taking readings", [
        ("2.1 Lowering the sensor", ["Lower the sensor slowly until the logger beeps twice, which means it has touched water. Wait 30 seconds for the temperature to settle before you save a reading."]),
        ("2.2 Depth and accuracy", ["The sensor is rated to a depth of 30 metres. Depth readings are accurate to within 5 millimetres when the logger has been calibrated in the last 90 days.",
                                    "Never lower the sensor past the red band on the cable. Water pressure beyond 30 metres can crush the housing."]),
        ("2.3 Automatic logging", ["Hold the side button for three seconds to start automatic logging. The logger stores up to 48,000 readings. When the memory is full it stops, and does not overwrite old data."]),
    ]),
    ("3. Looking after it", [
        ("3.1 Calibration", ["Calibrate the logger every 90 days, or after any hard knock. Fill the calibration bottle to the line, place the sensor inside and choose Calibrate from the menu. It takes about two minutes."]),
        ("3.2 Cleaning", ["Rinse the sensor in fresh water after every use. Do not use solvents or a pressure washer, since both damage the seals.",
                          "Replace the silicone seals once a year. The logger is waterproof only while the seals are intact."]),
    ]),
    ("4. When something goes wrong", [
        ("4.1 Error E4", ["Error E4 means the sensor cable is not seated. Switch the logger off, unplug the cable, dry both ends and push it in until it clicks."]),
        ("4.2 Error E7", ["Error E7 means the calibration has expired. The logger still records, but each reading is marked as unverified until you calibrate again."]),
        ("4.3 Warranty", ["The warranty covers faults in parts and workmanship for three years from the date of purchase. It does not cover crushed housings, water damage caused by worn seals, or batteries charged in freezing conditions."]),
    ]),
])

TRAVEL = ("Travel and Expenses Policy", "Tarnwick Instruments. Read it before you book, not after.", [
    ("1. Before you travel", [
        ("1.1 Approval", ["Trips that cost less than 500 euros need no approval. Anything above that needs your team lead's approval before you book."]),
        ("1.2 Choosing how to travel", ["Take the train for any journey under five hours. Flights are for longer journeys, and are always booked in economy class.",
                                        "You may book a first-class rail ticket when the journey is longer than three hours."]),
    ]),
    ("2. While you are away", [
        ("2.1 Hotels", ["The hotel limit is 140 euros a night, or 190 euros in a capital city. If nothing suitable is available under the limit, ask your team lead before booking."]),
        ("2.2 Meals", ["You can claim up to 45 euros a day for meals. No receipts are needed for meals under 15 euros. Alcohol is not reimbursed."]),
        ("2.3 Using your own car", ["If you drive your own car, claim 0.38 euros per kilometre. This covers fuel, wear and insurance, so do not claim for fuel separately. Parking and tolls are claimed with a receipt."]),
    ]),
    ("3. Getting paid back", [
        ("3.1 Submitting a claim", ["Submit expenses within 30 days of the end of the trip. Claims are paid with the next salary run after approval.",
                                    "Claims older than 90 days are not paid."]),
        ("3.2 Lost receipts", ["If you lose a receipt, write a short note with the date, the amount and what you bought. You can do this up to three times a year."]),
    ]),
])


def build(filename, doc):
    title, subtitle, sections = doc
    path = OUT / filename

    def furniture(canvas, d):
        canvas.saveState()
        canvas.setFillColor(GREY)
        canvas.setFont("Helvetica", 7.5)
        if d.page > 1:
            canvas.drawString(17 * mm, 10 * mm, title)
        canvas.drawRightString(A5[0] - 17 * mm, 10 * mm, str(d.page))
        canvas.restoreState()

    pdf = BaseDocTemplate(str(path), pagesize=A5, title=title, author="Tarnwick Instruments (fictional)", invariant=1)
    frame = Frame(17 * mm, 17 * mm, A5[0] - 34 * mm, A5[1] - 34 * mm, 0, 0, 0, 0)
    pdf.addPageTemplates(PageTemplate("page", [frame], onPage=furniture))

    story = [Spacer(1, 42 * mm), Paragraph(title, TITLE), Paragraph(subtitle, SUB), Spacer(1, 12 * mm),
             Paragraph("This is a fictional document written for the Folio Cloud demo.", SUB), PageBreak()]
    for i, (heading, subs) in enumerate(sections):
        if i:
            story.append(Spacer(1, 7 * mm))
        for j, (sub, paras) in enumerate(subs):
            # A section heading always travels with its first subsection.
            block = [Paragraph(heading, H1)] if j == 0 else []
            story.append(KeepTogether(block + [Paragraph(sub, H2)] + [Paragraph(p, P) for p in paras]))
    pdf.build(story)
    shutil.copy(path, WEB / filename)
    print(filename, pdf.page, "pages")


if __name__ == "__main__":
    WEB.mkdir(parents=True, exist_ok=True)
    build("employee-handbook.pdf", HANDBOOK)
    build("fathom-3-field-manual.pdf", MANUAL)
    build("travel-and-expenses.pdf", TRAVEL)
