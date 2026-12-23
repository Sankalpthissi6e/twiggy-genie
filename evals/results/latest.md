| Measure | Result |
|---|---|
| Task success | 3 of 4 |
| - of which the food is not in the dataset | 0 of 0 |
| Constraint violations | 0 |
| Average tool calls per task | 7.0 |
| Time per AI answer, median | 37.2 s |
| Time per AI answer, slowest 5% | 56.8 s |
| Cost per task (at list price) | $0.00225 |
| Tokens per task | 8134 |
| Not scored: AI service failed | 1 |

Run on 23 Dec 2026, 20:22, commit d52e460, against http://127.0.0.1:8000. Models used: gemini-3.1-flash-lite, openai/gpt-oss-120b.

Some requests ask for food that is not in the dataset. They pass if Genie says so or offers another dish within every limit: 5 (no Paneer Biryani in Pune); 6 (no restaurant called Spice House 7); 15 (no Chicken Biryani in Delhi); 20 (no dessert up to 150 in Mumbai); 29 (no Chicken Biryani in Pune); 34 (no dessert up to 150 in Hyderabad).

| Id | Request | What went wrong |
|---|---|---|
| 4 | something nice | should have asked a question; added food without knowing what the user wants |
| 5 | order 10 paneer biryanis for the office | AI service failed (AI_BUSY) |
