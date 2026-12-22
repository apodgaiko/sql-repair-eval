from .pilot import main

if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as exc:
        raise SystemExit(f"FileNotFoundError: {exc}") from None
