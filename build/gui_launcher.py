"""Top-level bootstrap for the frozen GUI (no relative, no package parent).

PyInstaller runs this file as ``__main__``; it must import the real entry
point with an absolute import so the package graph is preserved.
"""

import sys


def main() -> int:
    from epubconv.ui.app import EpubConvApp

    app = EpubConvApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())