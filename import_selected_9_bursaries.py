"""Import only the nine selected bursary/programme listings into education.Bursary.

Place beside manage.py and run:
    python import_selected_9_bursaries.py --dry-run
    python import_selected_9_bursaries.py

Uses update_or_create(title, provider). It updates only these nine matching
records and does not delete or alter any other bursary records. No model changes
or university creation are performed.

IMPORTANT: Dates/details supplied by third-party listings are labelled as such
where the provider's official 2027 notice could not be verified. Check the
verification text before publishing a listing as confirmed.
"""

import os
import sys
from datetime import date
from decimal import Decimal

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "benta.settings")
django.setup()

from django.db import transaction
from education.models import Bursary


RECORDS = [
    {
        "title": "KPMG Bursary Programme",
        "provider": "KPMG South Africa",
        "closing_date": "2026-12-29",
        "field_of_study": "business",
        "level": "undergraduate",
        "provider_website": "https://kpmg.com/za/en/careers/graduate-opportunities/bursaries.html",
        "application_url": "https://kpmg-students.readyplatform.co.za/",
        "summary": "KPMG offers two bursary routes for students pursuing a SAICA-recognised accounting qualification and the Chartered Accountant (CA(SA)) pathway: a Pure Merit Bursary based on academic performance, and a Merit Bursary with Financial Need for academically strong students who also need financial assistance.",
        "requirements": "Applicants must study full-time towards a SAICA-recognised degree and complete the qualification in the minimum prescribed time. Published academic thresholds: Matric – four A symbols excluding Life Orientation; first year – 65% overall and 70% Accounting; second year – 65% overall and 65% Accounting; third year – 60% overall and 60% Accounting; Honours/CTA – 50% overall and 55% Accounting. KPMG decides which bursary route and award amount apply.",
        "required_documents": "Complete the online application and upload the supporting documents requested by KPMG. Prepare certified South African ID, Matric results/certificate where relevant, university acceptance or registration confirmation, current academic transcript and any financial-need evidence requested for the need-based route. Follow the live portal checklist because the official page controls the final document requirements.",
        "eligible_institutions": "A university offering a SAICA-recognised accounting degree/qualification. Confirm that the specific qualification and institution are recognised by SAICA and accepted by KPMG before applying.",
        "careers": "Chartered Accountancy (CA(SA)), accounting, external audit, assurance, tax and related professional services. The advertised bursary is specifically for the SAICA accounting pathway; advisory is not separately confirmed as a funded degree field.",
        "funding": "KPMG offers merit-only and merit-with-financial-need bursaries. The exact award value is determined by KPMG and is not stated as a guaranteed R140,000 annual payment on the official bursary page. A bursary contract is linked to entering a KPMG learnership/training contract after completing studies and obtaining the required CTA/GDA qualification.",
        "verification": "The supplied listing gives 29 December 2026 and up to R140,000 per year, but neither the date nor the amount is confirmed on KPMG's official bursary page. KPMG's published requirements document has historically stated that applications normally open between 15 September and 30 November, while the live page currently indicates applications are open. Treat 29 December and R140,000 as unverified listing claims; contact Bursarysupport@kpmg.co.za or check the portal immediately. Official source: https://kpmg.com/za/en/careers/graduate-opportunities/bursaries.html . Requirements PDF: https://assets.kpmg.com/content/dam/kpmgsites/za/pdf/2026/01/Graduate%20Recruitment%20_Bursary%20Requirements.pdf.coredownload.inline.pdf .",
        "is_active": True,
    },
    {
        "title": "BBD Bursary Programme",
        "provider": "BBD Software",
        "closing_date": "2026-12-31",
        "field_of_study": "technology",
        "level": "undergraduate",
        "provider_website": "https://bbdsoftware.com/bursar-programme/",
        "application_url": "https://bbdsoftware.com/jobs/bursary-programme-sa26/",
        "summary": "BBD's Bursary & Beyond programme supports talented students pursuing IT-related degrees, with financial assistance, exposure to software development and a potential pathway into BBD's graduate programme.",
        "requirements": "Applicants must be South African citizens and currently studying or preparing to study an IT-related degree at a recognised South African university. The current programme advert lists BSc, BEng, BCom and BIS degree routes and majors such as Computer Science, Computer/Software Engineering, Information Technology, Game Design and Informatics. Minimum overall average: 70% for Matric applicants or 65% for tertiary students. Applicants should show a genuine interest in technology and software development. Check the live programme advert for any additional selection criteria.",
        "required_documents": "Prepare South African ID, Matric results (for first-year applicants), a university acceptance letter, and a full academic transcript showing both first-year semester results for current tertiary students. Include a concise motivation and links to personal coding projects/GitHub where available; these can strengthen an application but are not described as mandatory in every intake.",
        "eligible_institutions": "Recognised South African universities offering relevant BSc, BEng, BCom or BIS degrees. Confirm that the intended degree and major fit BBD's current bursary advert.",
        "careers": "Software development, computer science, software and computer engineering, information technology, informatics, game design, cloud engineering, data science and related software engineering careers.",
        "funding": "BBD describes financial support alongside a broader development programme. Bursars may participate in a vacation week, vacation work experience and exposure to BBD's Research and Development team. The exact monetary award and expense categories should be confirmed in the current application terms; do not promise a fixed amount unless BBD confirms it.",
        "verification": "The supplied listing gives 31 December 2026. The official BBD programme pages confirm the programme, fields and academic thresholds, but the official page retrieved does not clearly state that closing date. Treat 31 December as a listing date requiring confirmation on the live application page. Official pages: https://bbdsoftware.com/bursar-programme/ and https://bbdsoftware.com/jobs/bursary-programme-sa26/ .",
        "is_active": True,
    },
    {
        "title": "PPC Bursary Scheme",
        "provider": "PPC Limited (administered by CareerWise)",
        "closing_date": "2026-12-31",
        "field_of_study": "engineering",
        "level": "undergraduate",
        "provider_website": "https://www.ppc.africa/",
        "application_url": "https://careerwise.co.za/bursary-adverts/",
        "summary": "The PPC bursary has historically supported full-time South African undergraduate students in technical fields relevant to cement, lime, mining and construction-material operations. CareerWise has been identified as the bursary administrator in previous programme information.",
        "requirements": "The supplied listing says applicants must be South African and studying full-time. Previous PPC programme information has required admission to or registration at a recognised South African university or university of technology; engineering, geology and science applicants have been asked for strong Mathematics and Physical Sciences results, with some adverts specifying at least level 6 in both subjects. Financial need and a good academic record may also be considered. These historical criteria must be checked against a current PPC/CareerWise 2027 advert.",
        "required_documents": "Based on previous CareerWise-style PPC applications, prepare a certified ID copy, Matric certificate or latest results, proof of university admission/registration, full academic transcript for current students and any financial-need evidence requested. Do not submit documents until CareerWise confirms that a 2027 PPC application is open and supplies the current checklist.",
        "eligible_institutions": "Historically recognised South African universities and universities of technology offering the approved full-time qualification. The current 2027 accepted-institution list has not been confirmed.",
        "careers": "Potential historic PPC fields include chemical, electrical, mechanical, mining and industrial engineering, geology and environmental/science-related qualifications relevant to cement and lime operations. The exact 2027 funded list is not confirmed.",
        "funding": "The supplied listing says tuition, accommodation, meals and study expenses are covered. The full 2027 PPC funding schedule and caps were not verified in a current official advert; confirm each covered cost directly with CareerWise before relying on this description.",
        "verification": "The supplied listing gives 31 December 2026. Research located a December 2026 third-party report stating PPC had not independently confirmed a 2027 intake, and PPC was not visible among CareerWise's current 2027 adverts when checked. Therefore the deadline, current availability and full funding package are unverified. CareerWise advert page: https://careerwise.co.za/bursary-adverts/ . PPC website: https://www.ppc.africa/ . Previous CareerWise contact details published online include 011 258 4464 and info@careerwise.co.za; verify before use. Do not represent the 2027 opportunity as confirmed until the administrator publishes it.",
        "is_active": False,
    },
    {
        "title": "SANAS External Bursary Programme",
        "provider": "South African National Accreditation System (SANAS)",
        "closing_date": "2027-01-30",
        "field_of_study": "other",
        "level": "undergraduate",
        "provider_website": "https://www.sanas.co.za/",
        "application_url": "https://www.sanas.co.za/",
        "summary": "SANAS has run an External Bursary Programme aimed at supporting unemployed South African youth with tertiary tuition. The programme is competitive and applications must follow the current SANAS advert and form.",
        "requirements": "The latest official SANAS poster located was for the 2026 academic year and described the target group as unemployed South African youth. The precise 2027 citizenship, unemployment, age, academic, qualification and institution requirements have not yet been confirmed from an official 2027 notice. Applicants should check the 2027 advert before applying.",
        "required_documents": "The previous official cycle required a completed bursary application form and supporting documentation, submitted by email. Prepare certified ID, academic results/transcripts, proof of registration or acceptance and any proof of unemployment or financial circumstances requested by the new form. Confirm the 2027 checklist and submission email directly with SANAS.",
        "eligible_institutions": "Not confirmed for the 2027 cycle. The previous programme supported eligible National Diploma, Degree, Honours and Postgraduate Diploma studies; the accepted institutions and subject areas must be confirmed in the 2027 advert.",
        "careers": "The supplied 2027 listing does not show funded fields. Do not infer that all disciplines qualify; use the qualification list in the official SANAS 2027 application pack once published.",
        "funding": "The previous official 2026 SANAS poster specified tuition only, capped at R50,000 for a National Diploma or Degree and R70,000 for Honours or a Postgraduate Diploma. These are historical 2026 limits, not confirmed 2027 awards. Accommodation, meals, transport and textbooks were not included in the previous poster's stated coverage.",
        "verification": "The supplied listing gives 30 January 2027 and the above funding caps. The official SANAS poster located is for 2026 and closed on 30 January 2026 at 16:30; a 2027 date and the 2027 funding caps were not confirmed in an official notice. Treat the 2027 deadline and amounts as unverified pending SANAS confirmation. Previous cycle contact: careers@sanas.co.za. Official website: https://www.sanas.co.za/ . Previous official poster: https://www.sanas.co.za/Accreditation%20Document%20Templates%20and%20Drafts/Re-Issue%20SANAS%202026%20External%20Bursary%20Programme.pdf .",
        "is_active": True,
    },
    {
        "title": "Aspen Bursary",
        "provider": "Aspen Pharmacare",
        "closing_date": "2027-01-31",
        "field_of_study": "other",
        "level": "undergraduate",
        "provider_website": "https://www.aspenpharma.com/",
        "application_url": "https://www.aspenpharma.com/bursary-applications/",
        "summary": "Aspen's South African bursary supports selected formal qualifications at specifically approved South African universities and institutions. Applicants must be South African citizens and must be accepted at an institution and for a qualification included in Aspen's approved list.",
        "requirements": "Eligible applicants are qualifying South African citizens accepted at one of Aspen's listed institutions for one of its approved qualifications. Supported degrees include BCom Taxation, BCom Accounting, BCom Supply Chain Management, Bachelor of Pharmacy, Medicine and Surgery, BSc Chemistry, BSc Microbiology, BSc Pharmacology specialising in Regulatory Affairs, BSc Computer Science and Information Technology, Bachelor of Data Science and Bachelor of Engineering. MBA degrees are excluded; Master's and PhD funding is considered only in limited circumstances. Funding is at Aspen's discretion and subject to available funds.",
        "required_documents": "Online applicants must provide a certified South African ID, acceptance letter from the relevant institution, tuition-fee quotation/pro-forma invoice, prescribed-textbook quotation where applicable, previous academic-year final results for continuing students, and parents' or guardian's payslips. If parents/guardians are unemployed, provide a sworn affidavit or proof of UIF registration; disclose other income where applicable.",
        "eligible_institutions": "Aspen's official list includes UCT, UWC, Stellenbosch, UFS, UKZN, UP, UJ, Wits, Rhodes, NWU, University of Limpopo, UNISA, Nelson Mandela University, University of Zululand, University of Mpumalanga, Sol Plaatje University, CPUT, DUT, TUT, MUT, VUT, CUT, Walter Sisulu University and Sefako Makgatho Health Sciences University. Only the approved qualifications at the listed institutions are eligible.",
        "careers": "Accounting and taxation; supply-chain management; pharmacy and pharmaceutical sciences; medicine; chemistry; microbiology; pharmacology/regulatory affairs; computer science and IT; data science; and engineering.",
        "funding": "Subject to Aspen's discretion, the bursary may cover up to 100% of registration fees, up to 100% of tuition fees and up to 50% of prescribed textbook costs. The bursary does not automatically cover accommodation, meals or transport.",
        "verification": "The Aspen official bursary page confirms the eligible institutions, degrees, required documents and funding coverage. A CPUT-hosted Aspen fact sheet lists the application period as 1 December 2026 to 31 January 2027. Apply through Aspen's official portal: https://www.aspenpharma.com/bursary-applications/ . Sources: https://www.aspenpharma.com/bursary-applications/ and https://www.cput.ac.za/images/Study-at-CPUT/Undergraduate/Bursary-Opportunities/Aspen-Bursary-Fact-Sheet.pdf .",
        "is_active": True,
    },
    {
        "title": "SARS Bursary",
        "provider": "South African Revenue Service (SARS) (administered by CareerWise)",
        "closing_date": "2027-05-30",
        "field_of_study": "other",
        "level": "undergraduate",
        "provider_website": "https://www.sars.gov.za/",
        "application_url": "https://careerwise.co.za/",
        "summary": "The SARS bursary has historically been administered through CareerWise and supported students in qualifications relevant to SARS's skills requirements. The supplied 2027 listing gives a 30 May 2027 closing date.",
        "requirements": "The exact 2027 fields, citizenship/residency conditions, academic thresholds, financial-need rules and year-of-study requirements were not confirmed in a current official SARS or CareerWise 2027 advert. Applicants should use the current CareerWise/SARS advert as the definitive eligibility source.",
        "required_documents": "Historical CareerWise bursary applications have requested certified ID, a passport-size photograph, Grade 11 final results for current Matric learners, Matric certificate/results, proof of admission to a tertiary institution and a full academic record for current tertiary students. Confirm the 2027 SARS-specific checklist before submitting.",
        "eligible_institutions": "Not confirmed for the 2027 SARS intake. Check the current advert for approved South African universities, universities of technology, qualifications and study levels.",
        "careers": "The supplied listing does not identify the funded fields. SARS is a tax and revenue administration organisation, but applicants must not assume that accounting, law, economics, IT or other fields are eligible unless the 2027 advert lists them.",
        "funding": "The supplied listing describes the award as covering the full cost of study, but no official 2027 rand value or detailed cost schedule was located. Confirm whether tuition, registration, accommodation, meals, books, transport and allowances are included in the current bursary terms.",
        "verification": "The supplied listing gives 30 May 2027 and identifies CareerWise as administrator. A current official 2027 SARS/CareerWise advert confirming this date, funded fields and full-cost coverage was not located. CareerWise historical SARS information states 30 May as an annual closing date, but this is not proof of a 2027 call. Treat the date and funding description as requiring confirmation. SARS website: https://www.sars.gov.za/ . CareerWise: https://careerwise.co.za/ .",
        "is_active": True,
    },
    {
        "title": "Rand Refinery Bursary",
        "provider": "Rand Refinery",
        "closing_date": None,
        "field_of_study": "engineering",
        "level": "undergraduate",
        "provider_website": "https://www.randrefinery.com/",
        "application_url": "https://randrefinery.mcidirecthire.com/",
        "summary": "Rand Refinery offers bursary opportunities for selected university students in technical and other approved fields. The 2027 application round located during research had already closed on 14 December 2026, although the supplied listing did not show a closing date.",
        "requirements": "The 2027 advert located for Rand Refinery required South African citizenship, applicants aged 18 to 25, and first-, second- or third-year study at a recognised South African university or university of technology. The full bursary required at least a 70% aggregate for Electrical Engineering, Chemical Engineering, Industrial Engineering, Robotics and Advanced Control, or Mechanical Engineering. The partial bursary required at least a 65% aggregate for Biotechnology, Information Technology, Finance, Environmental fields, Human Resources and related fields. Attach all documents required by the recruitment portal.",
        "required_documents": "Prepare a certified South African ID, current academic transcript/results, proof of registration or acceptance, CV and any additional documents requested in the Direct Hire application. The official recruitment portal's live checklist takes precedence.",
        "eligible_institutions": "Recognised South African higher-education institutions, including universities and universities of technology, subject to the qualification and bursary category in the advert.",
        "careers": "Full bursary: electrical, chemical and industrial engineering; robotics and advanced control; mechanical engineering. Partial bursary: biotechnology, information technology, finance, environmental disciplines, human resources and related fields.",
        "funding": "The 2027 full bursary advert describes full tuition, compulsory prescribed books, stationery and a laptop, monthly stipend and accommodation. The partial bursary provides up to R50,000 towards tuition fees. These details relate to the 2027 round that closed on 14 December 2026.",
        "verification": "Although the supplied listing says no closing date was shown, research located the 2027 Rand Refinery bursary adverts with a closing date of 14 December 2026. As at 28 December 2026, that round has passed; this record is therefore inactive and should not be presented as currently open. Official company website: https://www.randrefinery.com/ . Recruitment portal: https://randrefinery.mcidirecthire.com/ . Supporting 2027 advert information: https://www.graduates24.com/rand-refinery-bursaries-2027 and https://www.rbi.ac.za/national-student-bursary-office/rand-refinery-bursary-south-africa-2027/ .",
        "is_active": False,
    },
    {
        "title": "LGSETA Bursary",
        "provider": "Local Government Sector Education and Training Authority (LGSETA)",
        "closing_date": "2026-12-15",
        "field_of_study": "other",
        "level": "undergraduate",
        "provider_website": "https://lgseta.org.za/learners-dg-bursary-window/",
        "application_url": "https://lgseta.org.za/learners-dg-bursary-window/",
        "summary": "LGSETA's 2027 funding window supports unemployed beneficiaries and students pursuing approved qualifications relevant to the local-government sector. It is a targeted discretionary-grant bursary, not a general award for every qualification.",
        "requirements": "The official 2027 advert states that applicants must be South African citizens or permanent residents; unemployed learners up to 35 years old may apply. Applicants may be Grade 12 learners accepted for an approved qualification or students at public/private universities, universities of technology, TVET colleges or private colleges. Only full-time study in qualifications on LGSETA's approved priority list is funded. People with disabilities may apply for priority-list qualifications. Household income and other assessment criteria are set out in the official advert/evaluation documents.",
        "required_documents": "The 2027 advert requests a certified ID copy (both sides, certification not older than six months), certified Matric certificate or latest Grade 12 results, proof of acceptance/admission/registration showing the qualification, and proof of combined household income of the parent(s)/guardian(s) up to R650,000. Upload documents through the online application; individual applications must be submitted online, not by email or hand delivery.",
        "eligible_institutions": "Public or private universities, universities of technology, TVET colleges and private colleges, provided the qualification appears on LGSETA's approved 2027 list and the applicant meets the full-time study conditions.",
        "careers": "Approved local-government priority areas include engineering-related fields, environmental health, finance, information technology/information systems, public administration, supply chain management/procurement, and town and regional planning. The exact funded qualification list is published by LGSETA and should be checked before applying.",
        "funding": "The official advert describes a discretionary bursary funding window but the precise individual award value and expense breakdown should be checked in the 2027 funding rules and award letter. Do not assume all living costs are automatically covered.",
        "verification": "The official LGSETA 2027 advert states the window opened 20 November 2026 and closed 10 December 2026, with a later extension to 15 December 2026 at 23:59. The user-supplied listing did not show a date, but the official deadline has passed as at 28 December 2026. Mark inactive. Official information and documents: https://lgseta.org.za/learners-dg-bursary-window/ . Official advert PDF: https://lgseta.org.za/wp-content/uploads/2026/11/Bursary-Advert-2027-.pdf .",
        "is_active": False,
    },
    {
        "title": "Dell Young Leaders Programme",
        "provider": "Michael & Susan Dell Foundation",
        "closing_date": "2026-12-31",
        "field_of_study": "other",
        "level": "undergraduate",
        "provider_website": "https://www.dellyoungleaders.org/",
        "application_url": "https://www.dellyoungleaders.org/students/",
        "summary": "Dell Young Leaders is a selective support programme for eligible first-generation university students in Africa. It is not a bursary that members of the public can apply for directly; qualifying students are invited through partner universities and the programme.",
        "requirements": "The programme is aimed at first-generation students who demonstrate determination, ambition and purpose. Eligibility includes meeting the programme's annual household-income criteria, being accepted to or enrolled in an in-demand degree at a partner university, showing academic potential and being willing to engage with the programme's support. Only invited qualifying first-year financial-aid students can apply; invitations are sent through university financial-aid offices and directly by the programme.",
        "required_documents": "There is no open public application checklist. Invited students should follow the invitation and instructions from their university financial-aid office or Dell Young Leaders. Do not send personal documents to unofficial third-party application links.",
        "eligible_institutions": "Only participating partner universities. The programme's current partner-university and degree list should be checked on the official student information page; attendance at any university does not automatically qualify a student.",
        "careers": "The programme supports students through graduation and transition into meaningful employment, with career coaching, skills development, employer connections and career-readiness support. Degree fields are determined by the programme's in-demand degree and partner-university criteria.",
        "funding": "Financial scholarship support works as a top-up to help cover gaps in the student's full cost of attendance. The programme describes flexible support for tuition, housing and essentials, alongside academic, wellness and career support. The official FAQ states there are no repayment or work-back obligations.",
        "verification": "The supplied listing shows 31 December 2026, but Dell Young Leaders is invitation-only and does not accept unsolicited public applications. No general public closing date was confirmed. Students should contact their partner university's financial-aid office and watch for an official invitation. Official student information: https://www.dellyoungleaders.org/students/ . Programme website: https://www.dellyoungleaders.org/ .",
        "is_active": True,
    },
]


def build_description(record):
    sections = [
        record.get("summary", ""),
        "Eligibility and minimum requirements:\n" + record["requirements"],
        "Funding information:\n" + record.get("funding", "Funding coverage was not confirmed."),
        "Eligible universities and colleges:\n" + record["eligible_institutions"],
        "Possible career fields:\n" + record["careers"],
        "Documents to prepare:\n" + record["required_documents"],
        "How to apply:\nOfficial provider website: " + record.get("provider_website", "Not confirmed") +
        "\nApplication page: " + record.get("application_url", "Not confirmed"),
        "Verification and deadline notes:\n" + record["verification"],
    ]
    return "\n\n".join(section.strip() for section in sections if section.strip())


def main():
    dry_run = "--dry-run" in sys.argv
    created_count = 0
    updated_count = 0
    skipped_count = 0

    print(f"Prepared records: {len(RECORDS)}")
    print(f"Existing bursaries before import: {Bursary.objects.count()}")
    if dry_run:
        print("DRY RUN: no database records will be changed.")

    with transaction.atomic():
        model_fields = {field.name: field for field in Bursary._meta.get_fields()}
        closing_field = model_fields.get("closing_date")
        closing_nullable = bool(closing_field and getattr(closing_field, "null", False))

        for record in RECORDS:
            closing_date = date.fromisoformat(record["closing_date"]) if record.get("closing_date") else None
            existing = Bursary.objects.filter(
                title=record["title"], provider=record["provider"]
            ).first()

            # Some listings genuinely have no published deadline. Never invent one.
            # If the installed database column is NOT NULL, a new no-date record
            # cannot be stored until the model/schema is changed to allow NULL.
            if closing_date is None and not closing_nullable and existing is None:
                skipped_count += 1
                print(
                    f"SKIPPED: {record['title']} | no closing date was published, "
                    "but education_bursary.closing_date is NOT NULL. "
                    "Make the model field nullable and run migrations to import it."
                )
                continue

            defaults = {
                "description": build_description(record),
                "field_of_study": record["field_of_study"],
                "level": record["level"],
                "requirements": record["requirements"],
                "required_documents": record["required_documents"],
                "provider_website": record.get("provider_website") or record.get("application_url", ""),
                "is_active": record.get("is_active", True),
            }
            # Only write a date when one is actually supplied. For a nullable
            # column, explicitly store NULL for a listing with no published date.
            if closing_date is not None or closing_nullable:
                defaults["closing_date"] = closing_date

            if "application_fee" in model_fields:
                defaults["application_fee"] = Decimal("0.00")
            if "amount" in model_fields:
                defaults["amount"] = Decimal("0.00")

            if dry_run:
                action = "UPDATE" if existing else "CREATE"
                close_label = closing_date.isoformat() if closing_date else "DATE NOT PUBLISHED"
                status = "ACTIVE" if record.get("is_active", True) else "INACTIVE / CLOSED / VERIFY"
                print(f"{action}: {close_label} | {record['title']} | {status}")
                continue

            obj, created = Bursary.objects.update_or_create(
                title=record["title"],
                provider=record["provider"],
                defaults=defaults,
            )

            if created:
                created_count += 1
                action = "CREATED"
            else:
                updated_count += 1
                action = "UPDATED"

            print(f"{action}: {obj.title} | closes {obj.closing_date} | active={obj.is_active}")

        if dry_run:
            transaction.set_rollback(True)

    print("\nImport finished.")
    if not dry_run:
        print(f"New records created: {created_count}")
        print(f"Existing records updated: {updated_count}")
        print(f"Records skipped: {skipped_count}")
        print(f"Total bursaries now in database: {Bursary.objects.count()}")
        print("2027 bursaries now in database:", Bursary.objects.filter(closing_date__year=2027).count())


if __name__ == "__main__":
    main()
