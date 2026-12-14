# Data model: LinkedIn full archive

LinkedIn's archive format, the same for any account: file names, column names and join keys only. An archive holds a subset of these files (LinkedIn leaves out what an account never used), and columns change between export dates. Maintained by hand: `src/pipeline/schema.py` lists what a new export has beyond this file, at the end of `data/derived/data_model.md`, for the owner to add here. Nothing here comes from one account's values: no kinds, counts or fill rates (those are in `data/derived/`).

## Entities and joins

Everything hangs off me. People link across files by **profile URL** where the file has one; recommendations, member follows and reviews have **names only**. Companies link only by **free-text name**. There are no links between other people (no who-knows-whom).

```mermaid
erDiagram
  ME ||--o{ CONNECTION : "Connections.csv"
  CONNECTION }o--o| COMPANY : "Company (free text)"
  ME ||--o{ POSITION : "Positions.csv"
  POSITION }o--|| COMPANY : "Company Name"
  ME ||--o{ INVITATION : "Invitations.csv (sent / received)"
  INVITATION }o--o| PERSON : "profile URL"
  ME ||--o{ MESSAGE : "messages.csv"
  MESSAGE }o--|| CONVERSATION : "CONVERSATION ID"
  MESSAGE }o--o{ PERSON : "sender / recipient profile URL"
  ME ||--o{ ENDORSEMENT : "given / received"
  ENDORSEMENT }o--|| PERSON : "profile URL"
  ENDORSEMENT }o--|| SKILL : "Skill Name"
  ME ||--o{ SKILL : "Skills.csv"
  ME ||--o{ RECOMMENDATION : "given / received"
  RECOMMENDATION }o--|| PERSON : "name only"
  ME ||--o{ MEMBER_FOLLOW : "Member_Follows.csv"
  MEMBER_FOLLOW }o--|| PERSON : "name only"
  CONNECTION |o--|| PERSON : "is a"
  ME ||--o{ POST : "Shares.csv"
  ME ||--o{ COMMENT : "Comments.csv"
  ME ||--o{ REACTION : "Reactions.csv"
  ME ||--o{ SEARCH : "SearchQueries.csv"
  ME ||--o{ SAVED_JOB : "Jobs/Saved Jobs.csv"
  SAVED_JOB }o--|| COMPANY : "Company Name"
  ME ||--o{ JOB_APPLICATION : "Jobs/Job Applications.csv"
  JOB_APPLICATION }o--|| COMPANY : "Company Name"
  ME ||--o{ COMPANY_FOLLOW : "Company Follows.csv"
  COMPANY_FOLLOW }o--|| COMPANY : "Organization"
```

Profile URLs are normalized to `in/<slug>` (`common.norm_url`) before joining.

## Files and columns

Join key marks columns used to link files.

### Network

**`Connections.csv`**

| Column | Join key |
|---|---|
| First Name | person name |
| Last Name | person name |
| URL | profile URL |
| Email Address | |
| Company | company name |
| Position | job title |
| Connected On | |

**`Invitations.csv`**

| Column | Join key |
|---|---|
| From | person name |
| To | person name |
| Sent At | |
| Message | |
| Direction | |
| inviterProfileUrl | profile URL |
| inviteeProfileUrl | profile URL |

**`Notes.csv`**

| Column | Join key |
|---|---|
| Connection First Name | person name |
| Connection Last Name | person name |
| Connection Profile URL | profile URL |
| Note | |
| Created On | |
| Edited On | |

**`Member_Follows.csv`**

| Column | Join key |
|---|---|
| Date | |
| Status | |
| FullName | person name |

**`Company Follows.csv`**

| Column | Join key |
|---|---|
| Organization | company name |
| Followed On | |

**`Hashtag_Follows.csv`**

| Column | Join key |
|---|---|
| HashTag | |
| CreatedTime | |
| LastModifiedTime | |
| State | |

### Endorsements and recommendations

**`Endorsement_Given_Info.csv`**

| Column | Join key |
|---|---|
| Endorsement Date | |
| Skill Name | skill name |
| Endorsee First Name | person name |
| Endorsee Last Name | person name |
| Endorsee Public Url | profile URL |
| Endorsement Status | |

**`Endorsement_Received_Info.csv`**

| Column | Join key |
|---|---|
| Endorsement Date | |
| Skill Name | skill name |
| Endorser First Name | person name |
| Endorser Last Name | person name |
| Endorser Public Url | profile URL |
| Endorsement Status | |

**`Recommendations_Given.csv`**

| Column | Join key |
|---|---|
| First Name | person name |
| Last Name | person name |
| Company | company name |
| Job Title | job title |
| Text | |
| Creation Date | |
| Status | |

**`Recommendations_Received.csv`**

| Column | Join key |
|---|---|
| First Name | person name |
| Last Name | person name |
| Company | company name |
| Job Title | job title |
| Text | |
| Creation Date | |
| Status | |

**`Reviews.csv`**

| Column | Join key |
|---|---|
| Reviewee | person name |
| Review Type | |
| Review Section | |
| Creation Date | |
| Rating | |
| Review Text | |
| Reviewer | person name |
| Review Tags | |

**`Skills.csv`**

| Column | Join key |
|---|---|
| Name | skill name |

### Messages

**`messages.csv`**

| Column | Join key |
|---|---|
| CONVERSATION ID | conversation ID |
| CONVERSATION TITLE | |
| FROM | person name |
| SENDER PROFILE URL | profile URL |
| TO | person name |
| RECIPIENT PROFILE URLS | profile URL |
| DATE | |
| SUBJECT | |
| CONTENT | |
| FOLDER | |
| ATTACHMENTS | |

**`guide_messages.csv`**

| Column | Join key |
|---|---|
| CONVERSATION ID | conversation ID |
| CONVERSATION TITLE | |
| FROM | person name |
| SENDER PROFILE URL | profile URL |
| TO | person name |
| RECIPIENT PROFILE URLS | profile URL |
| DATE | |
| SUBJECT | |
| CONTENT | |
| FOLDER | |

**`learning_coach_messages.csv`**

| Column | Join key |
|---|---|
| CONVERSATION ID | conversation ID |
| CONVERSATION TITLE | |
| FROM | person name |
| SENDER PROFILE URL | profile URL |
| TO | person name |
| RECIPIENT PROFILE URLS | profile URL |
| DATE | |
| SUBJECT | |
| CONTENT | |
| FOLDER | |

**`learning_role_play_messages.csv`**

| Column | Join key |
|---|---|
| CONVERSATION ID | conversation ID |
| CONVERSATION TITLE | |
| FROM | person name |
| SENDER PROFILE URL | profile URL |
| TO | person name |
| RECIPIENT PROFILE URLS | profile URL |
| DATE | |
| SUBJECT | |
| CONTENT | |
| FOLDER | |

**`LearningCoachMessages.csv`**

| Column | Join key |
|---|---|
| conversation: <id> | |

### My activity

**`Shares.csv`**

| Column | Join key |
|---|---|
| Date | |
| ShareLink | |
| ShareCommentary | |
| SharedUrl | |
| MediaUrl | |
| Visibility | |

**`Comments.csv`**

| Column | Join key |
|---|---|
| Date | |
| Link | |
| Message | |

**`Reactions.csv`**

| Column | Join key |
|---|---|
| Date | |
| Type | |
| Link | |

**`InstantReposts.csv`**

| Column | Join key |
|---|---|
| Date | |
| Link | |

**`Rich_Media.csv`**

| Column | Join key |
|---|---|
| Date/Time | |
| Media Description | |
| Media Link | |

**`Saved_Items.csv`**

| Column | Join key |
|---|---|
| savedItem | |
| CreatedTime | |

**`SearchQueries.csv`**

| Column | Join key |
|---|---|
| Time | |
| Search Query | |

**`Events.csv`**

| Column | Join key |
|---|---|
| Event Name | |
| Event Time | |
| Status | |
| External Url | |

### Profile and career

**`Profile.csv`**

| Column | Join key |
|---|---|
| First Name | person name |
| Last Name | person name |
| Maiden Name | |
| Address | |
| Birth Date | |
| Headline | |
| Summary | |
| Industry | |
| Zip Code | |
| Geo Location | |
| Twitter Handles | |
| Websites | |
| Instant Messengers | |

**`Profile Summary.csv`**

| Column | Join key |
|---|---|
| Profile Summary | |

**`Positions.csv`**

| Column | Join key |
|---|---|
| Company Name | company name |
| Title | job title |
| Description | |
| Location | |
| Started On | |
| Finished On | |

**`Education.csv`**

| Column | Join key |
|---|---|
| School Name | |
| Start Date | |
| End Date | |
| Notes | |
| Degree Name | |
| Activities | |

**`Languages.csv`**

| Column | Join key |
|---|---|
| Name | skill name |
| Proficiency | |

**`Learning.csv`**

| Column | Join key |
|---|---|
| Content Title | |
| Content Description | |
| Content Type | |
| Content Last Watched Date (if viewed) | |
| Content Completed At (if completed) | |
| Content Saved | |
| Notes taken on videos (if taken) | |

### Jobs

**`Jobs/Job Applications.csv`**

| Column | Join key |
|---|---|
| Application Date | |
| Contact Email | |
| Contact Phone Number | |
| Company Name | company name |
| Job Title | job title |
| Job Url | |
| Resume Name | |
| Question And Answers | |

**`Jobs/Job Seeker Preferences.csv`**

| Column | Join key |
|---|---|
| Locations | |
| Industries | |
| Company Employee Count | |
| Preferred Job Types | |
| Job Titles | job title |
| Open To Recruiters | |
| Dream Companies | |
| Profile Shared With Job Poster | |
| Job Title For Searching Fast Growing Companies | job title |
| Introduction Statement | |
| Phone Number | |
| Job Seeker Activity Level | |
| Preferred Start Time Range | |
| Commute Preference Starting Address | |
| Commute Preference Starting Time | |
| Mode Of Transportation | |
| Maximum Commute Duration | |
| Open Candidate Visibility | |
| Job Seeking Urgency Level | |
| Semantic Preferences | |

**`Jobs/Saved Jobs.csv`**

| Column | Join key |
|---|---|
| Saved Date | |
| Job Url | |
| Job Title | job title |
| Company Name | company name |

**`Jobs/Saved Jobs_1.csv`**

| Column | Join key |
|---|---|
| Saved Date | |
| Job Url | |
| Job Title | job title |
| Company Name | company name |

**`SavedJobAlerts.csv`**

| Column | Join key |
|---|---|
| ALERT_PARAMETERS | |
| QUERY_CONTEXT | |
| SAVED_SEARCH_ID | |

**`Job Applicant Saved Screening Question Responses.csv`**

| Column | Join key |
|---|---|
| Question | |
| Answer | |

### Ads

**`Ads Clicked.csv`**

| Column | Join key |
|---|---|
| Ad clicked Date | |
| Ad Title/Id | |

**`LAN Ads Engagement.csv`**

| Column | Join key |
|---|---|
| Action | |
| Date | |
| Ad Title/Id | |
| Page/App | |

**`Topical_profile_inferences_alpha.csv`**

| Column | Join key |
|---|---|
| ScoreType | |
| Topic | |
| Value | |
| Type | |

### Account (header read only, never loaded)

**`Ad_Targeting.csv`**

| Column | Join key |
|---|---|
| Member Age | |
| Buyer Groups | |
| Company Names | company name |
| Company Names | company name |
| Company Follower of | |
| Company Names | company name |
| Company Category | |
| Company Size | |
| Degrees | |
| degreeClass | |
| Devices | |
| Member Schools | |
| Company Growth Rate | |
| Fields of Study | |
| Company Connections | |
| Function By Size | |
| Job Functions | |
| Member Gender | |
| Graduation Year | |
| Member Groups | |
| Company Industries | |
| inferredLanguages | |
| Member Interests | |
| Interface Locales | |
| interfaceLocale | |
| Member Traits | |
| High Value Audience Segments | |
| Profile Locations | |
| Company Revenue | |
| Job Seniorities | |
| Member Skills | |
| Standard Audience Segments | |
| Job Titles | job title |
| Job Titles | job title |
| Job Titles | job title |
| Years of Experience | |

**`Email Addresses.csv`**

| Column | Join key |
|---|---|
| Email Address | |
| Confirmed | |
| Primary | |
| Updated On | |

**`Inferences_about_you.csv`**

| Column | Join key |
|---|---|
| Category | |
| Type of inference | |
| Description | |
| Inference | |

**`Logins.csv`**

| Column | Join key |
|---|---|
| Login Date | |
| IP Address | |
| User Agent | |
| Login Type | |

**`PhoneNumbers.csv`**

| Column | Join key |
|---|---|
| Extension | |
| Number | |
| Type | |

**`Private_identity_asset.csv`**

| Column | Join key |
|---|---|
| Private Identity Asset Name | |
| Private Identity Asset Raw Text | |

**`Receipts_v2.csv`**

| Column | Join key |
|---|---|
| First Name | person name |
| Last Name | person name |
| Billing Country | |
| Postal Code | |
| Transaction Made At | |
| Payment Method Type | |
| Invoice Number | |
| Description | |
| Tax Amount | |
| Sub Total | |
| Total Amount | |
| Currency Code | |

**`Registration.csv`**

| Column | Join key |
|---|---|
| Registered At | |
| Registration Ip | |
| Subscription Types | |

**`Security Challenges.csv`**

| Column | Join key |
|---|---|
| Challenge Date | |
| IP Address | |
| User Agent | |
| Country | |
| Challenge Type | |

**`Verifications/Verifications.csv`**

| Column | Join key |
|---|---|
| First name | person name |
| Middle name | |
| Last name | person name |
| Verification type | |
| Organization name | |
| Email address | |
| Country | |
| State | |
| City | |
| Year of birth | |
| Issuing authority | |
| Document type | |
| Verification service provider | |
| Verified date | |
| Expiry date | |

**`Whatsapp Phone Numbers.csv`**

| Column | Join key |
|---|---|
| Number | |
| Extension | |
| Is_WhatsApp_Number | |

