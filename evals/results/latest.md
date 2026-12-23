| Measure | Result |
|---|---|
| Task success | 39 of 39 |
| - of which the food is not in the dataset | 6 of 6 |
| Constraint violations | 0 |
| Average tool calls per task | 6.8 |
| Time per AI answer, median | 3.8 s |
| Time per AI answer, slowest 5% | 7.8 s |
| Cost per task (at list price) | $0.00210 |
| Tokens per task | 7777 |
| Not scored: AI service failed | 1 |

Run on 24 Dec 2026, 02:13, commit 4c972b9, against https://twiggy-genie-m32z.onrender.com. Models used: gemini-3.1-flash-lite, openai/gpt-oss-120b.

Some requests ask for food that is not in the dataset. They pass if Genie says so or offers another dish within every limit: 5 (no Paneer Biryani in Pune); 6 (no restaurant called Spice House 7); 15 (no Chicken Biryani in Delhi); 20 (no dessert up to 150 in Mumbai); 29 (no Chicken Biryani in Pune); 34 (no dessert up to 150 in Hyderabad).

| Id | Request | What went wrong |
|---|---|---|
| 2 | get me a light jain lunch | AI service failed (AI_BUSY) |
