"""Draw an achievements card: GitHub milestones ranked from C to S, with a progress bar to the next rank.

Based on the achievements plugin of lowlighter/metrics (https://github.com/lowlighter/metrics).
MIT License, Copyright (c) 2020-present lowlighter.
Only the achievements that the public GitHub API can answer with the built-in workflow token are kept.
The rank colors come from this profile. The script uses only the Python standard library.

Usage: GITHUB_TOKEN=... python achievements.py <username> <output.svg>
"""

import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timezone

from achievement_icons import ICONS
from isocalendar import BACKGROUND, BORDER, MUTED, TEXT, glow_filter

WIDTH = 1000
COLUMNS = 4
TILE_WIDTH = 226
TILE_HEIGHT = 104
GAP = 12
TOP = 96
PADDING = 30

# Rank colors (primary, secondary), from the profile palette.
RANK_COLORS = {
	"S": ("#F85D7F", "#FF9DB3"),
	"A": ("#F8D866", "#B59A3E"),
	"B": ("#A970E8", "#7F3FBF"),
	"C": ("#C9A8FF", "#6E5A99"),
}
RANK_ORDER = {"S": 4, "A": 3, "B": 2, "C": 1, "X": 0}
PREFIX = {"S": "Master ", "A": "Super ", "B": "Great "}
NEXT_RANK = {"C": "B", "B": "A", "A": "S"}

TROPHY = "M3.217 6.962A3.75 3.75 0 0 1 0 3.25v-.5C0 1.784.784 1 1.75 1h1.356c.228-.585.796-1 1.462-1h6.864c.647 0 1.227.392 1.462 1h1.356c.966 0 1.75.784 1.75 1.75v.5a3.75 3.75 0 0 1-3.217 3.712 5.014 5.014 0 0 1-2.771 3.117l.144 1.446c.005.05.03.12.114.204.086.087.217.17.373.227.283.103.618.27.89.568.285.312.46.72.46 1.226v.75h.75a.75.75 0 0 1 0 1.5H2.75a.75.75 0 0 1 0-1.5h.75v-.75c0-.506.175-.914.46-1.226.272-.298.607-.465.89-.568.156-.057.287-.14.373-.227.084-.084.109-.153.114-.204l.144-1.446a5.015 5.015 0 0 1-2.771-3.117ZM4.5 1.568V5.5a3.5 3.5 0 1 0 7 0V1.568a.069.069 0 0 0-.068-.068H4.568a.069.069 0 0 0-.068.068Zm2.957 8.902-.12 1.204c-.093.925-.858 1.47-1.467 1.691a.766.766 0 0 0-.3.176c-.037.04-.07.093-.07.21v.75h5v-.75c0-.117-.033-.17-.07-.21a.766.766 0 0 0-.3-.176c-.609-.221-1.374-.766-1.467-1.69l-.12-1.204a5.064 5.064 0 0 1-1.086 0ZM13 2.5v2.872a2.25 2.25 0 0 0 1.5-2.122v-.5a.25.25 0 0 0-.25-.25H13Zm-10 0h-1.25a.25.25 0 0 0-.25.25v.5c0 .975.627 1.805 1.5 2.122Z"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    repositories(privacy: PUBLIC, ownerAffiliations: OWNER) { totalCount }
    forks: repositories(privacy: PUBLIC, isFork: true) { totalCount }
    owned: repositories(first: 100, privacy: PUBLIC, ownerAffiliations: OWNER, isFork: false) {
      nodes { forkCount stargazerCount languages(first: 20) { nodes { name } } }
    }
    pullRequests { totalCount }
    contributionsCollection { pullRequestReviewContributions { totalCount } }
    projectsV2 { totalCount }
    organizations { totalCount }
    starredRepositories { totalCount }
    followers { totalCount }
    following { totalCount }
    repositoryDiscussions { totalCount }
    repositoryDiscussionComments { totalCount }
    answers: repositoryDiscussionComments(onlyAnswers: true) { totalCount }
  }
}
"""


def main():
	username, output_path = sys.argv[1], sys.argv[2]
	user = fetch_user(username)
	unlocked = [achievement for achievement in achievements(user) if achievement["rank"] != "X"]
	unlocked.sort(key=lambda item: RANK_ORDER[item["rank"]] + item["progress"] * 0.99, reverse=True)
	with open(output_path, "w") as file:
		file.write(render_svg(unlocked))


def fetch_user(username):
	"""Load the user. The workflow token cannot read some fields (gists, for example).
	GitHub then still answers with the other fields, and those achievements are left out."""
	request = urllib.request.Request(
		"https://api.github.com/graphql",
		data=json.dumps({"query": QUERY, "variables": {"login": username}}).encode(),
		headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"},
	)
	with urllib.request.urlopen(request) as response:
		result = json.load(response)
	for error in result.get("errors", []):
		print(f"Skipped {'.'.join(map(str, error.get('path', [])))}: {error['message']}")
	if not (result.get("data") or {}).get("user"):
		raise RuntimeError(result.get("errors"))
	user = result["data"]["user"]
	# The workflow token cannot read gists through GraphQL, but the public profile has the count.
	profile = urllib.request.Request(f"https://api.github.com/users/{username}", headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"})
	with urllib.request.urlopen(profile) as response:
		user["gists"] = {"totalCount": json.load(response)["public_gists"]}
	return user


def total(user, field):
	"""The totalCount of a field, or None when the token cannot read it."""
	value = user.get(field)
	return value["totalCount"] if value else None


def achievements(user):
	"""The same achievements, texts and rank limits as the original plugin."""
	owned = (user.get("owned") or {}).get("nodes") or []
	languages = {language["name"] for repository in owned for language in repository["languages"]["nodes"]}
	created = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
	years = (datetime.now(timezone.utc) - created).days / 365.25

	def count(value, singular, plural=None):
		return f"{value} {singular if value == 1 else plural or singular + 's'}"

	values = [
		("Developer", total(user, "repositories"), "Published {}", ("public repository", "public repositories"), [1, 20, 50, 100, 250]),
		("Forker", total(user, "forks"), "Forked {}", ("public repository", "public repositories"), [1, 5, 10, 20, 50]),
		("Contributor", total(user, "pullRequests"), "Opened {}", ("pull request", None), [1, 200, 500, 1000, 2500]),
		("Manager", total(user, "projectsV2"), "Created {}", ("user project", None), [1, 2, 3, 4, 5]),
		("Reviewer", total(user.get("contributionsCollection") or {}, "pullRequestReviewContributions"), "Reviewed {}", ("pull request", None), [1, 200, 500, 1000, 2500]),
		("Gister", total(user, "gists"), "Published {}", ("gist", None), [1, 20, 50, 100, 250]),
		("Worker", total(user, "organizations"), "Joined {}", ("organization", None), [1, 2, 4, 8, 10]),
		("Stargazer", total(user, "starredRepositories"), "Starred {}", ("repository", "repositories"), [1, 200, 500, 1000, 2500]),
		("Follower", total(user, "following"), "Following {}", ("user", None), [1, 200, 500, 1000, 2500]),
		("Influencer", total(user, "followers"), "Followed by {}", ("user", None), [1, 200, 500, 1000, 2500]),
		("Maintainer", max((repository["stargazerCount"] for repository in owned), default=0), "Maintaining a repository with {}", ("star", None), [1, 1000, 5000, 10000, 25000]),
		("Inspirer", max((repository["forkCount"] for repository in owned), default=0), "Created a repository forked {}", ("time", None), [1, 100, 500, 1000, 2500]),
		("Polyglot", len(languages), "Using {}", ("programming language", None), [1, 4, 8, 16, 32]),
		("Member", years, "Registered {} ago", ("year", None), [1, 3, 5, 10, 15]),
		("Chatter", discussions(user), "Took part in discussions {}", ("time", None), [1, 200, 500, 1000, 2500]),
		("Helper", total(user, "answers"), "Answered and solved {}", ("discussion", None), [1, 20, 50, 100, 250]),
	]
	result = []
	for title, value, template, (singular, plural), limits in values:
		if value is None:
			continue
		shown = math.floor(value)
		result.append({"title": title, "text": template.format(count(shown, singular, plural)), "value": value, **rank(value, limits)})
	return result


def discussions(user):
	started = total(user, "repositoryDiscussions")
	comments = total(user, "repositoryDiscussionComments")
	return None if started is None or comments is None else started + comments


def rank(value, limits):
	"""The rank of a value, and how far it is toward the next rank, from 0 to 1."""
	c, b, a, s, master = limits
	if value >= s:
		return {"rank": "S", "progress": min(1, (value - s) / (master - s)), "next": master}
	if value >= a:
		return {"rank": "A", "progress": (value - a) / (s - a), "next": s}
	if value >= b:
		return {"rank": "B", "progress": (value - b) / (a - b), "next": a}
	if value >= c:
		return {"rank": "C", "progress": (value - c) / (b - c), "next": b}
	return {"rank": "X", "progress": value / c, "next": c}


# ---------------------------------------------------------------- Drawing


def render_svg(unlocked):
	rows = max(1, math.ceil(len(unlocked) / COLUMNS))
	height = TOP + rows * TILE_HEIGHT + (rows - 1) * GAP + PADDING
	parts = [
		f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" font-family="Segoe UI, Ubuntu, sans-serif">',
		"<style>@keyframes glow { 0%, 100% { opacity: 0.75; } 50% { opacity: 1; } } .badge { animation: glow 3s ease-in-out infinite; }</style>",
		glow_filter(),
		f'<rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="10" fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="2"/>',
		f'<g transform="translate(40 34) scale(1.4)" fill="#F8D866"><path d="{TROPHY}"/></g>',
		f'<text x="72" y="52" fill="{TEXT}" font-size="24" font-weight="600">Achievements</text>',
		f'<text x="72" y="74" fill="{MUTED}" font-size="13">{len(unlocked)} unlocked · ranked from C to S</text>',
		*legend(),
	]
	for index, achievement in enumerate(unlocked):
		column, row = index % COLUMNS, index // COLUMNS
		parts += tile(achievement, PADDING + column * (TILE_WIDTH + GAP), TOP + row * (TILE_HEIGHT + GAP), index)
	parts.append("</svg>")
	return "\n".join(parts)


def legend():
	parts = []
	x = WIDTH - 40
	for letter in ["C", "B", "A", "S"]:
		parts.append(f'<text x="{x}" y="60" fill="{RANK_COLORS[letter][0]}" font-size="15" font-weight="700" text-anchor="end">{letter}</text>')
		x -= 26
	return parts


def tile(achievement, x, y, index):
	letter = achievement["rank"]
	primary, secondary = RANK_COLORS[letter]
	icon = ICONS[achievement["title"]].replace("#primary", primary).replace("#secondary", secondary)
	name = PREFIX.get(letter, "") + achievement["title"]
	bar_width = TILE_WIDTH - 86
	filled = max(4, bar_width * achievement["progress"])
	next_rank = NEXT_RANK.get(letter)
	progress_label = f"{round(achievement['progress'] * 100)}% to {next_rank}" if next_rank else "Top rank"
	return [
		f'<rect x="{x}" y="{y}" width="{TILE_WIDTH}" height="{TILE_HEIGHT}" rx="8" fill="#161B22" stroke="{secondary}" stroke-opacity="0.35"/>',
		f'<g class="badge" style="animation-delay:{-(index * 0.37) % 3:.2f}s" filter="url(#glow)" transform="translate({x + 10} {y + 22})">{icon}</g>',
		f'<text x="{x + 76}" y="{y + 26}" fill="{TEXT}" font-size="14" font-weight="600">{name}</text>',
		f'<text x="{x + TILE_WIDTH - 12}" y="{y + 26}" fill="{primary}" font-size="15" font-weight="700" text-anchor="end">{letter}</text>',
		*wrap(achievement["text"], x + 76, y + 46, 22),
		f'<rect x="{x + 76}" y="{y + 80}" width="{bar_width}" height="5" rx="2.5" fill="#21262D"/>',
		f'<rect x="{x + 76}" y="{y + 80}" width="{filled:.1f}" height="5" rx="2.5" fill="{primary}"/>',
		f'<text x="{x + 76}" y="{y + 97}" fill="{MUTED}" font-size="10">{progress_label}</text>',
	]


def wrap(text, x, y, limit):
	"""Split the text into at most two lines of about `limit` characters."""
	words = text.split()
	lines = [""]
	for word in words:
		if len(lines[-1]) + len(word) + 1 > limit and lines[-1] and len(lines) < 2:
			lines.append(word)
		else:
			lines[-1] = f"{lines[-1]} {word}".strip()
	return [f'<text x="{x}" y="{y + index * 14}" fill="{MUTED}" font-size="11.5">{line}</text>' for index, line in enumerate(lines)]


if __name__ == "__main__":
	main()
