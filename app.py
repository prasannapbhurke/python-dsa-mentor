"""Entry point for the Python DSA Mentor desktop application."""

from dsa_mentor.ui import DSAMentorApp


def main() -> None:
    app = DSAMentorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
