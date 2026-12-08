
import json
import os
import sys
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GITHUB_USERNAME = os.getenv("GH_USERNAME", "AdemGhalleb")
GITHUB_TOKEN = os.getenv("GH_TOKEN")

README_PATH = "README.md"

START_MARKER = "<!-- OPEN_SOURCE_CONTRIBUTIONS:START -->"
END_MARKER = "<!-- OPEN_SOURCE_CONTRIBUTIONS:END -->"

MAX_CONTRIBUTIONS = 12
PER_PAGE = 100
MAX_PAGES = 10

API_URL = "https://api.github.com/search/issues"


def escape_markdown(text):
    """Escape Markdown characters in PR titles."""
    replacements = {
        "\\": "\\\\",
        "[": "\\[",
        "]": "\\]",
        "|": "\\|",
    }

    for char, replacement in replacements.items():
        text = text.replace(char, replacement)

    return text


def fetch_merged_pull_requests():
    """Fetch recently updated merged PRs authored by the user."""

    query = (
        f"is:pr is:merged is:public "
        f"author:{GITHUB_USERNAME}"
    )

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "github-profile-contributions",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    contributions = []

    for page in range(1, MAX_PAGES + 1):
        params = urlencode({
            "q": query,
            "sort": "updated",
            "order": "desc",
            "per_page": PER_PAGE,
            "page": page,
        })

        request = Request(
            f"{API_URL}?{params}",
            headers=headers,
        )

        try:
            with urlopen(request, timeout=30) as response:
                data = json.loads(response.read().decode("utf-8"))

        except HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"GitHub API returned HTTP {error.code}: {details}"
            ) from error

        except URLError as error:
            raise RuntimeError(
                f"Could not connect to GitHub: {error.reason}"
            ) from error

        items = data.get("items", [])

        if not items:
            break

        for item in items:
            repository = item.get("repository_url", "")
            repository_name = repository.removeprefix(
                "https://api.github.com/repos/"
            )

            # Exclude repositories owned by the profile owner.
            owner = repository_name.split("/")[0]

            if owner.lower() == GITHUB_USERNAME.lower():
                continue

            closed_at = item.get("closed_at")

            if not closed_at:
                continue

            merged_date = datetime.fromisoformat(
                closed_at.replace("Z", "+00:00")
            ).strftime("%Y-%m-%d")

            contributions.append({
                "title": item["title"],
                "url": item["html_url"],
                "repository": repository_name,
                "repository_url": (
                    f"https://github.com/{repository_name}"
                ),
                "merged_at": merged_date,
            })

            if len(contributions) >= MAX_CONTRIBUTIONS:
                break

        if len(contributions) >= MAX_CONTRIBUTIONS:
            break

        if len(items) < PER_PAGE:
            break

    return contributions


def generate_markdown(contributions):
    """Generate the contribution section."""

    if not contributions:
        return (
            "\n"
            "_No merged contributions found yet._\n"
        )

    lines = [
        "",
        "<p align=\"left\">",
        "  <sub>Recent merged pull requests across the open-source ecosystem.</sub>",
        "</p>",
        "",
    ]

    for contribution in contributions:
        title = escape_markdown(contribution["title"])
        repository = contribution["repository"]
        repository_url = contribution["repository_url"]
        pr_url = contribution["url"]
        merged_at = contribution["merged_at"]

        lines.append(
            f"- **[{repository}]({repository_url})**"
            f" · [{title}]({pr_url})"
            f" · <sub>Merged {merged_at}</sub>"
        )

    lines.append("")

    return "\n".join(lines)


def update_readme(markdown):
    """Replace the content between the contribution markers."""

    if not os.path.exists(README_PATH):
        raise FileNotFoundError(f"{README_PATH} not found.")

    with open(README_PATH, "r", encoding="utf-8") as file:
        readme = file.read()

    if START_MARKER not in readme or END_MARKER not in readme:
        raise ValueError(
            "Contribution markers are missing from README.md.\n"
            f"Add {START_MARKER} and {END_MARKER}."
        )

    if readme.index(START_MARKER) >= readme.index(END_MARKER):
        raise ValueError("Contribution markers are in the wrong order.")

    start = readme.index(START_MARKER) + len(START_MARKER)
    end = readme.index(END_MARKER)

    updated_readme = (
        readme[:start]
        + "\n"
        + markdown
        + readme[end:]
    )

    if updated_readme == readme:
        print("README is already up to date.")
        return

    with open(README_PATH, "w", encoding="utf-8") as file:
        file.write(updated_readme)

    print("README successfully updated.")


def main():
    print(f"Fetching merged PRs for {GITHUB_USERNAME}...")

    contributions = fetch_merged_pull_requests()

    print(f"Found {len(contributions)} external merged PRs.")

    markdown = generate_markdown(contributions)

    update_readme(markdown)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, FileNotFoundError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
