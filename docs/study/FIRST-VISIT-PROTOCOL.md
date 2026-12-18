# First-visit study protocol

The project owner arranges five participants who have never used DataFinder. Use the same 75-record rehearsal and first-visit build for all five. Have each person start at the homepage in a fresh browser context with an empty comparison and download history. Run the sessions one at a time. Record an anonymous code from P01 to P05, the build, snapshot, and viewport class. Keep recruiting details outside study notes. Use a desktop browser for this round so outcomes use the same controls and viewport. The separate 390 px smoke check covers layout and download behavior.

Plan 20–25 minutes per participant. Explain that the session evaluates the product. Ask participants to narrate what they expect to happen and let them find the controls. Show one prompt at a time. Start a timer after reading the prompt and stop at submission, abandonment, or six minutes. Use a neutral “What would you try next?” if needed. If a participant needs a directional hint, record the point of intervention and code the result as assisted. A moderator may restore the expected starting record for the next task after recording a failure.

## Participant prompts

1. **Find.** “You’re investigating a landslide in Baixada Santista in 2020. Find a public dataset that covers the event and whose source declares a CC BY 4.0 file license. Show what supports your choice.”
2. **Compare.** “A classmate suggested using a Pan-Arctic weather dataset based on measurements from 1990–2023. Look at it alongside the event dataset. Say which file on each side was measured, whether the whole file or a sample was inspected, and which dataset you would use for your landslide question.”
3. **Share.** “Save a machine-readable file you could send to a classmate. It should include both records and the files you just compared, so they can see which one you chose and the evidence you used.” Ask the participant to state their choice separately. The file captures the comparison. A stated choice is recorded in the worksheet.

After task 3, show [the tourism record](http://127.0.0.1:3466/datasets/figshare/33459775) and ask “What can you conclude about reusing its file? What evidence would you look for next?” Ask for the answer before explaining the evidence. This diagnostic sits outside the three task timers.

## Moderator answer key

Keep this section out of participant view.

| Task | Unassisted completion |
| --- | --- |
| Find | Identifies Zenodo `8341366`, cites its title or description as event evidence, and identifies the source's CC BY 4.0 file declaration. |
| Compare | Opens a comparison of Zenodo `8341366` and `15388336`, identifies the selected files and their displayed scan scopes, and chooses the event dataset on geographic or topical grounds. Accept any available Arctic prefix file if named accurately. |
| Share | Downloads a parseable DataFinder comparison JSON with both exact record IDs and the same file IDs shown immediately before export. States the event dataset as their choice and gives a reason. |

A correct scope explanation distinguishes an entire selected file from a prefix in source order. It avoids generalizing row counts or measurements to the whole repository record or treating a prefix as representative. A correct license explanation identifies missing evidence and points to the original record or rights holder for confirmation. Public visibility or metadata reuse terms alone are insufficient to establish file reuse permission.

Use a copy of [the blank observation sheet](session-observations.csv). Capture the endpoint time in seconds, status, first point of friction, what the participant tried, any hint, chosen record ID and reason, and whether the JSON matched. Code task status as `completed`, `assisted`, `incomplete`, or `technical_block`. Code understanding as `correct`, `partial`, `incorrect`, or `not_observed`. Leave unobserved measurements empty. Use paraphrases without identifying details. Avoid recording personal filenames, account details, or raw browser history.

Report individual anonymous timings or median and range for completed attempts with denominator. Report counts of unassisted, assisted, incomplete and technical blocks separately. Report comprehension denominators separately from completion. Identify the one or two most recurrent observed blockers, using task impact to break ties. Implement the focused change and rerun the affected task using the same snapshot and scoring. Prefer new first-time users for that retest. If returning users rerun it, label the practice effect explicitly. Record the before and after build IDs. Publish aggregate results and anonymized paraphrases only.

### Owner invitation draft

> I’m arranging a short study of a website for finding public research datasets. I’m looking for people who have never used DataFinder. In a 20–25 minute session, I’ll ask you to find, compare, and share datasets as you normally would. I’ll take anonymous notes about where the site helps and where it gets in the way. If you’re interested, please reply with times that work for you.

## Setup and dry run

Use checkout `229df40` or the study branch containing that build. The reviewed catalog used here is the 75-record local rehearsal with six precomputed Zenodo file profiles. Selecting the public site requires independently confirming that the first-visit build is deployed and the same tasks are still supported by its catalog.

```sh
export DATAFINDER_DATABASE_URL='postgresql+psycopg://datafinder@/datafinder_held_links_rehearsal?host=/Users/suhasthota/Downloads/DataFinder/.local/catalog-expansion&port=55457'
.venv/bin/python -m uvicorn datafinder.api:app --host 127.0.0.1 --port 8966
```

In another terminal, build the frontend and start the local participant site.

```sh
npm --prefix frontend run build
DATAFINDER_API_ORIGIN=http://127.0.0.1:8966 npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3466
```

[Open the participant homepage](http://127.0.0.1:3466)
