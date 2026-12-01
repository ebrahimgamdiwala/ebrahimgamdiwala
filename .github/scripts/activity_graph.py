"""Draw the last 31 days of GitHub contributions as an SVG line graph.

Usage: GITHUB_TOKEN=... python activity_graph.py <username> <output.svg>
"""

import json
import os
import sys
import urllib.request
from datetime import date, timedelta

DAYS = 31
WIDTH, HEIGHT = 1200, 420
LEFT, RIGHT, TOP, BOTTOM = 70, 30, 80, 60

BACKGROUND = "#0D1117"
ACCENT = "#7F3FBF"
TEXT = "#FFFFFF"
MUTED = "#8B949E"

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def main():
	username, output_path = sys.argv[1], sys.argv[2]
	days = fetch_days(username)
	with open(output_path, "w") as file:
		file.write(render_svg(username, days))


def fetch_days(username):
	end = date.today()
	start = end - timedelta(days=DAYS - 1)
	variables = {"login": username, "from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"}
	request = urllib.request.Request(
		"https://api.github.com/graphql",
		data=json.dumps({"query": QUERY, "variables": variables}).encode(),
		headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"},
	)
	with urllib.request.urlopen(request) as response:
		weeks = json.load(response)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]

	counts = {day["date"]: day["contributionCount"] for week in weeks for day in week["contributionDays"]}
	return [(start + timedelta(days=i), counts.get(str(start + timedelta(days=i)), 0)) for i in range(DAYS)]


def render_svg(username, days):
	plot_width = WIDTH - LEFT - RIGHT
	plot_height = HEIGHT - TOP - BOTTOM
	peak = max(max(count for _, count in days), 4)
	step = plot_width / (len(days) - 1)

	def x(index):
		return LEFT + index * step

	def y(count):
		return TOP + plot_height - count / peak * plot_height

	points = [(x(i), y(count)) for i, (_, count) in enumerate(days)]
	line = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
	baseline = TOP + plot_height
	area = f"{LEFT},{baseline} {line} {x(len(days) - 1):.1f},{baseline}"

	parts = [
		f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" font-family="Segoe UI, Ubuntu, sans-serif">',
		f'<rect x="1" y="1" width="{WIDTH - 2}" height="{HEIGHT - 2}" rx="8" fill="{BACKGROUND}" stroke="{ACCENT}" stroke-width="2"/>',
		f'<text x="{WIDTH / 2}" y="45" fill="{TEXT}" font-size="22" font-weight="600" text-anchor="middle">{username}\'s GitHub Activity Graph</text>',
	]
	parts += grid_lines(peak, plot_height)
	parts += [
		f'<polygon points="{area}" fill="{TEXT}" fill-opacity="0.08"/>',
		f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="3" stroke-linejoin="round"/>',
	]
	parts += [f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{ACCENT}" stroke="{BACKGROUND}" stroke-width="1.5"/>' for px, py in points]
	parts += [
		f'<text x="{x(i):.1f}" y="{baseline + 24}" fill="{MUTED}" font-size="12" text-anchor="middle">{day.day}</text>'
		for i, (day, _) in enumerate(days)
	]
	parts += [
		f'<text x="{WIDTH / 2}" y="{HEIGHT - 10}" fill="{MUTED}" font-size="13" text-anchor="middle">Days</text>',
		f'<text x="20" y="{TOP + plot_height / 2}" fill="{MUTED}" font-size="13" text-anchor="middle" transform="rotate(-90 20 {TOP + plot_height / 2})">Contributions</text>',
		"</svg>",
	]
	return "\n".join(parts)


def grid_lines(peak, plot_height):
	lines = []
	for i in range(5):
		value = round(peak * i / 4)
		line_y = TOP + plot_height - i / 4 * plot_height
		lines.append(f'<line x1="{LEFT}" y1="{line_y:.1f}" x2="{WIDTH - RIGHT}" y2="{line_y:.1f}" stroke="{MUTED}" stroke-opacity="0.2"/>')
		lines.append(f'<text x="{LEFT - 12}" y="{line_y + 4:.1f}" fill="{MUTED}" font-size="12" text-anchor="end">{value}</text>')
	return lines


if __name__ == "__main__":
	main()
