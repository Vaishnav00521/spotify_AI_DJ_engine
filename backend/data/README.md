# Data files

* `tracks.json`: the 60-track fictional catalogue.
* `sentiment_labeled.csv`: 734 chat messages with a fixed `split` column. `dev` (210) and `train` (284)
  are what the scorer is trained and tuned on. `test` (90, read twice) and `test2` (150, written
  before the learned scorer existed and read once, after the model was frozen) are report-only and
  must never be trained or tuned on; a unit test checks that no held-out message is also a training
  message.

**The labels were drafted by an AI assistant and have not yet been reviewed by a person.** The
brief asks the developer to review and correct them; until that is done the accuracy figures in
`docs/evidence/sentiment_eval.txt` describe the scorer against a draft, not against ground truth.

## qa_questions.csv

Questions for the Ask-the-DJ retriever, each with the note it should find (blank when the notes
cannot answer it) and the four tracks in play. Written by the AI assistant, like the other labels.

| `split` | Rows | Use |
|---|---|---|
| `dev` | 30 | Tune the threshold on these |
| `test` | 26 | First held-back set. Read four times, so it is only a regression check |
| `test2` | 50 | Second held-back set, written before the D-66 scoring existed. Report this one; do not tune on it |

Run `python -m scripts.qa_eval --split <name> --errors`.
