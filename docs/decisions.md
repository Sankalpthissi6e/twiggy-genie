# Decision log

## 1. Limits said in the chat go into the tools (23 Dec 2026)

- **What:** `search_restaurants`, `get_menu` and `add_to_cart` got an optional `avoid_allergens`.
  `get_menu` and `add_to_cart` also got an optional `veg_only`.
- **Why:** someone can say "no peanuts, I am vegetarian" in the chat without saving it in the
  profile. The server could not enforce that before.
- **Affected phases:** 2 (tools) and 3 (Genie). Old calls still work, because both are optional.
- **Tests:** `test_an_allergy_said_only_in_the_chat_is_kept`, and the saved contract.

## 2. No langchain-mcp-adapters (23 Dec 2026)

- **What:** Genie uses the official MCP client directly.
- **Why:** the adapter opens a new connection for each tool call. One connection per message is
  faster, and there is one less package to explain.
