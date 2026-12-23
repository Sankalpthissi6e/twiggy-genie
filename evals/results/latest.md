| Measure | Result |
|---|---|
| Task success | 5 of 5 |
| - of which the food is not in the dataset | 1 of 1 |
| Constraint violations | 0 |
| Average tool calls per task | 6.2 |
| Time per AI answer, median | 2.8 s |
| Time per AI answer, slowest 5% | 12.7 s |
| Cost per task (at list price) | $0.00204 |
| Tokens per task | 6318 |
| Not scored: AI service failed | 0 |

Run on 23 Dec 2026, 22:38, commit 3996325, against https://twiggy-genie-m32z.onrender.com. Models used: gemini-3.1-flash-lite, openai/gpt-oss-120b.

Some requests ask for food that is not in the dataset. They pass if Genie says so or offers another dish within every limit: 5 (no Paneer Biryani in Pune); 6 (no restaurant called Spice House 7); 15 (no Chicken Biryani in Delhi); 20 (no dessert up to 150 in Mumbai); 29 (no Chicken Biryani in Pune); 34 (no dessert up to 150 in Hyderabad).
