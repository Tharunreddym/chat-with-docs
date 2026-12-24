# Measuring the search

`python -m eval.run` asks 58 questions about three short documents and checks at which position the passage with the answer appears. CI runs it on every change and fails when the search gets worse.

42 questions avoid the words of the text on purpose. "How do I get rid of an old battery?" has to find "Batteries do not belong in household waste". The other 16 are exact names, codes and numbers, such as "E09".

## Results

| Search | Right passage first | In the top 3 | In the top 5 | MRR |
|---|---|---|---|---|
| First version (TF-IDF) | 22% | 34% | 41% | 0.33 |
| Words (BM25) | 50% | 62% | 66% | 0.57 |
| Meaning (vectors) | 78% | 95% | 97% | 0.86 |
| Both, same weight | 64% | 84% | 91% | 0.75 |
| **Both, words count 0.2, as used** | **78%** | **95%** | **97%** | **0.86** |

MRR is the average of 1 divided by the position. 1.0 means always first.

Combining two searches with the same weight is common advice. Here it made things worse: weak word matches pushed good passages down. With a small weight nothing is lost, and the app still finds things when the embedding model is switched off.

## Limits

The documents and questions were written for this project, and three short documents are an easy world. The weight was chosen with the same questions that measure it. The numbers compare search methods with each other. They do not predict how well the app does on your files.
