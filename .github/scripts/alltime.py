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
		f'<text x="{x}" y="140" fill="{MUTED}" font-size="13">Longest streak</text>',
		f'<text x="{x}" y="182" fill="{PINK}" font-size="38" font-weight="700">{plural(longest["length"], "day")}</text>',
	]
	if longest["start"]:
		parts.append(f'<text x="{x}" y="206" fill="{MUTED}" font-size="13">{span(longest["start"], longest["end"])}</text>')

	rows = [
		("Commits", history["commits"]),
		("Pull requests", profile["pullRequests"]["totalCount"]),
		("Issues", profile["issues"]["totalCount"]),
		("Repos contributed to", profile["repositoriesContributedTo"]["totalCount"]),
	]
	for index, (label, value) in enumerate(rows):
		column, row = index % 2, index // 2
		left = x + column * 140
		top = 266 + row * 78
		parts.append(f'<text x="{left}" y="{top}" fill="{MUTED}" font-size="13">{label}</text>')
		parts.append(f'<text x="{left}" y="{top + 30}" fill="{ACCENT}" font-size="24" font-weight="600">{value}</text>')
	return parts


def span(start, end):
	first = date.fromisoformat(start)
	last = date.fromisoformat(end)
	if first.year == last.year:
		return f"{first:%b} {first.day} to {last:%b} {last.day}, {last.year}"
	return f"{first:%b} {first.day}, {first.year} to {last:%b} {last.day}, {last.year}"


if __name__ == "__main__":
	main()
