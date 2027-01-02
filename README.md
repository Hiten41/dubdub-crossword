# A crossword that learns from play

Two agents turn a day of news into an eight-word crossword and play it as three different readers. The creator learns from attempts during five rounds. The player uses a fixed local embedding model and starts each puzzle with an empty grid.

## Run the experiment

Use Python 3.11 or later and [Ollama](https://ollama.com/). Start Ollama locally, then run these commands from the repository root.

```sh
python -m pip install requests beautifulsoup4
ollama pull nomic-embed-text
python run.py
```

The last command runs all five learning rounds and the three final dates with no manual edits. It prints the scores for sports, entertainment and current affairs in that order. It also replays the initial policy with the same final dates and random seeds.

On the first run, the importer fetches article bodies from the publishers. The reader calls Ollama at `127.0.0.1:11434`. I used `nomic-embed-text:latest` with model ID `0a109f422b47`. The first run can take several minutes. The local `.articles/` and `.vectors/` caches speed up later runs. They store source text and embeddings, with no play history or answer keys. Publisher edits or a different model build may change scores. The importer checks the source digests and reports any differences. A source that is no longer available may prevent a fresh run.

## Submission files

- [Three puzzles and attempt logs](submission/) include a 9×9 grid, eight connected words and source links for each date.
- [Improvement log](submission/improvement-log.json) shows the number solved and each reader's estimated solve probabilities before and after every round.
- [One-page write-up](submission/choices.pdf) covers design decisions, results and limitations.
- [Paired evaluation](evaluation.json) compares the frozen creator with the initial policy. `python evaluate.py` runs an optional five-seed sensitivity check.

Place the original [assignment checker](https://drive.google.com/drive/folders/1i8kqR4JnTwrU0dtBC_jwWfH8uXf7mCGX) alongside `run.py` to validate every generated puzzle. To check only the three included files, run

```sh
python check_puzzle.py submission/final-1.json submission/final-2.json submission/final-3.json
```

## How the agents work

1. **News and clues.** `newsroom.py` checks each publication date against publisher metadata and removes author profiles and page furniture. `clues.py` finds recurring four- to nine-letter words in headlines and short passages, hides one occurrence and rejects any clue that still contains the answer. It ranks the choices by frequency, context, capitalization and length. The generator keeps both headline words and details available only in article bodies.
2. **Grid search.** `creator.py` tries 800 seeded layouts. Each entry must cross another at a shared letter and come from a distinct story. The grid builder rejects parallel touching, mismatched letters and accidental extra runs. The objective rewards crossings and minimizes squared distance from 5.35 expected solves per reader.
3. **Play.** Each reader sees every headline and full articles within its own topic. `semantic.py` embeds visible sentences and retrieves the 20 closest to the clue by cosine similarity. For each word of the required length, it masks that word in the source passage and compares the result with the clue. The score combines cosine similarity with this character-level match. `player.py` checks known letters and chooses its most confident remaining guess. Correct guesses reveal letters. Empty guesses count as misses. The three readers stop after three, four and six consecutive misses respectively.
4. **Learning.** The creator uses the same retrieval rules to estimate which alternatives could survive crossings. It groups entries as clear, close or obscure based on whether zero, one or two, or more than two higher-ranked alternatives survive. Missing answers count as obscure. Each reader and group starts with one virtual hit and one virtual miss. Only actual attempts update these counts. Hits divided by total observations gives the next estimated probability. The player gets a clue, slot geometry and boolean feedback. It never receives the answer key.

## Evaluation

The five training dates were December 24, 26, 27, 28 and 29, 2026. The semantic reader and creator were fixed at [e1e83da](https://github.com/Hiten41/dubdub-crossword/commit/e1e83da) before the new evaluation sources were collected. The final run uses 30 Guardian articles each from December 16 and 17 and 30 Indian Express articles from January 1. Both December dates were new. Earlier experiments used other January 1 coverage, so the January 1 holdout is at the article level. All 90 URLs were absent from the earlier collections. None of these plays updated the policy.

| Date | Initial policy | Learned policy |
| --- | --- | --- |
| Dec 16 | 5 / 4 / 5 | 5 / 5 / 5 |
| Dec 17 | 5 / 6 / 6 | 5 / 5 / 6 |
| Jan 1 | 6 / 6 / 7 | 5 / 5 / 5 |

Scores are in sports, entertainment and current affairs order. The initial policy reached the target of five or six words in 7 of 9 plays. The learned policy reached it in all 9. These results describe three puzzles played by a reader whose retrieval rules the creator knows. The generated clues retain source formatting, including a split initial letter in one December 16 article.

## Generate an additional puzzle

Choose a day with adequate coverage across all three topics. The first command collects a new snapshot. The second reruns training and writes `demo.json` with the frozen creator.

```sh
python newsroom.py 2026-12-25
python run.py --day 2026-12-25
```

The default source is the Guardian archive. Use `--source express` for the Indian Express archive or `--source india` for recent India Today section pages. Sparse days with too few compatible words can fail the layout search.
