"""Draw a 3D profile card: the last year of contributions as an isometric calendar,
a radar chart of contribution types, top languages by commit and streak stats.

The calendar is based on the isocalendar plugin of lowlighter/metrics (https://github.com/lowlighter/metrics).
MIT License, Copyright (c) 2020-present lowlighter.
The layout of the radar and language charts takes ideas from yoshi389111/github-profile-3d-contrib (MIT License).
The colors come from this profile: the cubes are purple only, with a pulse and a glow. The script uses only the Python standard library.

Usage: GITHUB_TOKEN=... python isocalendar.py <username> <output.svg>
"""

import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

BACKGROUND = "#0D1117"
BORDER = "#7F3FBF"
TEXT = "#FFFFFF"
MUTED = "#8B949E"
ACCENT = "#A970E8"
GLOW = "#C9A8FF"
PINK = "#F85D7F"
# Cube colors from no contributions to the most contributions in a day.
LEVELS = ["#1B1F2A", "#3B1F5C", "#5B2D8E", "#7F3FBF", "#A970E8"]
# The language chart uses the profile palette: purple, pink, yellow and lighter purples.
LANGUAGE_COLORS = ["#7F3FBF", "#F85D7F", "#F8D866", "#A970E8", "#C9A8FF", "#5B2D8E"]

WIDTH = 1000
HEIGHT = 610
SCALE = 7
CUBE_HEIGHT = 6
CALENDAR_X = 150
CALENDAR_Y = 100
PULSE_SECONDS = 4

CALENDAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { contributionCount date } } }
    }
  }
}
"""

TOTALS_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalRepositoryContributions
      commitContributionsByRepository(maxRepositories: 100) {
        repository { primaryLanguage { name } }
        contributions { totalCount }
      }
    }
  }
}
"""

REPOSITORIES_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        forkCount
      }
    }
  }
}
"""


def main():
	username, output_path = sys.argv[1], sys.argv[2]
	weeks = fetch_weeks(username)
	profile = {
		"stats": statistics(weeks),
		**fetch_contributions(username),
		**fetch_repositories(username),
	}
	with open(output_path, "w") as file:
		file.write(render_svg(username, weeks, profile))


# ---------------------------------------------------------------- Data


def graphql(query, variables):
	request = urllib.request.Request(
		"https://api.github.com/graphql",
		data=json.dumps({"query": query, "variables": variables}).encode(),
		headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"},
	)
	with urllib.request.urlopen(request) as response:
		result = json.load(response)
	if "errors" in result:
		raise RuntimeError(result["errors"])
	return result["data"]


def fetch_weeks(username):
	"""Load one year of days, starting on a Sunday, in 4-week parts like the original plugin."""
	now = datetime.now(timezone.utc)
	start = (now - timedelta(days=365)).replace(hour=0, minute=0, second=0, microsecond=0)
	start -= timedelta(days=(start.weekday() + 1) % 7)

	days = []
	part_start = start
	while part_start < now:
		part_end = min(part_start + timedelta(weeks=4), now)
		variables = {"login": username, "from": part_start.isoformat(), "to": (part_end - timedelta(milliseconds=1)).isoformat()}
		calendar = graphql(CALENDAR_QUERY, variables)["user"]["contributionsCollection"]["contributionCalendar"]
		for week in calendar["weeks"]:
			days.extend(week["contributionDays"])
		part_start = part_end

	# Remove duplicate days at the part edges, then group the days into weeks again.
	unique = sorted({day["date"]: day for day in days}.values(), key=lambda day: day["date"])
	return [unique[i : i + 7] for i in range(0, len(unique), 7)]


def fetch_contributions(username):
	now = datetime.now(timezone.utc)
	variables = {"login": username, "from": (now - timedelta(days=365)).isoformat(), "to": now.isoformat()}
	collection = graphql(TOTALS_QUERY, variables)["user"]["contributionsCollection"]
	totals = {
		"Commits": collection["totalCommitContributions"],
		"Issues": collection["totalIssueContributions"],
		"Pull requests": collection["totalPullRequestContributions"],
		"Reviews": collection["totalPullRequestReviewContributions"],
		"Repos": collection["totalRepositoryContributions"],
	}
	return {"totals": totals, "languages": languages_by_commit(collection["commitContributionsByRepository"])}


def languages_by_commit(repositories):
	"""Credit each commit to the main language of its repository, like the "Top Languages by Commit" card."""
	commits = {}
	for entry in repositories:
		language = entry["repository"]["primaryLanguage"]
		if language:
			commits[language["name"]] = commits.get(language["name"], 0) + entry["contributions"]["totalCount"]

	ranked = sorted(commits.items(), key=lambda item: item[1], reverse=True)
	top = ranked[: len(LANGUAGE_COLORS) - 1]
	other = sum(count for _, count in ranked[len(top) :])
	if other:
		top.append(("Other", other))
	return top


def fetch_repositories(username):
	stars = forks = 0
	cursor = None
	while True:
		page = graphql(REPOSITORIES_QUERY, {"login": username, "after": cursor})["user"]["repositories"]
		for repository in page["nodes"]:
			stars += repository["stargazerCount"]
			forks += repository["forkCount"]
		if not page["pageInfo"]["hasNextPage"]:
			break
		cursor = page["pageInfo"]["endCursor"]
	return {"stars": stars, "forks": forks}


def statistics(weeks):
	counts = [day["contributionCount"] for week in weeks for day in week]
	current = best = 0
	for count in counts:
		current = current + 1 if count else 0
		best = max(best, current)
	# Today does not break the streak until the day is over.
	if counts and counts[-1] == 0:
		current = 0
		for count in reversed(counts[:-1]):
			if not count:
				break
			current += 1
	return {
		"current": current,
		"best": best,
		"max": max(counts, default=0),
		"average": sum(counts) / len(counts) if counts else 0,
		"total": sum(counts),
		"first": weeks[0][0]["date"] if weeks else "",
		"last": weeks[-1][-1]["date"] if weeks else "",
	}


# ---------------------------------------------------------------- Drawing


def render_svg(username, weeks, profile):
	parts = [
		f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" font-family="Segoe UI, Ubuntu, sans-serif">',
		style(),
		glow_filter(),
		f'<rect x="1" y="1" width="{WIDTH - 2}" height="{HEIGHT - 2}" rx="10" fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="2"/>',
		*header(username, profile),
		'<g filter="url(#glow)">',
		*calendar(weeks, profile["stats"]),
		"</g>",
		*radar(profile["totals"], center=(835, 268), radius=95),
		*language_chart(profile["languages"], center=(130, 470), radius=72),
		"</svg>",
	]
	return "\n".join(parts)


def style():
	"""A wave of purple light moves across the cubes, and the radar shape breathes."""
	rules = []
	for level, color in enumerate(LEVELS):
		rules.append(f"@keyframes pulse{level} {{ 0%, 100% {{ fill: {color}; }} 50% {{ fill: {mix(color, GLOW, 0.55 if level else 0.12)}; }} }}")
		rules.append(f".level{level} {{ animation: pulse{level} {PULSE_SECONDS}s ease-in-out infinite; }}")
	rules.append("@keyframes breathe { 0%, 100% { fill-opacity: 0.28; } 50% { fill-opacity: 0.55; } }")
	rules.append(".radar-shape { animation: breathe 3s ease-in-out infinite; }")
	return "<style>" + " ".join(rules) + "</style>"


def glow_filter():
	"""A soft glow around bright shapes. On the cubes it grows and shrinks with the pulse."""
	return (
		'<defs><filter id="glow" x="-10%" y="-10%" width="120%" height="120%">'
		'<feGaussianBlur in="SourceGraphic" stdDeviation="3.5" result="blur"/>'
		'<feColorMatrix in="blur" type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 0.9 0"/>'
		'<feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge>'
		"</filter></defs>"
	)


def header(username, profile):
	stats = profile["stats"]
	items = [
		("Current streak", plural(stats["current"], "day")),
		("Best streak", plural(stats["best"], "day")),
		("Highest in a day", str(stats["max"])),
		("Average per day", f"~{stats['average']:.2f}".rstrip("0").rstrip(".")),
	]
	parts = [
		f'<text x="40" y="52" fill="{TEXT}" font-size="24" font-weight="600">{username}</text>',
		f'<text x="40" y="76" fill="{MUTED}" font-size="13">{stats["first"]} to {stats["last"]}</text>',
	]
	x = 300
	for label, value in items:
		parts.append(f'<text x="{x}" y="46" fill="{MUTED}" font-size="12">{label}</text>')
		parts.append(f'<text x="{x}" y="70" fill="{ACCENT}" font-size="18" font-weight="600">{value}</text>')
		x += 135
	parts += [
		f'<text x="{WIDTH - 40}" y="52" fill="{TEXT}" font-size="28" font-weight="700" text-anchor="end">{stats["total"]}</text>',
		f'<text x="{WIDTH - 40}" y="74" fill="{MUTED}" font-size="13" text-anchor="end">contributions · <tspan fill="{ACCENT}">★ {profile["stars"]}</tspan> · {plural(profile["forks"], "fork")}</text>',
	]
	return parts


def calendar(weeks, stats):
	reference = max(stats["max"], 1)
	cubes = []
	for i, week in enumerate(weeks):
		for j, day in enumerate(week):
			ratio = day["contributionCount"] / reference
			x = CALENDAR_X + (i - j) * 1.7 * SCALE
			y = CALENDAR_Y + (i + j + (1 - ratio) * CUBE_HEIGHT) * SCALE
			# The wave moves along the diagonal of the calendar.
			delay = -((i + j) * 0.07) % PULSE_SECONDS
			cubes.append(cube(x, y, ratio, level_of(ratio), delay))
	return cubes


def cube(x, y, ratio, level, delay):
	"""One day: a diamond top and two sides, taller for more contributions."""
	s = SCALE
	tall = ratio * CUBE_HEIGHT * s
	color = LEVELS[level]
	top = f"M{x + 1.7 * s:.1f},{y + 2 * s:.1f} L{x:.1f},{y + s:.1f} L{x + 1.7 * s:.1f},{y:.1f} L{x + 3.4 * s:.1f},{y + s:.1f} Z"
	left = f"M{x:.1f},{y + s:.1f} L{x + 1.7 * s:.1f},{y + 2 * s:.1f} L{x + 1.7 * s:.1f},{y + 2 * s + tall:.1f} L{x:.1f},{y + s + tall:.1f} Z"
	right = f"M{x + 1.7 * s:.1f},{y + 2 * s:.1f} L{x + 3.4 * s:.1f},{y + s:.1f} L{x + 3.4 * s:.1f},{y + s + tall:.1f} L{x + 1.7 * s:.1f},{y + 2 * s + tall:.1f} Z"
	return (
		f'<path d="{top}" fill="{color}" class="level{level}" style="animation-delay:{delay:.2f}s"/>'
		f'<path d="{left}" fill="{shade(color, 0.6)}"/>'
		f'<path d="{right}" fill="{shade(color, 0.35)}"/>'
	)


def radar(totals, center, radius):
	"""Contribution types on a log scale, from 1 to 10,000, like the example chart."""
	cx, cy = center
	labels = list(totals)
	angles = [-math.pi / 2 + index * 2 * math.pi / len(labels) for index in range(len(labels))]

	def point(angle, distance):
		return cx + math.cos(angle) * distance, cy + math.sin(angle) * distance

	def scaled(value):
		return radius * min(1, math.log10(value + 1) / 4)

	parts = [f'<text x="{cx}" y="{cy - radius - 58}" fill="{TEXT}" font-size="15" font-weight="600" text-anchor="middle">Contributions this year</text>']
	for ring, label in zip(range(1, 5), ["10", "100", "1K", "10K"]):
		points = " ".join(f"{x:.1f},{y:.1f}" for x, y in (point(angle, radius * ring / 4) for angle in angles))
		parts.append(f'<polygon points="{points}" fill="none" stroke="{MUTED}" stroke-opacity="0.25"/>')
		parts.append(f'<text x="{cx + 4}" y="{cy - radius * ring / 4 - 3:.1f}" fill="{MUTED}" font-size="9">{label}</text>')
	for angle, label in zip(angles, labels):
		x, y = point(angle, radius)
		parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="{MUTED}" stroke-opacity="0.3" stroke-dasharray="3 3"/>')
		lx, ly = point(angle, radius + 30)
		parts.append(f'<text x="{lx:.1f}" y="{ly - 4:.1f}" fill="{TEXT}" font-size="12" text-anchor="middle">{label}</text>')
		parts.append(f'<text x="{lx:.1f}" y="{ly + 11:.1f}" fill="{ACCENT}" font-size="12" font-weight="600" text-anchor="middle">{totals[label]}</text>')
	shape = " ".join(f"{x:.1f},{y:.1f}" for x, y in (point(angle, scaled(totals[label])) for angle, label in zip(angles, labels)))
	parts.append(f'<polygon class="radar-shape" points="{shape}" fill="{PINK}" fill-opacity="0.4" stroke="{PINK}" stroke-width="2.5" stroke-linejoin="round" filter="url(#glow)"/>')
	return parts


def language_chart(languages, center, radius):
	"""A donut of the languages by commit in the last year, with a legend beside it."""
	cx, cy = center
	total = sum(count for _, count in languages) or 1
	inner = radius * 0.58
	parts = [f'<text x="{cx - radius}" y="{cy - radius - 16}" fill="{TEXT}" font-size="15" font-weight="600">Top languages by commit</text>']
	start = -math.pi / 2
	for index, (name, count) in enumerate(languages):
		sweep = 2 * math.pi * count / total
		color = LANGUAGE_COLORS[index % len(LANGUAGE_COLORS)]
		parts.append(f'<path d="{donut_slice(cx, cy, radius, inner, start, start + sweep)}" fill="{color}" stroke="{BACKGROUND}" stroke-width="2"/>')
		start += sweep

		y = cy - radius + 8 + index * 24
		parts.append(f'<rect x="{cx + radius + 24}" y="{y - 10}" width="12" height="12" rx="3" fill="{color}"/>')
		parts.append(f'<text x="{cx + radius + 44}" y="{y}" fill="{TEXT}" font-size="13">{name} <tspan fill="{MUTED}">{100 * count / total:.1f}%</tspan></text>')
	return parts


def donut_slice(cx, cy, outer, inner, start, end):
	if end - start >= 2 * math.pi - 1e-6:
		end = start + 2 * math.pi - 1e-4
	large = 1 if end - start > math.pi else 0

	def at(distance, angle):
		return f"{cx + math.cos(angle) * distance:.2f},{cy + math.sin(angle) * distance:.2f}"

	return (
		f"M{at(outer, start)} A{outer},{outer} 0 {large} 1 {at(outer, end)} "
		f"L{at(inner, end)} A{inner},{inner} 0 {large} 0 {at(inner, start)} Z"
	)


# ---------------------------------------------------------------- Helpers


def level_of(ratio):
	if ratio == 0:
		return 0
	return min(len(LEVELS) - 1, 1 + int(ratio * (len(LEVELS) - 1) - 1e-9))


def shade(color, amount):
	"""Make a color darker, like the brightness filters of the original plugin."""
	return mix(color, "#000000", 1 - amount)


def mix(color, other, amount):
	a = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
	b = [int(other[i : i + 2], 16) for i in (1, 3, 5)]
	return "#" + "".join(f"{round(x + (y - x) * amount):02X}" for x, y in zip(a, b))


def plural(count, word):
	return f"{count} {word}" + ("" if count == 1 else "s")


if __name__ == "__main__":
	main()
