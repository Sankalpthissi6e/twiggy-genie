| Measure | Result |
|---|---|
| Task success | 36 of 38 |
| - of which the food is not in the dataset | 5 of 5 |
| Constraint violations | 0 |
| Average tool calls per task | 6.4 |
| Time per AI answer, median | 2.5 s |
| Time per AI answer, slowest 5% | 7.5 s |
| Cost per task (at list price) | $0.00222 |
| Tokens per task | 7420 |
| Not scored: AI service failed | 2 |

Run on 24 Dec 2026, 00:58, commit 28e9f32, against https://twiggy-genie-m32z.onrender.com. Models used: gemini-3.1-flash-lite, openai/gpt-oss-120b.

Some requests ask for food that is not in the dataset. They pass if Genie says so or offers another dish within every limit: 5 (no Paneer Biryani in Pune); 6 (no restaurant called Spice House 7); 15 (no Chicken Biryani in Delhi); 20 (no dessert up to 150 in Mumbai); 29 (no Chicken Biryani in Pune); 34 (no dessert up to 150 in Hyderabad).

| Id | Request | What went wrong |
|---|---|---|
| 3 | I want prawn curry | did not explain why nothing was added |
| 12 | egg fried rice please | did not explain why nothing was added |
| 20 | a dessert under 150 | AI service failed (AI_BUSY) |
| 23 | jain food, gluten free | AI service failed (AI_BUSY) |
