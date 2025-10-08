"""Module entry point for ``python -m bot``."""

from .main import run_bot


def main() -> None:  # pragma: no cover - CLI convenience
    run_bot()


if __name__ == "__main__":  # pragma: no cover - CLI convenience
    main()
