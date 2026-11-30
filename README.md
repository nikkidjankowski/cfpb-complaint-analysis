Here is the updated `Complaints Git Hub/README.md`. The only changes are the two image paths, which now point at the files in `Complaints Git Hub/images`.

```markdown
# CFPB Complaint Root-Cause Analysis (North Carolina, July 2026)

Why do consumers complain about their banks? The CFPB's own categories, like "Managing an account," are too broad to say. In this project I used AI to read 172 written consumer complaints, label what actually went wrong, check those labels by hand, and analyze the results in Power BI.

![CFPB categories vs. AI root causes](<images/CFPB Issue Vs AI Issue.png>)

## Key findings

- **The CFPB's biggest category hides five different problems.** The 42 "Managing an account" complaints break down into money not posted (13), unauthorized transactions (10), frozen accounts (8), denied disputes (6), and scams (5).
- **Scam victims never got money back.** 0% of scam-payment complaints ended in monetary relief, compared with 29% of fee or offer complaints.
- **Payment apps have different problems than banks.** At Cash App (Block), 43% of complaints were scam payments and 29% were frozen accounts.
- **Bank of America gave monetary relief most often,** in 50% of its complaints. That rate is based on only 12 complaints.

![Monetary relief by root cause and company](<images/Monetary Relief.png>)

## How I built it

1. **Data source.** I downloaded CFPB Consumer Complaint Database records for July 2026 and filtered them to North Carolina and 16 companies: Charlotte and NC banks, major national banks and card issuers, and payment apps. That left 738 complaints, 172 of which include a written narrative.
2. **Sourcing problem.** On August 14, 2026, the CFPB stopped publishing complaint narratives in its live database. I got them from the CFPB's Narratives Archive instead.
3. **Category discovery.** In Cursor, I had AI read all 172 narratives and propose root-cause categories. I then edited the list down to 8: merging rare ones into "Other," tightening easily confused pairs, and shortening the names.
4. **Labeling with two models.** Each complaint was labeled with a root cause and a 1–5 severity score by two models:
   - Claude
   - Llama 3.1 8B, running free on my own computer through Ollama, using a Python script (`scripts/classify_complaints.py`) built with Cursor
5. **Human review.** The two models agreed on 124 of 172 complaints (72%). I read all 48 disagreements and chose the final label for each one.
6. **Power BI report.** I joined the final labels to the CFPB fields on Complaint ID and built the report.

## Model accuracy (vs. my final labels)

| Model | Correct | Accuracy |
|---|---|---|
| Claude | 150 / 172 | 87% |
| Llama 3.1 8B (local, Ollama) | 130 / 172 | 76% |

The local model almost never used "Other" and rated 129 of 172 complaints as severity 4. Because its severity scores barely varied, the report uses Claude's severity scores.

## Root-cause categories

| Category | Use when… |
|---|---|
| Account frozen or closed | Company froze, closed, or blocked the account, or held the balance |
| Unauthorized transaction | Charge, withdrawal, or account the consumer did not make |
| Money not posted | Deposit, transfer, or payment held, lost, or misapplied by the company |
| Fee or offer mismatch | Fees, interest, or rewards didn't match what was promised |
| Scam payment | Consumer sent money themselves after being deceived |
| Dispute denied | Company denied or stalled a dispute or claim |
| Debt or credit not updated | Report, collection, or title still wrong after paid or settled |
| Other | Anything else |

"Dispute denied" started as "Merchant dispute denied." I broadened it after the hand review showed denied fraud and scam claims fit the same pattern.

## Limitations

- **One month, one state.** 172 narratives is a small sample, and some company percentages rest on only 3–12 complaints.
- **Opt-in narratives.** Only consumers who agreed to publish their story have a narrative, so this isn't a random sample of all complaints.
- **Company filter.** Credit bureaus and debt collectors are left out on purpose, since their complaints are mostly form letters.
- **One reviewer.** I set the final labels myself. A second reviewer would help check consistency.

## Repository contents

| Folder | Contents |
|---|---|
| `data/` | Filtered CFPB complaints and final labels |
| `scripts/` | Python labeling script (local Ollama model) |
| `docs/` | Root-cause category definitions |
| `report/` | Power BI file (.pbix) and PDF export |
| `images/` | Report screenshots |

## Tools

Power BI · Power Query · DAX · Python · Cursor · Claude · Ollama (Llama 3.1 8B)

Data: [CFPB Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/)
```
