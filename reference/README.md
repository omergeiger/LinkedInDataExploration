# Reference data

Outside facts the code relies on. Nothing here describes one account.

## he_50k.txt

The 50,000 most frequent Hebrew words, one per line with its count
(`word count`), most frequent first.

- **What it is for:** pseudonymizing Hebrew text. Names are matched by
  consonant skeleton, so ordinary words can look like names. The top 500
  words on this list are never replaced, and a word in the top 2,000 is
  not taken for a name after "שמי" ("my name is"). Without the list,
  everything still runs, but more ordinary Hebrew words get hidden.
- **Source:** [hermitdave/FrequencyWords](https://github.com/hermitdave/FrequencyWords),
  built from OpenSubtitles 2018:
  https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/he/he_50k.txt
- **Retrieved:** 2026-12-13, committed unmodified as a fixed snapshot, so
  every clone and every check uses the same list.
  SHA-256 `0069e931eb1ca0aaf638ea806b0d9d5810d787c51ada944da564a2fb213af41d`.
- **License:** [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/),
  by Hermit Dave. The license covers this file only; the code that reads
  it is not affected.
- **Read by:** `src/pipeline/pseudonymize.py` (path in `src/lib/common.py`,
  `HE_WORDS`).

## linkedin_data_model.md

LinkedIn's "Download your data" archive format, the same for any account:
which files an archive can hold, their columns, how they join, and the
entity diagram.

- **What it is for:** documentation, and the code reads it too: its
  column names are the known LinkedIn headers the generated data model is
  allowed to show (`src/pipeline/schema.py`; path in `src/lib/common.py`,
  `SCHEMA`). The mock export follows it file for file and column for
  column, and `src/mock_utils/check_mock.py` holds the two together.
- **No account values:** no values, counts, fill rates or column kinds.
  Kinds are inferred from an export's values, so they stay in the
  generated `data/derived/data_model.md`. An archive holds a subset of the
  files listed: LinkedIn leaves out what an account never used.
- **Maintained by hand,** unlike the fixed snapshot above. Each run of
  `schema.py` ends `data/derived/data_model.md` with any file or column
  the export has beyond this file. Add those here and to
  `src/mock_utils/mock_export.py`, so the mock keeps covering the whole
  schema (`check_mock.py` fails otherwise).
