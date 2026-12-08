
import json
import os
import sys
from html import escape as escape_html
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GITHUB_USERNAME = os.getenv("GH_USERNAME", "AdemGhalleb")
GITHUB_TOKEN = os.getenv("GH_TOKEN")

README_PATH = "README.md"

START_MARKER = "<!-- OPEN_SOURCE_CONTRIBUTIONS:START -->"
END_MARKER = "<!-- OPEN_SOURCE_CONTRIBUTIONS:END -->"

PER_PAGE = 100
MAX_PAGES = 10

API_URL = "https://api.github.com/search/issues"


def fetch_pull_request_contributions(state):
    """Count public PRs authored by the user in organization repositories."""

    query = f"is:pr is:{state} is:public author:{GITHUB_USERNAME}"

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "github-profile-contributions",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    contributions = {}
    owner_types = {}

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

        if data.get("incomplete_results"):
            raise RuntimeError(
                "GitHub Search API returned incomplete results; "
                "organization totals cannot be calculated."
            )

        if data.get("total_count", 0) > PER_PAGE * MAX_PAGES:
            raise RuntimeError(
                "GitHub Search API returned more than 1,000 pull requests; "
                "a complete organization total cannot be calculated."
            )

        for item in items:
            repository = item.get("repository_url", "")
            repository_name = repository.removeprefix(
                "https://api.github.com/repos/"
            )

            if not repository_name:
                continue

            owner = repository_name.split("/")[0]
            if owner not in owner_types:
                account_request = Request(
                    f"https://api.github.com/users/{owner}",
                    headers=headers,
                )
                try:
                    with urlopen(account_request, timeout=30) as response:
                        account_data = json.loads(
                            response.read().decode("utf-8")
                        )
                except HTTPError as error:
                    details = error.read().decode("utf-8", errors="replace")
                    raise RuntimeError(
                        f"GitHub API returned HTTP {error.code}: {details}"
                    ) from error
                except URLError as error:
                    raise RuntimeError(
                        f"Could not connect to GitHub: {error.reason}"
                    ) from error

                owner_types[owner] = account_data.get("type")

            if owner_types[owner] != "Organization":
                continue

            contributions[owner] = contributions.get(owner, 0) + 1

        if len(items) < PER_PAGE:
            break

    return contributions


def fetch_contributions():
    """Get merged and open PR totals for organization-owned repositories."""

    merged = fetch_pull_request_contributions("merged")
    open_pull_requests = fetch_pull_request_contributions("open")

    organizations = set(merged) | set(open_pull_requests)
    return {
        organization: {
            "merged": merged.get(organization, 0),
            "open": open_pull_requests.get(organization, 0),
        }
        for organization in organizations
    }


def generate_markdown(contributions):
    """Generate organization contribution totals."""

    if not contributions:
        return (
            "\n"
            "_No contributions to organization-owned repositories found yet._\n"
        )

    lines = [
        "",
        "<p align=\"left\">",
        "  <sub>Open and merged pull-request contributions by organization.</sub>",
        "</p>",
        "",
    ]

    for organization, contribution_count in sorted(
        contributions.items(),
        key=lambda contribution: (
            -(contribution[1]["merged"] + contribution[1]["open"]),
            contribution[0].lower(),
        ),
    ):
        merged_count = contribution_count["merged"]
        open_count = contribution_count["open"]
        organization_url = f"https://github.com/{organization}"
        avatar_url = f"https://github.com/{organization}.png?size=96"
        lines.extend([
            "<table>",
            "  <tbody>",
            "    <tr>",
            "      <td width=\"96\" align=\"center\" valign=\"top\">",
            f"        <a href=\"{escape_html(organization_url, quote=True)}\">"
            f"<img src=\"{escape_html(avatar_url, quote=True)}\" "
            f"width=\"72\" height=\"72\" alt=\"{escape_html(organization)} organization avatar\" /></a>",
            "      </td>",
            "      <td valign=\"top\">",
            f"        <h4>{escape_html(organization)}</h4>",
            f"        <strong>{merged_count}</strong> merged "
            f"{'contribution' if merged_count == 1 else 'contributions'}",
            f"        <br /><strong>{open_count}</strong> open "
            f"{'pull request' if open_count == 1 else 'pull requests'}",
        ])

        lines.extend([
            "      </td>",
            "    </tr>",
            "  </tbody>",
            "</table>",
            "",
        ])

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
    print(f"Fetching open and merged PRs for {GITHUB_USERNAME}...")

    contributions = fetch_contributions()

    total_merged = sum(
        contribution["merged"] for contribution in contributions.values()
    )
    total_open = sum(
        contribution["open"] for contribution in contributions.values()
    )
    print(
        f"Found {total_merged} merged and {total_open} open PR contributions "
        f"across {len(contributions)} organizations."
    )

    markdown = generate_markdown(contributions)

    update_readme(markdown)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, FileNotFoundError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
