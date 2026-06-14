# AI_USAGE

## Tool Used

OpenAI Codex was used as the development collaborator to inspect the assignment, design the app, implement the backend/frontend, and write documentation.

## Key Prompts

- "Read the assignment PDF and CSV, then complete the project with proper UI/UX and provide run steps."
- "Build the importer so every data anomaly is surfaced with an explicit handling policy."
- "Keep the implementation simple enough to explain in a live review."

## AI Mistakes Caught And Corrected

- Initial instinct was to use a Node/React stack, but the local runtime did not include the needed server/database packages. The implementation was corrected to Python standard library plus SQLite.
- A silent interpretation of ambiguous dates would have been risky. The importer now reports slash-date normalization and the special `04/05/2026` policy.
- Settlements could easily be modeled as normal expenses. The app separates them into a `settlements` table so imported payments do not distort expense totals.
- USD values could have been left as numeric rupees. The importer now converts USD rows at a documented fixed rate and reports each conversion.
