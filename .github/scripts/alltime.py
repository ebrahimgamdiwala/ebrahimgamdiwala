"""Draw a 3D all-time card: contributions per month since joining GitHub as 3D bars,
with the longest streak and all-time totals.

It shows only what the 3D calendar card does not: that card covers the last year,
the current streak and stars. The style (pulse, glow, colors) comes from isocalendar.py.
The script uses only the Python standard library.

Usage: GITHUB_TOKEN=... python alltime.py <username> <output.svg>
"""

import math
import sys
from datetime import date, datetime, timezone

from isocalendar import ACCENT, BACKGROUND, BORDER, LEVELS, MUTED, PINK, TEXT, glow_filter, graphql, level_of, plural, shade, style

WIDTH = 1000
HEIGHT = 500

# The 3D bars: one unit is UNIT pixels. The row of bars runs at ROW_ANGLE, and their depth at DEPTH_ANGLE.
UNIT = 12.5
ROW_ANGLE = math.radians(10)
DEPTH_ANGLE = math.radians(40)
BAR_GAP = 1.35
MAX_BAR_HEIGHT = 17
CHART_X = 60
CHART_Y = 330
ICON_COLOR = "#F8D866"

# GitHub Octicons (https://github.com/primer/octicons), MIT License, Copyright (c) GitHub Inc. 16 x 16 paths.
ICONS = {
	"commit": ["M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z"],
	"pull-request": ["M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z"],
	"issue": ["M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z", "M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z"],
	"repo": ["M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z"],
	"flame": ["M9.533.753V.752c.217 2.385 1.463 3.626 2.653 4.81C13.37 6.74 14.498 7.863 14.498 10c0 3.5-3 6-6.5 6S1.5 13.512 1.5 10c0-1.298.536-2.56 1.425-3.286.376-.308.862 0 1.035.454C4.46 8.487 5.581 8.419 6 8c.282-.282.341-.811-.003-1.5C4.34 3.187 7.035.75 8.77.146c.39-.137.726.194.763.607ZM7.998 14.5c2.832 0 5-1.98 5-4.5 0-1.463-.68-2.19-1.879-3.383l-.036-.037c-1.013-1.008-2.3-2.29-2.834-4.434-.322.256-.63.579-.864.953-.432.696-.621 1.58-.046 2.73.473.947.67 2.284-.278 3.232-.61.61-1.545.84-2.403.633a2.79 2.79 0 0 1-1.436-.874A3.198 3.198 0 0 0 3 10c0 2.53 2.164 4.5 4.998 4.5Z"],
}

PROFILE_QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    location
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) { totalCount }
  }
}
"""

YEAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def main():
	username, output_path = sys.argv[1], sys.argv[2]
	profile = graphql(PROFILE_QUERY, {"login": username})["user"]
	history = fetch_history(username, profile["createdAt"])
	with open(output_path, "w") as file:
		file.write(render_svg(username, profile, history))


def fetch_history(username, created_at):
	"""Load every day since the account was made, one year at a time (the API limit)."""
	created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
	now = datetime.now(timezone.utc)
	days = {}
	commits = 0
	start = created
	while start < now:
		end = min(start.replace(year=start.year + 1), now)
		collection = graphql(YEAR_QUERY, {"login": username, "from": start.isoformat(), "to": end.isoformat()})["user"]["contributionsCollection"]
		commits += collection["totalCommitContributions"]
		for week in collection["contributionCalendar"]["weeks"]:
			for day in week["contributionDays"]:
				days[day["date"]] = day["contributionCount"]
		start = end

	ordered = sorted(days.items())
	months = {}
	for day, count in ordered:
		months[day[:7]] = months.get(day[:7], 0) + count
	return {"months": list(months.items()), "total": sum(days.values()), "commits": commits, "longest": longest_streak(ordered), "joined": created.date()}


def longest_streak(ordered_days):
	best = {"length": 0, "start": None, "end": None}
	length = 0
	for index, (day, count) in enumerate(ordered_days):
		length = length + 1 if count else 0
		if length > best["length"]:
			best = {"length": length, "start": ordered_days[index - length + 1][0], "end": day}
	return best


# ---------------------------------------------------------------- Drawing


def render_svg(username, profile, history):
	parts = [
		f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" font-family="Segoe UI, Ubuntu, sans-serif">',
		style(),
		glow_filter(),
		f'<rect x="1" y="1" width="{WIDTH - 2}" height="{HEIGHT - 2}" rx="10" fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="2"/>',
		*header(username, profile, history),
		f'<text x="{CHART_X}" y="128" fill="{TEXT}" font-size="15" font-weight="600">Contributions per month</text>',
		*floor(len(history["months"])),
		'<g filter="url(#glow)">',
		*bars(history["months"]),
		"</g>",
		*year_labels(history["months"]),
		*totals(profile, history),
		"</svg>",
	]
	return "\n".join(parts)


def header(username, profile, history):
	joined = history["joined"]
	years = max(1, (date.today() - joined).days // 365)
	details = [part for part in [profile["location"], f"joined GitHub {plural(years, 'year')} ago", plural(profile["repositories"]["totalCount"], "public repo")] if part]
	return [
		f'<text x="40" y="52" fill="{TEXT}" font-size="24" font-weight="600">{username} <tspan fill="{MUTED}" font-weight="400">· all time</tspan></text>',
		f'<text x="40" y="76" fill="{MUTED}" font-size="13">{" · ".join(details)}</text>',
		f'<text x="{WIDTH - 40}" y="52" fill="{TEXT}" font-size="28" font-weight="700" text-anchor="end">{history["total"]:,}</text>',
		f'<text x="{WIDTH - 40}" y="74" fill="{MUTED}" font-size="13" text-anchor="end">contributions since {joined:%b} {joined.day}, {joined.year}</text>',
	]


def project(x, z, y):
	"""From 3D units (x along the row, z into the depth, y up) to pixels."""
	sx = CHART_X + (x * math.cos(ROW_ANGLE) - z * math.cos(DEPTH_ANGLE)) * UNIT + 20
	sy = CHART_Y + (x * math.sin(ROW_ANGLE) + z * math.sin(DEPTH_ANGLE) - y) * UNIT
	return sx, sy


def polygon(points, fill, extra=""):
	coordinates = " ".join(f"{x:.1f},{y:.1f}" for x, y in (project(*point) for point in points))
	return f'<polygon points="{coordinates}" fill="{fill}"{extra}/>'


def floor(count):
	"""A flat plate under the bars, like the base of the calendar."""
	end = (count - 1) * BAR_GAP + 1.3
	return [polygon([(-0.3, -0.3, 0), (end, -0.3, 0), (end, 1.3, 0), (-0.3, 1.3, 0)], LEVELS[0])]


def bars(months):
	peak = max((count for _, count in months), default=0) or 1
	parts = []
	for index, (month, count) in enumerate(months):
		ratio = count / peak
		level = level_of(ratio)
		color = LEVELS[level]
		height = max(0.15, ratio * MAX_BAR_HEIGHT)
		x0, x1 = index * BAR_GAP, index * BAR_GAP + 1
		label = f"{datetime.strptime(month, '%Y-%m'):%b %Y}: {plural(count, 'contribution')}"
		delay = -(index * 0.12) % 4
		parts += [
			f"<g><title>{label}</title>",
			# The front face, toward the viewer.
			polygon([(x0, 1, 0), (x1, 1, 0), (x1, 1, height), (x0, 1, height)], shade(color, 0.6)),
			# The end face, at the right of the bar.
			polygon([(x1, 1, 0), (x1, 0, 0), (x1, 0, height), (x1, 1, height)], shade(color, 0.35)),
			# The top, which pulses.
			polygon([(x0, 0, height), (x1, 0, height), (x1, 1, height), (x0, 1, height)], color, f' class="level{level}" style="animation-delay:{delay:.2f}s"'),
			"</g>",
		]
	return parts


def year_labels(months):
	parts = []
	for index, (month, _) in enumerate(months):
		if index == 0 or month.endswith("-01"):
			x, y = project(index * BAR_GAP, 1.3, 0)
			parts.append(f'<line x1="{x:.1f}" y1="{y + 2:.1f}" x2="{x:.1f}" y2="{y + 12:.1f}" stroke="{MUTED}" stroke-opacity="0.5"/>')
			parts.append(f'<text x="{x + 4:.1f}" y="{y + 24:.1f}" fill="{MUTED}" font-size="12">{month[:4]}</text>')
	return parts


def totals(profile, history):
	longest = history["longest"]
	x = 690
	parts = [
		icon("flame", x, 128),
		f'<text x="{x + 21}" y="140" fill="{MUTED}" font-size="13">Longest streak</text>',
		f'<text x="{x}" y="182" fill="{PINK}" font-size="38" font-weight="700">{plural(longest["length"], "day")}</text>',
	]
	if longest["start"]:
		parts.append(f'<text x="{x}" y="206" fill="{MUTED}" font-size="13">{span(longest["start"], longest["end"])}</text>')

	rows = [
		("commit", "Commits", history["commits"]),
		("pull-request", "Pull requests", profile["pullRequests"]["totalCount"]),
		("issue", "Issues", profile["issues"]["totalCount"]),
		("repo", "Repos contributed to", profile["repositoriesContributedTo"]["totalCount"]),
	]
	for index, (symbol, label, value) in enumerate(rows):
		column, row = index % 2, index // 2
		left = x + column * 140
		top = 266 + row * 78
		parts.append(icon(symbol, left, top - 12))
		parts.append(f'<text x="{left + 21}" y="{top}" fill="{MUTED}" font-size="13">{label}</text>')
		parts.append(f'<text x="{left}" y="{top + 30}" fill="{ACCENT}" font-size="24" font-weight="600">{value}</text>')
	return parts


def icon(name, x, y):
	"""Draw a 16 x 16 Octicon with its top-left corner at (x, y)."""
	paths = "".join(f'<path d="{path}"/>' for path in ICONS[name])
	return f'<g transform="translate({x} {y})" fill="{ICON_COLOR}">{paths}</g>'


def span(start, end):
	first = date.fromisoformat(start)
	last = date.fromisoformat(end)
	if first.year == last.year:
		return f"{first:%b} {first.day} to {last:%b} {last.day}, {last.year}"
	return f"{first:%b} {first.day}, {first.year} to {last:%b} {last.day}, {last.year}"


if __name__ == "__main__":
	main()
