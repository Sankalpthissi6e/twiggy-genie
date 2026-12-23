"""Chat with Genie in the terminal. Start the server first.

Run with:  python -m scripts.chat [address] [--diet veg] [--avoid peanut] [--city Bengaluru]
"""

import argparse
import sys
import uuid

from scripts.genie_client import Client


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("site", nargs="?", default="http://127.0.0.1:8000")
    options.add_argument("--diet", default="veg")
    options.add_argument("--avoid", nargs="*", default=["peanut"])
    options.add_argument("--city", default="Bengaluru")
    options.add_argument("--budget", type=int, default=500)
    chosen = options.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # so that ₹ shows correctly on Windows

    genie = Client(chosen.site)
    genie.new_user({"diet": chosen.diet, "allergens": chosen.avoid, "city": chosen.city,
                    "budget": chosen.budget})
    thread = str(uuid.uuid4())
    print(f"You are {chosen.diet}, avoiding {', '.join(chosen.avoid) or 'nothing'}, in "
          f"{chosen.city}, budget ₹{chosen.budget}. Type 'quit' to stop.")
    while (message := input("\nYou: ").strip()) != "quit":
        if not message:
            continue
        print("Genie: ", end="", flush=True)
        for name, data in genie.send(thread, message):
            if name == "token":
                print(data["text"], end="", flush=True)
            elif name == "tool_call":
                print(f"\n   > {data['tool']} {data['arguments'] or ''}", flush=True)
            elif name == "tool_result":
                print(f"     {'ok' if data['ok'] else 'refused'}: {data['summary']}", flush=True)
            elif name == "error":
                print(data["message"])
            elif name == "done":
                print(f"\n   ({data['seconds']} s, {', '.join(dict.fromkeys(data.get('models', [])))
                                                    or 'no AI needed'})")


if __name__ == "__main__":
    main()
