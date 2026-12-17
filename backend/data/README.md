# Data files

* `tracks.json`: the 60-track fictional catalogue.
* `sentiment_labeled.csv`: 300 chat messages (100 positive, 100 neutral, 100 negative) with a fixed
  `split` column: 210 `dev` rows (tune on these) and 90 `test` rows (report only, never tune).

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
