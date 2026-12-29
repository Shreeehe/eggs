#!/usr/bin/env python3
"""
Collects NECC's egg prices into one CSV file for each month.

NECC's page shows the whole month, so every run saves all its days. A day that was
missed is filled in by the next run, and a price that NECC corrects is corrected here.
"""

import calendar
import csv
import logging
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

PLACE = "Name Of Zone / Day"
EMPTY = "-"
# Seconds to wait before each new try. NECC's page sometimes fails for a moment.
WAITS = [10, 30, 60]


class EggPriceScraper:
    def __init__(self, data_dir="egg_data"):
        self.url = "https://www.e2necc.com/home/eggprice"
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(exist_ok=True)

    def scrape_website(self):
        """Load NECC's page. The name says honestly who is asking."""
        headers = {"User-Agent": "Eggonomics/1.0 (+https://github.com/Shreeehe/eggs)"}
        response = requests.get(self.url, headers=headers, timeout=30)
        response.raise_for_status()
        return BeautifulSoup(response.content, "html.parser")

    def parse_page(self, soup):
        """Return the year, the month and the prices of each place."""
        # The month comes from the page itself. The computer's clock can already be
        # in another month, because GitHub does not use India's time.
        year = int(soup.select_one("#ddlYear option[selected]")["value"])
        month = int(soup.select_one("#ddlMonth option[selected]")["value"])

        table = soup.find("table", {"border": "1px"})
        if table is None:
            raise ValueError("The price table is not on the page")

        prices = {}
        for row in table.find_all("tr"):
            cells = [cell.get_text(strip=True) for cell in row.find_all("td")]
            # A place, 31 days and the average. Headings have fewer cells.
            if len(cells) == 33 and cells[0]:
                prices[cells[0]] = cells[1:32]
        if len(prices) < 20:
            raise ValueError(f"Only {len(prices)} places were found")

        logger.info("Read %s places for %s-%02d", len(prices), year, month)
        return year, month, prices

    def update_monthly_csv(self, year, month, prices):
        """Add the page's prices to the month's file. Older prices are kept."""
        path = self.data_dir / f"egg_prices_{year}_{month:02d}.csv"
        days = [str(day) for day in range(1, calendar.monthrange(year, month)[1] + 1)]

        saved = {}
        if path.exists():
            with path.open(newline="", encoding="utf-8-sig") as file:
                for row in csv.DictReader(file):
                    saved[row[PLACE]] = {day: row.get(day) or EMPTY for day in days}

        for place, values in prices.items():
            row = saved.setdefault(place, {day: EMPTY for day in days})
            for day, value in zip(days, values):
                if self.is_price(value):
                    row[day] = value

        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow([PLACE, *days, "Average"])
            for place in sorted(saved):
                row = [saved[place][day] for day in days]
                numbers = [float(value) for value in row if self.is_price(value)]
                average = round(sum(numbers) / len(numbers), 2) if numbers else EMPTY
                writer.writerow([place, *row, average])

        logger.info("Saved %s", path)
        return path

    @staticmethod
    def is_price(value):
        try:
            return float(value) > 0
        except ValueError:
            return False

    def read_page(self):
        """Load and read the page, and try again when that fails."""
        for wait in WAITS:
            try:
                return self.parse_page(self.scrape_website())
            except Exception as error:
                logger.warning("Trying again in %s seconds: %s", wait, error)
                time.sleep(wait)
        return self.parse_page(self.scrape_website())

    def run_daily_scrape(self):
        return self.update_monthly_csv(*self.read_page())


def main():
    try:
        print(f"Updated: {EggPriceScraper().run_daily_scrape()}")
    except Exception as error:
        logger.error("Collecting the prices failed: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
