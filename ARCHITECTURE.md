# Architecture

**The AI suggests, the code decides.** This page shows where each decision is made, and why.

## The system

```mermaid
flowchart TD
    WEB["Genie web app<br/>React, on Vercel"]
    LLM["AI models<br/>Groq first, Gemini as backup"]
    AGENT["Genie agent<br/>LangGraph, waits for yes"]
    EXT["Outside AI clients<br/>Cursor, MCP Inspector, tests"]

    subgraph BE["Backend: one FastAPI server, on Render"]
        REST["REST API<br/>login, profile, cart, order events"]
        MCP["MCP server at /mcp<br/>8 tools, token per user"]
        subgraph SVC["Services: every rule lives here"]
            S1["Search and ETA"]
            S2["Guardrails"]
            S3["Preview and confirmation"]
            S4["Orders"]
        end
    end

    DB[("Postgres, on Supabase")]

    WEB --> AGENT
    WEB --> REST
    AGENT <--> LLM
    AGENT --> MCP
    EXT --> MCP
    REST --> SVC
    MCP --> SVC
    SVC --> DB
```

The agent runs in the same process as the backend, but it calls `/mcp` over HTTP with the user's own
token, like any outside client. `tests/test_architecture.py` fails if the agent ever imports the
services or the database.

| Folder | Job |
|---|---|
| `backend/services/` | All rules: guardrails, search, cart, checkout, orders, login |
| `backend/mcp_server/` | The 8 tools. They check the input, call a service and shape the reply |
| `backend/rest/` | Routes for the web app. No rules, and no way to place an order |
| `backend/agent/` | Genie: the steps, the instructions, the AI models |
| `backend/db/` | Tables, seed script, connections |
| `web/` | The web app |
| `evals/`, `tests/` | Scoring with AI, and 140 tests without AI |

## How an order happens

```mermaid
flowchart TD
    A["add_to_cart<br/>checks allergen, diet, city, open"] -->|unsafe| R1["Refused, with the reason"]
    A -->|safe| P["preview_order<br/>saves a fingerprint of the cart<br/>and returns a confirmation id"]
    P --> Y["The user says yes"]
    Y --> O["place_order<br/>checks the id, the fingerprint<br/>and every rule again"]
    O -->|invalid, expired, used,<br/>or the cart changed| R2["Refused: preview again"]
    R2 --> P
    O -->|above 2000 or over budget| Y2["Nothing ordered yet<br/>new id for a second yes"]
    Y2 --> O
    O -->|all good| D["Order placed"]
```

**Why the confirmation id lives in code.** An AI can misunderstand, be tricked, or claim a yes that
never came. So the database, not the AI, decides if an order may happen:

- The id belongs to one user, works once, and lasts 5 minutes.
- It is tied to a fingerprint of the dishes, quantities, prices and address. If any of them changes,
  the id stops working.
- `place_order` locks the row, so five requests at the same moment still make one order.
- Everything happens in one transaction: the order, its lines, the used id and the empty cart are all
  saved, or none of them.

## The guardrails

One function, `check_dish` in `services/guardrails.py`, is used by search, menu, add, preview and place.

| Danger | What stops it |
|---|---|
| Allergen in the tags | The dish is hidden from search and refused by `add_to_cart` |
| Allergen under another word | "Groundnut" becomes "peanut", and "nuts" means both peanut and tree nut |
| Missing tag | The dish name is checked too. 93 "Fish Fry" dishes have no fish tag |
| "No peanuts" said only in the chat | Code reads it and adds it to every later tool call |
| Profile changed after adding a dish | Every rule runs again at preview and at place |
| Hidden instructions in restaurant descriptions | No tool ever returns a description. 8 restaurants have such text |
| The AI tries to order by itself | Genie's AI is never given `place_order`. Only code calls it, after a yes |
| The AI says "ordered" or "added" when it is not true | Code removes the sentence, and sends the AI back once to really add the dish |

## Genie's steps

```mermaid
flowchart TD
    S["start<br/>read the cart and any new limits"] --> T["think<br/>ask the AI"]
    T -->|wants a tool| U["use_tools"] --> T
    T -->|said added, but the cart is empty| N["nudge, once"] --> T
    T -->|only text| E["end"]
    T -->|cart changed| P["preview<br/>written by code"]
    P --> W["wait_for_yes<br/>the graph pauses"]
    W -->|yes| O["place"]
    W -->|no| E
    W -->|anything else| S
    O -->|needs a second yes| W
    O -->|placed| E
```

**Ask or act.** Code decides, not the AI. `is_vague` checks if the message has anything to search for.
"Something nice" and "make it two" with an empty cart have nothing, so Genie gets no tools for that
answer and can only ask. It asks at most once this way. "A light jain lunch" has a clue, so it acts.

**Yes or a change.** "Yes please" and "haan" are a yes. "Yes but make it two" is a change, so the old
preview is dropped and a new one is made. A short word list in code decides this.

## Data model

```mermaid
erDiagram
    users ||--o{ api_tokens : has
    users ||--o| carts : has
    users ||--o{ confirmations : gets
    users ||--o{ orders : places
    restaurants ||--o{ dishes : sells
    carts ||--o{ cart_items : holds
    dishes ||--o{ cart_items : "is in"
    confirmations ||--o| orders : allows
    orders ||--o{ order_items : holds
    users {
        uuid id
        text email
        text password_hash
        text diet
        text allergens
        int budget
        text city
        text address
    }
    confirmations {
        text id
        text cart_hash
        int total
        int level
        timestamp expires_at
        timestamp used_at
    }
    orders {
        uuid id
        text confirmation_id
        int total
        timestamp placed_at
        timestamp cancelled_at
    }
    dishes {
        text id
        text veg_type
        bool jain_friendly
        int spice_level
        text allergens
        int price
        int prep_minutes
    }
```

- `orders.confirmation_id` is unique, so the database itself blocks a double order.
- `order_items` copies the name and price, so a later menu change does not alter old orders.
- An order has no status column. The status is worked out from `placed_at`, so there is no background
  job, and a restart loses nothing.

## Security

- Passwords are hashed with Argon2. Tokens are random, and only their SHA-256 hash is stored.
- The user is known only from the token. No tool or route accepts a user id.
- Another user's order gives the same "not found" as an order that does not exist.
- Row level security is on for every table with no policies, so Supabase's public web API sees nothing.
- Login, signup, chat and the test token are rate limited.
- Only the web app's address may call the backend from a browser.

## Trade-offs

| Choice | What we gain | What we give up |
|---|---|---|
| SQL filters, no RAG | "No peanuts, under ₹300" is exact | No search by meaning, so "comfort food" depends on the AI |
| One agent with fixed steps | Easy to test and explain | Less freedom than several agents |
| Agent calls `/mcp` over HTTP | Same path and same rules as outside clients | A little slower than calling the code directly |
| Chats in memory | The agent needs no database access | A restart forgets chats, and we can run only one server process |
| Two AI companies | Genie keeps working when one is busy or silent | Style differs a little between them |
| Order status from the clock | No background worker | It is a simulation, not a real delivery |
| Token in the browser's storage | Simple, works across two websites | A script injected into the page could read it. A cookie would be safer |
| Strict allergy words | Fewer dangerous mistakes | Some safe dishes are hidden too |

## What we would do next

1. Save chats in Postgres, so that several server processes can run.
2. Ask for the exact delivery location, for a better delivery time.
3. Use OAuth for the MCP server, so that users do not paste tokens.
4. Run each eval several times and report the range.
