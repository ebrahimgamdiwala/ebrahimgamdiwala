"""Draw the last year of GitHub contributions as a 3D isometric calendar, with streak stats.

Based on the isocalendar plugin of lowlighter/metrics (https://github.com/lowlighter/metrics).
MIT License, Copyright (c) 2020-present lowlighter.
Only the calendar query, the stats and the isometric drawing are kept. The colors match this profile.

Usage: GITHUB_TOKEN=... python isocalendar.py <username> <output.svg>
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

BACKGROUND = "#0D1117"
BORDER = "#7F3FBF"
TEXT = "#FFFFFF"
MUTED = "#8B949E"
ACCENT = "#A970E8"
# Cube colors from no contributions to the most contributions in a day.
LEVELS = ["#1B1F2A", "#3B1F5C", "#5B2D8E", "#7F3FBF", "#A970E8"]

SCALE = 7
CUBE_HEIGHT = 6
PADDING = 40

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { contributionCount date } } }
    }
  }
}
"""


def main():
	username, output_path = sys.argv[1], sys.argv[2]
	weeks = fetch_weeks(username)
	with open(output_path, "w") as file:
		file.write(render_svg(username, weeks, statistics(weeks)))


def fetch_weeks(username):
	"""Load one year of days, starting on a Sunday, in 4-week parts like the original plugin."""
	now = datetime.now(timezone.utc)
	start = (now - timedelta(days=365)).replace(hour=0, minute=0, second=0, microsecond=0)
	start -= timedelta(days=(start.weekday() + 1) % 7)

	days = []
	part_start = start
	while part_start < now:
		part_end = min(part_start + timedelta(weeks=4), now)
		last_moment = part_end - timedelta(milliseconds=1)
		result = graphql({"login": username, "from": part_start.isoformat(), "to": last_moment.isoformat()})
		for week in result["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
			days.extend(week["contributionDays"])
		part_start = part_end

	# Remove duplicate days at the part edges, then group the days into weeks again.
	unique = sorted({day["date"]: day for day in days}.values(), key=lambda day: day["date"])
	return [unique[i : i + 7] for i in range(0, len(unique), 7)]


def graphql(variables):
	request = urllib.request.Request(
		"https://api.github.com/graphql",
		data=json.dumps({"query": QUERY, "variables": variables}).encode(),
		headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"},
	)
	with urllib.request.urlopen(request) as response:
		return json.load(response)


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
	average = sum(counts) / len(counts) if counts else 0
	return {"current": current, "best": best, "max": max(counts, default=0), "average": average, "total": sum(counts)}


def render_svg(username, weeks, stats):
	reference = max(stats["max"], 1)
	left_overhang = 1.7 * 6
	width = round((1.7 * (len(weeks) - 1) + left_overhang + 3.4) * SCALE + PADDING * 2)
	height = round((len(weeks) + 6 + 2 + CUBE_HEIGHT) * SCALE + PADDING * 2)
	origin_x = PADDING + left_overhang * SCALE
	origin_y = PADDING

	cubes = []
	for i, week in enumerate(weeks):
		for j, day in enumerate(week):
			ratio = day["contributionCount"] / reference
			cubes.append(cube(origin_x + (i - j) * 1.7 * SCALE, origin_y + (i + j + (1 - ratio) * CUBE_HEIGHT) * SCALE, ratio, level_color(ratio)))

	parts = [
		f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Segoe UI, Ubuntu, sans-serif">',
		f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="10" fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="2"/>',
		*cubes,
		*stats_block(width, username, stats),
		*legend(height),
		"</svg>",
	]
	return "\n".join(parts)


def cube(x, y, ratio, color):
	"""One day: a diamond top and two sides, taller for more contributions."""
	s = SCALE
	tall = ratio * CUBE_HEIGHT * s
	top = f"M{x + 1.7 * s:.1f},{y + 2 * s:.1f} L{x:.1f},{y + s:.1f} L{x + 1.7 * s:.1f},{y:.1f} L{x + 3.4 * s:.1f},{y + s:.1f} Z"
	left = f"M{x:.1f},{y + s:.1f} L{x + 1.7 * s:.1f},{y + 2 * s:.1f} L{x + 1.7 * s:.1f},{y + 2 * s + tall:.1f} L{x:.1f},{y + s + tall:.1f} Z"
	right = f"M{x + 1.7 * s:.1f},{y + 2 * s:.1f} L{x + 3.4 * s:.1f},{y + s:.1f} L{x + 3.4 * s:.1f},{y + s + tall:.1f} L{x + 1.7 * s:.1f},{y + 2 * s + tall:.1f} Z"
	return (
		f'<path d="{top}" fill="{color}"/>'
		f'<path d="{left}" fill="{shade(color, 0.6)}"/>'
		f'<path d="{right}" fill="{shade(color, 0.35)}"/>'
	)


def level_color(ratio):
	if ratio == 0:
		return LEVELS[0]
	return LEVELS[min(len(LEVELS) - 1, 1 + int(ratio * (len(LEVELS) - 1) - 1e-9))]


def shade(color, amount):
	"""Make a color darker, like the brightness filters of the original plugin."""
	value = int(color[1:], 16)
	channels = [(value >> 16) & 255, (value >> 8) & 255, value & 255]
	return "#" + "".join(f"{round(channel * amount):02X}" for channel in channels)


def stats_block(width, username, stats):
	"""The title and the stats sit in the empty top-right corner of the calendar."""
	x = width - PADDING
	rows = [
		("Current streak", plural(stats["current"], "day")),
		("Best streak", plural(stats["best"], "day")),
		("Highest in a day", str(stats["max"])),
		("Average per day", f"~{stats['average']:.2f}".rstrip("0").rstrip(".")),
		("Contributions this year", str(stats["total"])),
	]
	parts = [
		f'<text x="{x}" y="{PADDING + 18}" fill="{TEXT}" font-size="22" font-weight="600" text-anchor="end">{username}\'s Contribution Calendar</text>',
		f'<text x="{x}" y="{PADDING + 42}" fill="{MUTED}" font-size="13" text-anchor="end">Last 12 months</text>',
	]
	for index, (label, value) in enumerate(rows):
		y = PADDING + 84 + index * 30
		parts.append(f'<text x="{x}" y="{y}" font-size="15" text-anchor="end"><tspan fill="{MUTED}">{label}  </tspan><tspan fill="{ACCENT}" font-weight="600">{value}</tspan></text>')
	return parts


def legend(height):
	"""A small color legend in the empty bottom-left corner."""
	y = height - PADDING
	parts = [f'<text x="{PADDING}" y="{y}" fill="{MUTED}" font-size="12">Less</text>']
	for index, color in enumerate(LEVELS):
		parts.append(f'<rect x="{PADDING + 34 + index * 18}" y="{y - 11}" width="13" height="13" rx="3" fill="{color}"/>')
	parts.append(f'<text x="{PADDING + 34 + len(LEVELS) * 18 + 4}" y="{y}" fill="{MUTED}" font-size="12">More</text>')
	return parts


def plural(count, word):
	return f"{count} {word}" + ("" if count == 1 else "s")


if __name__ == "__main__":
	main()
