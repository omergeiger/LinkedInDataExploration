"""Make a mock LinkedIn export: a zip shaped like "Download your data", every value invented.

For testing and outside review without real data. Files and columns follow reference/linkedin_data_model.md
(every file there, same column order; check_mock.py holds the two together);
names, companies and text are made up here and share nothing with any real export.
Each run with the same --seed gives the same zip, byte for byte (fixed timestamps).
The zip holds MOCK_EXPORT.txt, which real exports never have: run.py uses it to keep the
mock out of data/raw/ and real exports out of data_mock/raw/.

Writes to --out:
  Complete_LinkedInDataExport_<MM-DD-YYYY>.zip   the export (./run.sh --mock runs the shipped one)
  names_to_hide.txt                              every invented person name: none may survive
                                                 pseudonymization (grep the pseudo copies for them)

Run: .venv/bin/python -I src/mock_utils/mock_export.py --out /some/folder [--seed 7] [--post-cutoff | --sparse]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import random
import zipfile
from pathlib import Path

FIRST = ["Avery", "Blake", "Casey", "Devon", "Emery", "Finley", "Harper", "Jordan", "Kendall", "Logan",
         "Morgan", "Noel", "Parker", "Quinn", "Reese", "Rowan", "Sawyer", "Tatum", "Wren", "Zion"]
LAST = ["Quillfeather", "Brightwater", "Mossgrove", "Ashcombe", "Thistlewood", "Larkspur", "Fennimore",
        "Oakhollow", "Wexley", "Pembrook", "Halloway", "Crestfield", "Marlowe", "Sterling", "Vantreece"]
# invented Hebrew-script names, some with a defective-spelling variant used in text
HE_PEOPLE = [("נויה", "גלבוע-טסט", "נויה"), ("עידו", "שקדיאלי", "עדו"), ("מיכל", "פרחוני", "מכל"),
             ("יונתן", "רקפתי", "יונתן"), ("תמר", "אלוני-מוק", "תמר")]
COMPANIES = ["Acme Analytics", "Globex AI", "Initech", "Umbrella Data", "Hooli Labs", "Vandelay Systems",
             "Stark Insights", "Wayne Robotics", "Soylent Cloud", "Cyberdyne Research"]
TITLES = ["Data Scientist", "Senior Software Engineer", "Engineering Manager", "Director of AI",
          "Technical Recruiter", "VP Product", "Founder", "Research Scientist", "Staff Engineer", "Student"]
SKILLS = ["Machine Learning", "Python", "Leadership", "NLP", "Computer Vision", "SQL"]
OWNER = ("Avery", "Mockowner")
MOCK_MARKER = "MOCK_EXPORT.txt"   # same name as run.py's MOCK_MARKER


def slug(first: str, last: str, i: int) -> str:
    return f"{first}-{last}-{i:03d}".lower().replace(" ", "-")


def url(s: str, rng: random.Random) -> str:
    # LinkedIn uses both formats across files; the loader must normalize them
    return f"https://www.linkedin.com/in/{s}" if rng.random() < 0.7 else f"www.linkedin.com/in/{s}"


def csv_text(header: list[str], rows: list[list], preamble: list[str] | None = None) -> str:
    buf = io.StringIO()
    for line in preamble or []:
        buf.write(line + "\n")
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--post-cutoff", action="store_true", help="connections without email, company, title")
    ap.add_argument("--sparse", action="store_true",
                    help="a near-empty export: profile, a few connections, header-only messages and posts")
    ap.add_argument("--date", default="2027-01-15", help="export date (YYYY-MM-DD)")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    export = dt.date.fromisoformat(a.date)
    files: dict[str, str] = {}
    hide: set[str] = set()

    # ---------------------------------------------------------------- people
    people = []   # (first, last, slug, url, company, title, connected)
    for i in range(120):
        f, l = rng.choice(FIRST), rng.choice(LAST)
        s = slug(f, l, i)
        people.append((f, l, s, url(s, rng), rng.choice(COMPANIES), rng.choice(TITLES),
                       export - dt.timedelta(days=rng.randint(1, 3650))))
    for i, (f, l, _) in enumerate(HE_PEOPLE):
        s = f"he-person-{i:02d}"
        people.append((f, l, s, url(s, rng), rng.choice(COMPANIES), rng.choice(TITLES),
                       export - dt.timedelta(days=rng.randint(1, 900))))
    for f, l, *_ in people:
        hide.add(f"{f} {l}")
    hide.add(" ".join(OWNER))
    owner_url = "https://www.linkedin.com/in/avery-mockowner"

    # ---------------------------------------------------------------- profile, positions, account file
    files["Profile.csv"] = csv_text(
        ["First Name", "Last Name", "Maiden Name", "Address", "Birth Date", "Headline", "Summary", "Industry",
         "Zip Code", "Geo Location", "Twitter Handles", "Websites", "Instant Messengers"],
        [[OWNER[0], OWNER[1], "", "1 Mock Street, Testville", "Jan 1, 1990", "Mock account for testing",
          "Invented profile. Reach me at avery@example.com or +1 555 010 0199.", "Software", "00000",
          "Testville", "", "[https://example.com]", ""]])
    files["Positions.csv"] = csv_text(
        ["Company Name", "Title", "Description", "Location", "Started On", "Finished On"],
        [["Globex AI", "Head of Data", "Leads a mock team.", "Testville", "Mar 2022", ""],
         ["Initech", "Data Scientist", "Built mock models.", "Testville", "Jan 2018", "Feb 2022"]])
    files["Logins.csv"] = csv_text(  # account file: the pipeline must never load it for stats
        ["Login Date", "IP Address", "User Agent", "Login Type"],
        [[f"{export - dt.timedelta(days=d)} 08:00:00 UTC", f"203.0.113.{d}", "MockBrowser/1.0", "WEB"]
         for d in range(1, 6)])
    files["Skills.csv"] = csv_text(["Name"], [[s] for s in SKILLS])

    # ---------------------------------------------------------------- connections
    conn_rows = []
    for k, (f, l, s, u, co, ti, day) in enumerate(people):
        email = f"{f.lower()}.{l.lower()}@example.org" if k % 15 == 0 else ""
        if k in (5, 6):   # closed accounts: no name or URL
            f, l, u = "", "", ""
        row = [f, l, u, email, co, ti, day.strftime("%d %b %Y")]
        conn_rows.append(row if not a.post_cutoff else [row[0], row[1], row[2], row[6]])
    header = (["First Name", "Last Name", "URL", "Email Address", "Company", "Position", "Connected On"]
              if not a.post_cutoff else ["First Name", "Last Name", "URL", "Connected On"])
    files["Connections.csv"] = csv_text(header, conn_rows, preamble=[
        "Notes:", '"Mock export: every value is invented."', ""])

    # ---------------------------------------------------------------- messages
    msgs = []
    owner = " ".join(OWNER)

    def conv(cid, title, turns, start):
        t = start
        for frm, frm_url, to, to_url, text in turns:
            t += dt.timedelta(minutes=rng.randint(5, 600))
            msgs.append([cid, title, frm, frm_url, to, to_url, f"{t:%Y-%m-%d %H:%M:%S} UTC", "", text, "INBOX", ""])

    def name(p):
        return f"{p[0]} {p[1]}"

    other = people[10]
    for c in range(30):   # one-to-one with connections, in both directions
        p = people[rng.randint(0, 119)]
        start = dt.datetime.combine(export - dt.timedelta(days=rng.randint(1, 2000)), dt.time(9))
        hi = f"Hi {p[0]}, good to connect. Ping me at {OWNER[0].lower()}@example.com."
        turns = [(owner, owner_url, name(p), p[3], hi),
                 (name(p), p[3], owner, owner_url, f"Thanks {OWNER[0]}! Call me on 054-555-0{c:03d}. "
                                                   f"Have you met {name(other)}?"),
                 (owner, owner_url, name(p), p[3], "Not yet. Meeting on 2026-03-14 works.")]
        if c % 5 == 0:
            turns = turns[1:]                      # they started
        if c % 7 == 0:
            turns = turns[:-1]                     # they wrote last: waiting on the owner
        conv(f"mock-c{c:03d}", "", turns, start)
    for i, (f, l, variant) in enumerate(HE_PEOPLE):   # Hebrew, with spelling variants and a prefix
        p = people[120 + i]
        start = dt.datetime.combine(export - dt.timedelta(days=rng.randint(1, 300)), dt.time(10))
        conv(f"mock-he{i}", "", [
            (name(p), p[3], owner, owner_url, f"היי, שמי {variant}. ראיתי שעבדת עם {f} {l}, אשמח לדבר."),
            (owner, owner_url, name(p), p[3], f"היי {variant}, בשמחה. ול{f} יש גם רעיון טוב."),
        ], start)
    late = dt.datetime.combine(export - dt.timedelta(days=20), dt.time(11))
    conv("mock-unanswered", "", [(name(people[30]), people[30][3], owner, owner_url,
                                  "Hello! Would love your advice on a role at Hooli Labs.")], late)
    conv("mock-recruiter", "", [("Kerrigan Outsider", "https://www.linkedin.com/in/kerrigan-outsider-999", owner,
                                 owner_url, "Hi, my name is Kerrigan and I'm a recruiter at Vandelay Systems.")], late)
    hide.add("Kerrigan Outsider")
    conv("mock-sponsored", "Sponsored Conversation", [("LinkedIn Member", "", owner, owner_url,
                                                       "Hi %FIRSTNAME%, try our premium plan today.")], late)
    conv("mock-member", "", [("LinkedIn Member", "", owner, owner_url, "Hi, I'm Thessaly from a closed account."),
                             (owner, owner_url, "LinkedIn Member", "", "Thanks, noted.")], late)
    hide.add("Thessaly")
    g = [people[40], people[41]]
    conv("mock-group", "Mock group chat", [
        (name(g[0]), g[0][3], f"{owner}, {name(g[1])}", f"{owner_url},{g[1][3]}", f"Hi both, {g[1][0]} meet {OWNER[0]}."),
        (owner, owner_url, f"{name(g[0])}, {name(g[1])}", f"{g[0][3]},{g[1][3]}", "Nice to meet you!")], late)
    # strong ties (many one-to-one messages): one that went quiet years ago, one still active
    for cid, p, days_ago, n in (("mock-strong-dormant", people[100], 1600, 18),
                                ("mock-strong-active", people[101], 60, 17)):
        start = dt.datetime.combine(export - dt.timedelta(days=days_ago), dt.time(9))
        conv(cid, "", [(owner, owner_url, name(p), p[3], f"Mock catch-up, part {k}.") if k % 2 == 0 else
                       (name(p), p[3], owner, owner_url, f"Mock reply, part {k}.") for k in range(n)], start)
    files["messages.csv"] = csv_text(
        ["CONVERSATION ID", "CONVERSATION TITLE", "FROM", "SENDER PROFILE URL", "TO", "RECIPIENT PROFILE URLS",
         "DATE", "SUBJECT", "CONTENT", "FOLDER", "ATTACHMENTS"], msgs)

    # ---------------------------------------------------------------- invitations, endorsements, recommendations
    inv = []
    for k in range(12):
        p = people[50 + k]
        t = dt.datetime.combine(export - dt.timedelta(days=k * 9), dt.time(13))
        stamp = f"{t.month}/{t.day}/{t:%y}, 1:00 PM"
        if k % 2:
            inv.append([name(p), owner, stamp, f"Hi {OWNER[0]}, {p[0]} here from {p[4]}.", "INCOMING", p[3], owner_url])
        else:
            inv.append([owner, name(p), stamp, "", "OUTGOING", owner_url, p[3]])
    files["Invitations.csv"] = csv_text(
        ["From", "To", "Sent At", "Message", "Direction", "inviterProfileUrl", "inviteeProfileUrl"], inv)
    er = [[f"{export - dt.timedelta(days=k)} 10:00:00 UTC".replace("-", "/"), rng.choice(SKILLS),
           people[60 + k][0], people[60 + k][1], people[60 + k][3], "ACCEPTED"] for k in range(10)]
    eg = [[f"{export - dt.timedelta(days=k)} 10:00:00 UTC".replace("-", "/"), rng.choice(SKILLS),
           people[70 + k][0], people[70 + k][1], people[70 + k][3], "ACCEPTED"] for k in range(10)]
    files["Endorsement_Received_Info.csv"] = csv_text(
        ["Endorsement Date", "Skill Name", "Endorser First Name", "Endorser Last Name", "Endorser Public Url",
         "Endorsement Status"], er)
    files["Endorsement_Given_Info.csv"] = csv_text(
        ["Endorsement Date", "Skill Name", "Endorsee First Name", "Endorsee Last Name", "Endorsee Public Url",
         "Endorsement Status"], eg)
    rg, rr = people[80], people[81]
    rec_header = ["First Name", "Last Name", "Company", "Job Title", "Text", "Creation Date", "Status"]
    files["Recommendations_Given.csv"] = csv_text(rec_header, [[rg[0], rg[1], rg[4], rg[5],
        f"{rg[0]} is a careful engineer; working with {rg[0]} was a pleasure.", "01/02/26, 9:00 AM", "VISIBLE"]])
    files["Recommendations_Received.csv"] = csv_text(rec_header, [[rr[0], rr[1], rr[4], rr[5],
        f"{OWNER[0]} led our team well. - {rr[0]}", "02/03/26, 9:00 AM", "VISIBLE"]])
    files["Member_Follows.csv"] = csv_text(["Date", "Status", "FullName"],
                                           [[f"{export} 09:00:00", "Active", name(people[90])]])
    files["Company Follows.csv"] = csv_text(["Organization", "Followed On"],
                                            [[c, f"{export} 09:00:00"] for c in COMPANIES[:4]])

    # ---------------------------------------------------------------- own activity
    files["Shares.csv"] = csv_text(["Date", "ShareLink", "ShareCommentary", "SharedUrl", "MediaUrl", "Visibility"],
        [[f"{export - dt.timedelta(days=30 * k)} 12:00:00", f"https://www.linkedin.com/feed/update/mock-{k}",
          f"Mock post {k}, thanks {name(people[k])}!", "", "", "MEMBER_NETWORK"] for k in range(8)])
    files["Comments.csv"] = csv_text(["Date", "Link", "Message"],
        [[f"{export - dt.timedelta(days=11 * k)} 12:00:00", "https://www.linkedin.com/feed/update/mock",
          f"Great point, {people[k + 20][0]}."] for k in range(10)])
    files["Reactions.csv"] = csv_text(["Date", "Type", "Link"],
        [[f"{export - dt.timedelta(days=3 * k)} 12:00:00", "LIKE", "https://www.linkedin.com/feed/update/mock"]
         for k in range(25)])
    # SearchQueries: LinkedIn leaves commas unquoted; the loader folds the extra fields
    sq = "Time,Search Query\n" + "".join(
        f"{export - dt.timedelta(days=k):%Y/%m/%d} 21:00:00 UTC,{q}\n" for k, q in enumerate(
            ["data scientist", "engineering manager, hybrid, remote", name(people[3]), "Globex AI", "director of ai"]))
    files["SearchQueries.csv"] = sq
    files["Jobs/Saved Jobs.csv"] = csv_text(["Saved Date", "Job Url", "Job Title", "Company Name"],
        [[f"{(export - dt.timedelta(days=4 * k)).month}/{(export - dt.timedelta(days=4 * k)).day}/26, 9:00 AM",
          f"https://www.linkedin.com/jobs/view/mock{k}", rng.choice(TITLES), rng.choice(COMPANIES)] for k in range(15)])
    files["Jobs/Job Applications.csv"] = csv_text(
        ["Application Date", "Contact Email", "Contact Phone Number", "Company Name", "Job Title", "Job Url",
         "Resume Name", "Question And Answers"],
        [["12/1/26, 9:00 AM", "avery@example.com", "+1 555 010 0199", "Globex AI", "Director of AI",
          "https://www.linkedin.com/jobs/view/mock1", "Mock_CV.pdf", "Years of experience?: 8"]])

    # ---------------------------------------------------------------- the rest of the archive
    # Every other file in reference/linkedin_data_model.md, with its columns in the same order, so a mock run
    # rebuilds the whole data model (check_mock.py compares file and column names).
    day = lambda k: f"{export - dt.timedelta(days=k)} 10:00:00"   # noqa: E731
    np_ = people[95]
    files["Notes.csv"] = csv_text(
        ["Connection First Name", "Connection Last Name", "Connection Profile URL", "Note", "Created On",
         "Edited On"], [[np_[0], np_[1], np_[3], f"Met {np_[0]} at a mock meetup.", day(40), day(39)]])
    files["Hashtag_Follows.csv"] = csv_text(["HashTag", "CreatedTime", "LastModifiedTime", "State"],
                                            [["#mockdata", day(200), day(100), "FOLLOWING"]])
    files["Reviews.csv"] = csv_text(
        ["Reviewee", "Review Type", "Review Section", "Creation Date", "Rating", "Review Text", "Reviewer",
         "Review Tags"], [[name(people[96]), "SERVICE_PROVIDER", "MOCK", day(60), "5", "", owner, ""]])
    msg_header = ["CONVERSATION ID", "CONVERSATION TITLE", "FROM", "SENDER PROFILE URL", "TO",
                  "RECIPIENT PROFILE URLS", "DATE", "SUBJECT", "CONTENT", "FOLDER"]
    files["guide_messages.csv"] = csv_text(msg_header, [["mock-guide-1", "", "", "", "", "", f"{day(5)} UTC", "",
                                                         "How do I update my mock headline?", "INBOX"]])
    files["learning_coach_messages.csv"] = csv_text(msg_header, [
        ["mock-coach-1", "Mock coaching", owner, owner_url, "Learning Coach", "", f"{day(6)} UTC", "",
         "Which mock course fits a data role?", "INBOX"]])
    files["learning_role_play_messages.csv"] = csv_text(msg_header, [])
    files["LearningCoachMessages.csv"] = csv_text(   # LinkedIn puts a conversation id in the header
        ["conversation: 3f2a9c1e-7b4d-4e8a-9c2f-1a6b3d5e7f90"], [["Mock coaching session notes."]])
    files["InstantReposts.csv"] = csv_text(["Date", "Link"],
                                           [[day(14), "https://www.linkedin.com/feed/update/mock-repost"]])
    files["Rich_Media.csv"] = csv_text(["Date/Time", "Media Description", "Media Link"],
        [[f"You uploaded a mock photo on {export - dt.timedelta(days=50)}", "A mock team photo.",
          "https://media.example.com/mock.jpg"]])
    files["Saved_Items.csv"] = csv_text(["savedItem", "CreatedTime"],
                                        [["https://www.linkedin.com/feed/update/mock-saved", day(9)]])
    files["Events.csv"] = csv_text(["Event Name", "Event Time", "Status", "External Url"],
                                   [["Mock Data Summit", "Jan 10, 2027", "ATTENDING", "https://example.com/summit"]])
    files["Profile Summary.csv"] = csv_text(["Profile Summary"], [["Invented summary of a mock profile."]])
    files["Education.csv"] = csv_text(
        ["School Name", "Start Date", "End Date", "Notes", "Degree Name", "Activities"],
        [["Mock University", "2008", "2012", "Thesis on invented data.", "B.Sc", "Chess club"]])
    files["Languages.csv"] = csv_text(["Name", "Proficiency"], [["English", "Native or bilingual proficiency"]])
    files["Learning.csv"] = csv_text(
        ["Content Title", "Content Description", "Content Type", "Content Last Watched Date (if viewed)",
         "Content Completed At (if completed)", "Content Saved", "Notes taken on videos (if taken)"],
        [["Mock SQL Basics", "An invented course about queries.", "COURSE", day(70), "", "false", ""]])
    files["Jobs/Job Seeker Preferences.csv"] = csv_text(
        ["Locations", "Industries", "Company Employee Count", "Preferred Job Types", "Job Titles",
         "Open To Recruiters", "Dream Companies", "Profile Shared With Job Poster",
         "Job Title For Searching Fast Growing Companies", "Introduction Statement", "Phone Number",
         "Job Seeker Activity Level", "Preferred Start Time Range", "Commute Preference Starting Address",
         "Commute Preference Starting Time", "Mode Of Transportation", "Maximum Commute Duration",
         "Open Candidate Visibility", "Job Seeking Urgency Level", "Semantic Preferences"],
        [["Testville", "", "51-200", "", "Director of AI", "Yes", "", "Yes", "", "", "+1 555 010 0199",
          "", "", "1 Mock Street, Testville", "", "", "", "", "CASUALLY_LOOKING", ""]])
    files["Jobs/Saved Jobs_1.csv"] = csv_text(["Saved Date", "Job Url", "Job Title", "Company Name"],
        [["11/2/26, 9:00 AM", "https://www.linkedin.com/jobs/view/mock99", "Staff Engineer", "Initech"]])
    files["SavedJobAlerts.csv"] = csv_text(["ALERT_PARAMETERS", "QUERY_CONTEXT", "SAVED_SEARCH_ID"],
                                           [["keywords=mock", "JOBS", "1001"]])
    files["Job Applicant Saved Screening Question Responses.csv"] = csv_text(
        ["Question", "Answer"], [["Years of experience?", "8"]])
    files["Ads Clicked.csv"] = csv_text(["Ad clicked Date", "Ad Title/Id"], [[day(3), "100200300"]])
    files["LAN Ads Engagement.csv"] = csv_text(["Action", "Date", "Ad Title/Id", "Page/App"],
                                               [["CLICK", day(4), "100200301", "mock-app"]])
    files["Topical_profile_inferences_alpha.csv"] = csv_text(["ScoreType", "Topic", "Value", "Type"],
                                                             [["AFFINITY", "Mock analytics", "0.8", "TOPIC"]])
    # account files: the pipeline reads their first line only
    files["Ad_Targeting.csv"] = csv_text(   # LinkedIn repeats some headers in this file
        ["Member Age", "Buyer Groups", "Company Names", "Company Names", "Company Follower of", "Company Names",
         "Company Category", "Company Size", "Degrees", "degreeClass", "Devices", "Member Schools",
         "Company Growth Rate", "Fields of Study", "Company Connections", "Function By Size", "Job Functions",
         "Member Gender", "Graduation Year", "Member Groups", "Company Industries", "inferredLanguages",
         "Member Interests", "Interface Locales", "interfaceLocale", "Member Traits",
         "High Value Audience Segments", "Profile Locations", "Company Revenue", "Job Seniorities",
         "Member Skills", "Standard Audience Segments", "Job Titles", "Job Titles", "Job Titles",
         "Years of Experience"], [["25-34"] + ["mock"] * 35])
    files["Email Addresses.csv"] = csv_text(["Email Address", "Confirmed", "Primary", "Updated On"],
                                            [["avery@example.com", "Yes", "Yes", day(300)]])
    files["Inferences_about_you.csv"] = csv_text(["Category", "Type of inference", "Description", "Inference"],
                                                 [["Mock", "Mock", "An invented inference.", "mock"]])
    files["PhoneNumbers.csv"] = csv_text(["Extension", "Number", "Type"], [["", "+1 555 010 0199", "Mobile"]])
    files["Whatsapp Phone Numbers.csv"] = csv_text(["Number", "Extension", "Is_WhatsApp_Number"],
                                                   [["+1 555 010 0199", "", "true"]])
    files["Private_identity_asset.csv"] = csv_text(["Private Identity Asset Name", "Private Identity Asset Raw Text"],
                                                   [["Mock_CV.pdf", "Invented CV text."]])
    files["Receipts_v2.csv"] = csv_text(
        ["First Name", "Last Name", "Billing Country", "Postal Code", "Transaction Made At", "Payment Method Type",
         "Invoice Number", "Description", "Tax Amount", "Sub Total", "Total Amount", "Currency Code"],
        [[OWNER[0], OWNER[1], "Testland", "00000", day(30), "CARD", "MOCK-0001", "Mock Premium", "0", "10",
          "10", "USD"]])
    files["Registration.csv"] = csv_text(["Registered At", "Registration Ip", "Subscription Types"],
                                         [[day(3000), "203.0.113.1", "Basic"]])
    files["Security Challenges.csv"] = csv_text(
        ["Challenge Date", "IP Address", "User Agent", "Country", "Challenge Type"],
        [[day(100), "203.0.113.2", "MockBrowser/1.0", "Testland", "EMAIL_PIN"]])
    files["Verifications/Verifications.csv"] = csv_text(
        ["First name", "Middle name", "Last name", "Verification type", "Organization name", "Email address",
         "Country", "State", "City", "Year of birth", "Issuing authority", "Document type",
         "Verification service provider", "Verified date", "Expiry date"],
        [[OWNER[0], "", OWNER[1], "IDENTITY", "", "", "Testland", "", "Testville", "1990", "Mock Authority",
          "PASSPORT", "MockVerify", day(200), ""]])

    if a.sparse:   # what a new or barely used account exports: most files absent or header-only
        files = {k: v for k, v in files.items() if k in ("Profile.csv",)}
        files["Connections.csv"] = csv_text(header, conn_rows[:3], preamble=["Notes:", '"Mock sparse export."', ""])
        files["messages.csv"] = "CONVERSATION ID\n"
        files["Shares.csv"] = "Date,ShareLink,ShareCommentary,SharedUrl,MediaUrl,Visibility\n"
        hide = {" ".join(OWNER)} | {f"{p[0]} {p[1]}" for p in people[:3]}

    # ---------------------------------------------------------------- write
    a.out.mkdir(parents=True, exist_ok=True)
    zpath = a.out / f"Complete_LinkedInDataExport_{export:%m-%d-%Y}.zip"
    files[MOCK_MARKER] = ("Mock LinkedIn export: every value is invented "
                          "(src/mock_utils/mock_export.py). Run it with ./run.sh --mock.\n")
    stamp = (export.year, export.month, export.day, 0, 0, 0)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for name_, text in sorted(files.items()):
            info = zipfile.ZipInfo(name_, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, text)
    (a.out / "names_to_hide.txt").write_text("\n".join(sorted(hide)) + "\n", encoding="utf-8")
    print(f"wrote {zpath.name} ({len(files)} files) and names_to_hide.txt ({len(hide)} names) to {a.out}")


if __name__ == "__main__":
    main()
