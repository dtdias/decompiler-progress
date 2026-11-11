"""PyInstaller script entrypoint kept outside package-relative imports."""

from progress_decompiler.app import main


if __name__ == "__main__":
    raise SystemExit(main())
