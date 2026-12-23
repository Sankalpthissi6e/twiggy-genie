# Twiggy Genie

Order food by saying what you feel like eating. Genie finds a dish that is safe for you, shows a
preview, and orders only after your yes. Any AI assistant can use the same tools over MCP.

By Sankalp Mohan. Built for the "Twiggy Genie: order food from any AI assistant, over MCP" brief.

| | |
|---|---|
| Web app | https://twiggy-genie-navy-nine.vercel.app |
| Backend | https://twiggy-genie-m32z.onrender.com ([health check](https://twiggy-genie-m32z.onrender.com/health), [API docs](https://twiggy-genie-m32z.onrender.com/docs)) |
| MCP endpoint | `https://twiggy-genie-m32z.onrender.com/mcp` |
| How it works | [ARCHITECTURE.md](ARCHITECTURE.md), [decision log](docs/decisions.md), [PRD](prd.md) |

**The main idea: the AI suggests, the code decides.** Every safety rule runs on the server, so no
model, prompt or outside client can skip it.

## Try it

**Web app:** open the link and click **Try it without an account**, or use a test login:

| Email | Password | Profile |
|---|---|---|
| `veg@twiggy.example` | `twiggy-demo-2026` | Vegetarian, no peanut, Bengaluru |
| `nonveg@twiggy.example` | `twiggy-demo-2026` | Non-vegetarian, no shellfish, Mumbai |

Things to say: "something spicy under 300", "make it two", "swap it for something less spicy",
"kuch meetha under 200", "my usual".

## Get a test token for MCP

```bash
curl -X POST https://twiggy-genie-m32z.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

In PowerShell:

```powershell
$body = '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
(Invoke-RestMethod https://twiggy-genie-m32z.onrender.com/api/eval/token -Method Post -ContentType application/json -Body $body).token
```

Every call creates a new user. The token works for 24 hours.

**MCP Inspector:** run `npx @modelcontextprotocol/inspector`, add a Streamable HTTP server with the
MCP endpoint above, and set the header `Authorization` to `Bearer YOUR_TOKEN`.

**Cursor:** add this to `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-m32z.onrender.com/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`,
`track_order`, `cancel_order`. Their exact schemas are in
[contracts/mcp_tools.json](contracts/mcp_tools.json).

## Feature status

| Item | Status |
|---|---|
| M1 Signup, login, profile, one cart and order list per user | Done |
| M2 Search filters, ETA, menus, carts, order lifecycle, closed restaurants | Done |
| M3 MCP server: 8 typed tools, token per user, confirmation id | Done |
| M4 Genie: edits over several turns, one clarifying question, waits for yes | Done |
| M5 Guardrails in code: allergens, diet, ₹2,000, hidden instructions | Done |
| M6 Evals on all 40 sample intents | Done |
| G1 Streaming replies with a tool trace | Done |
| G2 Past orders ("my usual") | Done |
| G3 Live order tracking in the chat | Done |
| Bonus: voice in and out | Done, best in Chrome |
| Bonus: Hinglish | Done |
| Bonus: suggestions by time of day | Done |
| Bonus: group orders, weather | Not built |

## Eval results

All 40 sample intents, run on 24 Dec 2026 against the live server at commit `4c972b9`.

| Measure | Result |
|---|---|
| Task success | 39 of 39 scored |
| Constraint violations | 0 |
| Average tool calls per task | 6.8 |
| Time per AI answer | 3.8 s median, 7.8 s for the slowest 5% |
| Cost per task, at list price | $0.0021 |
| Not scored, because the free AI services were busy | 1 (intent 2) |

How to read these numbers honestly:

- **It is one run.** AI answers vary, so another run can score a little lower.
- **6 intents ask for food that the dataset does not have**, such as a restaurant called Spice House 7
  or a dessert up to ₹150 in Mumbai. They pass if Genie says so or offers another dish within every
  limit. The list is in the report, and `tests/test_evals.py` proves the food is missing.
- **In 18 of 40 intents** Genie first offered an alternative or asked a question, and our pretend user
  answered "You choose". Most of them ask for food that is unsafe for that user or not available.
- **Our scorer was too easy at first.** The first full run said 36 of 38. Reading the conversations
  showed two wrong passes, where Genie promised to add a dish and did not. By the stricter rule that
  run was 34 of 38. The fix is in the [decision log](docs/decisions.md).
- **Most answers in this run came from the backup model** (Gemini 3.1 Flash-Lite), because the free
  limit of the first one (gpt-oss-120b on Groq) was used up.

Full report: [evals/results/latest.md](evals/results/latest.md). Every conversation:
[evals/results/latest.json](evals/results/latest.json).

```bash
python -m evals.run --site https://twiggy-genie-m32z.onrender.com --pause 75
```

## Run it yourself

You need Python 3.13, Node 22 and a Postgres database. The commands are for Windows PowerShell. On Mac
or Linux, use `venv/bin/python` instead of `.\venv\Scripts\python.exe`.

```powershell
git clone https://github.com/Sankalpthissi6e/twiggy-genie.git
cd twiggy-genie
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # then fill in DATABASE_URL and the AI keys

.\venv\Scripts\python.exe -m backend.db.migrate
.\venv\Scripts\python.exe -m backend.db.seed
.\venv\Scripts\python.exe -m uvicorn backend.main:app
```

In a second window:

```powershell
cd web
npm.cmd install
npm.cmd run dev                  # opens on http://localhost:5173
```

| Setting | Where | Meaning |
|---|---|---|
| `DATABASE_URL` | Backend | Postgres address |
| `GROQ_API_KEY`, `GEMINI_API_KEY` | Backend | At least one is needed for Genie |
| `WEB_ORIGIN` | Backend | Address of the web app, so the browser may call the backend |
| `VITE_API_URL` | Web app | Address of the backend |

**Checks**

```powershell
.\venv\Scripts\python.exe -m pytest -q                             # 140 tests, no AI needed
.\venv\Scripts\python.exe scripts\check_live.py https://ADDRESS    # places a real test order
.\venv\Scripts\python.exe -m scripts.check_models                  # do the AI keys work?
.\venv\Scripts\python.exe -m scripts.chat                          # chat in the terminal
```

The tests use the database in `.env` and delete the users they create.

## Assumptions

- Delivery time = cooking time of the slowest dish + straight-line distance at 20 km/h.
- We know the user's city but not the exact spot, so distance starts at the middle of the city's
  restaurants.
- A restaurant is closed when the dataset says `is_open: false`. Its opening hours are only shown.
- One cart holds dishes from one restaurant. There are no delivery fees or taxes in the dataset.
- A total over the user's budget needs a second yes, in the same way as a total above ₹2,000.
- A whole delivery takes 3 minutes in the demo.

## Known limits

- The server cannot prove that a person said yes inside an outside AI client. It can prove that a
  preview of exactly this cart was made. In Genie, code waits for the yes.
- Chats live in the server's memory, so a restart forgets them. Carts and orders are safe in Postgres.
- When both AI services are at their limits, Genie asks the user to try again in a minute.
- The allergy check uses the dataset's tags and a list of words in dish names. It is a demo, not
  medical advice.

## AI usage log

I used AI heavily, as the brief allows.

| What | How AI was used |
|---|---|
| Planning | Claude wrote the PRD with me from the brief |
| Code and tests | Claude wrote most of the backend, agent, web app and tests. I ran them, set up the services and reported what went wrong |
| Debugging | Claude read the eval conversations and timings. Together we found the slow database region, the missed question and the false "Added." |
| Documents | Claude drafted this README and ARCHITECTURE.md, and I checked them |
| Inside the product | Genie uses gpt-oss-120b (Groq), with Gemini as the backup |
