"""Command-line chat.

    python -m rag.ask "What are the Lakeland office hours?"   # one question
    python -m rag.ask                                          # interactive
    python -m rag.ask --show-sources "..."                     # also print retrieved chunks
"""
import sys

from rag.answer import answer


def run(question: str, show_sources: bool) -> None:
    result = answer(question)
    print(f"\n{result['answer']}\n")
    if show_sources:
        print("--- retrieved chunks ---")
        for c in result["sources"]:
            preview = c["content"][:120].replace("\n", " ")
            print(f"  p.{c['page']}  score={c['score']:.4f}  {preview}...")
        print()


def main() -> None:
    args = sys.argv[1:]
    show = "--show-sources" in args
    args = [a for a in args if a != "--show-sources"]

    if args:
        run(" ".join(args), show)
        return

    print("Ask about Florida Insurance Agency (empty line to quit).")
    while (q := input("> ").strip()):
        run(q, show)


if __name__ == "__main__":
    main()
