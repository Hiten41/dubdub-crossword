# A crossword that learns from play

Run `python run.py` with Python 3.11 or newer. The recorded experiment uses only the standard library, needs no API key and runs offline. The command trains from scratch on five dates, freezes the creator, writes three final puzzles and compares them with the initial policy. No edits or prompts are needed between rounds.

- `submission/final-1.json` through `final-3.json` contain the grids, numbered entries, source links and attempts.
- `submission/improvement-log.json` records the number solved and each probability before and after learning.
- `evaluation.json` gives paired results for the final dates. `python evaluate.py` repeats the comparison on five extra seeds. This takes longer than the main run.
- `submission/choices.pdf` explains the decisions and limitations.

The assignment's checker can be placed beside `run.py` for automatic validation. The original checker is available in the [starter folder](https://drive.google.com/drive/folders/1i8kqR4JnTwrU0dtBC_jwWfH8uXf7mCGX). To validate the submitted files directly, run

```sh
python check_puzzle.py submission/final-1.json submission/final-2.json submission/final-3.json
```

## News and dates

The daily files in `news/` contain headlines, source URLs, publication dates, topics, up to three short passages and unordered word counts from article paragraphs. The importer checks the publisher's publication timestamp against the requested date. It strips author profiles and page furniture before indexing. The player sees only the headlines and, for its own topic, the article word counts.

The five training dates are December 24, 26, 27, 28 and 29. I tested the generator on December 25. I froze the creator and player in commit `98f2226` before fetching the final stories. December 19 and 21 were new dates. January 1 was already used in an earlier experiment, so I used a fresh India Today collection and excluded the articles examined in previous runs. None of the 35 final January 1 URLs occur in the earlier two collections. January 1 is the day before the planned January 2 submission in India.

`clues.py` generates the candidate pool from scratch. It selects words of four to nine letters that recur in the article, masks one occurrence in a headline or short passage, and rejects clues containing the answer. It ranks the options by context, distinctiveness, frequency and length. It keeps candidates both inside and outside the headline to vary difficulty. No answer list or handcrafted clues are required.

## How it works

1. `creator.py` tries 800 seeded layouts. It starts near the middle and adds perpendicular words at matching letters. It rejects collisions, touching parallel runs and words extending beyond the grid. The objective penalizes squared distance from 5.35 predicted solves per persona and rewards crossings. Each entry comes from a different story. The creator caps each topic at three words when coverage allows.
2. `player.py` builds a fresh index for every play. The reader sees headlines on every topic and article word counts only for its own topic. It retrieves words of the required length from stories matching clue terms. It ranks by overlap, headline presence and log frequency. A correct guess reveals letters. The reader takes its most confident remaining slot, skips weak guesses and stops at three, four or six consecutive misses. The only feedback from the answer key is a boolean.
3. The creator estimates difficulty using the same public retrieval rules. It considers which stronger candidates would be ruled out by letters from likely solves. Three passes approximate the spread of those letters. Clear means no stronger candidate remains, close means one or two remain, and obscure means more than two remain or the answer is absent from the retrieved list.
4. Each persona and band starts with one virtual hit and miss. The creator adds one hit or miss per observed attempt and uses hits divided by total attempts, including the two virtual observations, as the next probability. Unattempted slots give no feedback. Only these counts carry over. The final policy is fixed for all three puzzles.

## Results

| Date | Initial sports / entertainment / current affairs | Learned sports / entertainment / current affairs |
| --- | --- | --- |
| Dec 19 | 5 / 4 / 4 | 5 / 5 / 5 |
| Dec 21 | 6 / 5 / 6 | 5 / 5 / 5 |
| Jan 1 | 6 / 6 / 6 | 5 / 5 / 5 |

The target is 5 or 6. The initial creator hit it in 7 of 9 plays and the learned creator in 9 of 9. These are repeated runs on the same three dates, with a player whose retrieval rules are known to the creator.

## Try another day

For an additional day with enough archive coverage, install the optional dependencies and index the stories. The date below is a tested example.

```sh
python -m pip install requests beautifulsoup4
python newsroom.py 2026-12-25
python run.py --day 2026-12-25
```

This retrains on the original five dates and writes `demo.json` with the frozen policy. Use the optional `--source india` flag to read current India Today section pages. The default source is the Guardian archive. The search can fail on days with sparse coverage or incompatible word lengths.
