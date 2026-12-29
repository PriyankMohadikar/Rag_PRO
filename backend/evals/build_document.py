"""Builds the long document the evaluation reads. The three samples have only short sections, so nothing in them is
ever split; real manuals have long ones that run over a page. Everything in here is invented.

    python -m evals.build_document      (needs reportlab)
"""

from pathlib import Path

from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate

OUT = Path(__file__).with_name("site-safety-manual.pdf")
H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=19, spaceBefore=12, spaceAfter=6, keepWithNext=1)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.8, leading=15, spaceBefore=9, spaceAfter=3, keepWithNext=1)
P = ParagraphStyle("p", fontName="Times-Roman", fontSize=10.6, leading=15, spaceAfter=6)

SECTIONS = [
    ("1. The test hall", [
        ("1.1 Entering the hall", """
The test hall is open to trained staff from 07:00 to 19:00 on working days. Your badge opens the east door once you have completed the hall induction, which takes half a day and is held on the first Tuesday of every month. The west door is a fire exit and must never be used to enter.

Safety shoes and glasses are worn everywhere past the yellow line. Hearing protection is needed only while the pump rig is running, which a red lamp above the rig shows. Long hair is tied back, and loose scarves, lanyards and jewellery are left in the lockers beside the door.

Visitors may come in with an escort. An escort may take at most four visitors at a time, and stays with them until they have left through the east door. They do not need the induction, but they sign the hall book and wear the same shoes and glasses as everybody else. Children under sixteen are not admitted, even with an escort.

Working alone in the hall is allowed for reading instruments and for paperwork. It is not allowed for lifting, for work on the pump rig, or after 17:00. Anyone working alone carries the hall phone and calls reception every hour."""),
        ("1.2 The pump rig", """
The pump rig tests loggers under pressure. Before you start it, check that the guard is closed, that the drain is clear and that nobody is standing inside the marked area. The check is written in the rig log with your initials.

Start the rig from the panel and let it run without load for five minutes. Raise the pressure in steps of 2 bar and wait one minute after each step. The normal limit is 12 bar. For the reinforced housings, which carry a blue ring, it is 18 bar.

If a housing cracks or the pressure drops suddenly, press the red button and leave the marked area. Do not open the guard straight away. The rig holds pressure after it stops, so wait until the gauge reads zero and then a further ten minutes. Only a rig technician may open it after that, and the housing is kept for the investigation.

The rig is serviced twice a year, in March and September. It is out of use for three days each time, and the dates are shown on the panel a month ahead."""),
    ]),
    ("2. Chemicals", [
        ("2.1 Storing calibration fluids", """
Calibration fluids are kept in the grey cabinet in room 0.14. The cabinet is ventilated and must stay shut. Fluids of class A and class B stand on separate shelves, because they react with each other. Class A goes on the top shelf and class B on the bottom one, and nothing is ever put on the middle shelf.

Every bottle has a label with its name, its class, the date it was opened and the initials of the person who opened it. An opened bottle of class A may be used for six months. Class B keeps for only six weeks. A bottle without a date counts as expired.

The cabinet holds at most 40 litres. If a delivery would take it over that amount, the extra bottles go to the outside store the same day. The key for that is held by the chemicals officer, Ines Falk, or at reception when she is away.

Expired bottles are not poured down the sink. They go in the blue crate under the bench, which is collected on the last Friday of the month. Write the amount on the crate list, since the collector refuses crates without one."""),
        ("2.2 Spills", """
A spill of less than one litre is cleaned up by the person who caused it. Put on the green gloves and the apron from the spill kit, cover the liquid with granules, and wait until they have turned dark. Sweep them into a yellow bag and tie it twice.

A larger spill is not yours to clean. Leave the room, close the door, and call the internal number 333. Stay near the door so that nobody walks in, and tell the response team which fluid it was and roughly how much. They decide when the room can be used again.

After any spill, whatever its size, the room is aired for at least twenty minutes. For class B fluids this is an hour, because the vapour is heavier than air and stays near the floor. Nobody eats or drinks in the room for the rest of the day.

Each spill is reported on the safety form within 24 hours. The form is on the intranet. The spill kit is then refilled from the store, and its seal is renewed by the chemicals officer."""),
    ]),
    ("3. Lifting and vehicles", [
        ("3.1 Lifting by hand and by crane", """
Lift by hand only what you can hold close to your body with a straight back. The limit for one person is 20 kilograms. Two people together may lift up to 35 kilograms. Anything heavier is moved with the trolley or the crane.

The crane is operated by staff with a crane card. The card is valid for three years, after a one-day course and a practical test. A colleague without a card may guide the load but never touches the controls.

The hook carries up to 500 kilograms. In winter, when the hall is colder than 5 degrees, that is reduced to 350 kilograms, because the steel is more brittle. The temperature is shown on the display beside the east door.

Nobody stands or walks under a hanging load. Before each lift the operator sounds the horn, looks around the area and checks the straps. A strap with a cut, a knot or a missing label is taken out of use at once and handed to the workshop. Straps are inspected every six months in any case, and the colour of the tag shows the half-year."""),
        ("3.2 Forklift", """
The forklift is parked beside the loading bay with its forks on the ground and the key removed. The key is in the box at reception and is signed out by name. Only people with a forklift licence and a company permit may drive it. The permit is issued by the site manager and is checked every year.

Drive no faster than walking pace indoors. Outdoors the limit is 10 kilometres an hour. Sound the horn at the two blind corners by the paint store, and give way to people on foot in every case.

The battery is charged at the end of the day at the charging point outside. It must not be charged in the hall, because hydrogen can collect under the roof. A full charge takes eight hours and lasts for about five hours of driving.

Damage is reported before the end of the shift, however small. The forklift is then marked with the red card and nobody drives it. It goes back into use when the workshop has signed the card, which normally takes two working days."""),
    ]),
    ("4. Emergencies", [
        ("4.1 Fire", """
If you discover a fire, press the nearest alarm button and warn the people around you. Call 112 from a safe place, and then reception. Use an extinguisher only if the fire is small, you have been trained and your way out is free.

When the alarm sounds, stop work and leave by the nearest exit. Do not use the lifts and do not go back for your things. The meeting point is the car park behind building C. In a strong west wind it is the bus stop on Harbour Road instead, because smoke drifts over the car park.

Each floor has two fire wardens, who wear orange vests. They check the rooms and report to the site manager that their floor is empty. Stay at the meeting point until your name has been ticked off. Nobody enters the building before the fire service says so.

A practice alarm is held every quarter. It is announced a week ahead only to the wardens. The regular test of the bells, on the first Monday of the month at 11:00, lasts less than a minute and needs no reaction."""),
        ("4.2 First aid", """
First-aid boxes hang beside every lift and in the test hall. A trained first aider is on site during all working hours, and the names are on the green posters. Call the internal number 222 to reach one.

Eye injuries from fluids are rinsed at once at the eyewash station for fifteen minutes. The station in the hall is beside the west door, and the one in the laboratory is next to the sink. A doctor always looks at the eye afterwards, even when it feels better.

Every injury is written in the accident book on the same day. If it leads to more than three days off work, the site manager also reports it to the insurer. This must be done within eight days."""),
    ]),
]


def build() -> None:
    story = [Paragraph("Site Safety Manual", H1), Paragraph("Tarnwick Instruments, Harbour Road site. Edition 4. A fictional document.", P)]
    for heading, subs in SECTIONS:
        story.append(Paragraph(heading, H1))
        for sub, text in subs:
            story += [Paragraph(sub, H2), *(Paragraph(p, P) for p in text.strip().split("\n\n"))]
    pdf = SimpleDocTemplate(str(OUT), pagesize=A5, leftMargin=17 * mm, rightMargin=17 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title="Site Safety Manual", author="Tarnwick Instruments (fictional)", invariant=1)
    pdf.build(story)


if __name__ == "__main__":
    build()
