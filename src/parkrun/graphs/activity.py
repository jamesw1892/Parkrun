import datetime
from collections import Counter

import matplotlib.pyplot as plt
from dateutil.relativedelta import relativedelta
from matplotlib.ticker import MaxNLocator
from texttable import Texttable

from parkrun import get_table_max_width
from parkrun.api.cache import parkrun_before
from parkrun.api.scraper_runner import fetch_runner_results
from parkrun.api.utils import date_description
from parkrun.graphs.utils import show_graph
from parkrun.models.runner import Runner


def _get_num_months(start_date: datetime.date, end_date: datetime.date) -> int:
    """Return the number of months between the given dates including both ends"""
    return (end_date.year - start_date.year) * 12 + end_date.month - start_date.month + 1

def activity_graph(
        runner_ids: list[int],
        start_date: datetime.date = datetime.date.min,
          end_date: datetime.date = datetime.date.max,
    ) -> None:
    """
    Display a MatPlotLib line graph of the number of parkrun events the given
    parkrunners ran each month between `start_date` and `end_date`, defaulting
    to the first and last ever parkrun by any runner.
    """

    runners: list[Runner] = [fetch_runner_results(runner_id, start_date, end_date) for runner_id in runner_ids]
    runners_with_results: list[Runner] = list(filter(lambda runner: len(runner.results) > 0, runners))

    date_desc: str = date_description(start_date, end_date)

    if len(runners_with_results) == 0:
        print(f"No results for any of the given runners {date_desc}")
        return

    # Calculate first and last date that any of the runners ran (assumes that
    # runner.results is sorted most recent first)
    first_run_date: datetime.date = min(runner.results[-1].date for runner in runners_with_results)
    last_run_date : datetime.date = max(runner.results[ 0].date for runner in runners_with_results)

    # Count up the number of times each runner has ran in each month
    frequencies: list[Counter[str]] = [
        Counter(result.date.strftime("%Y-%m") for result in runner.results)
        for runner in runners
    ]

    # Organise and format the above data into the x-axis months which is a
    # string of the form YYYY-MM and the multi-series y-axis runner_counts. This
    # has an element per runner and each element is a list with an element per
    # month in the months list, giving the number of times that runner ran in
    # that month
    months: list[str] = []
    runner_counts: list[list[int]] = [[] for _ in runner_ids]
    max_parkruns: list[int] = []
    num_months: int = _get_num_months(first_run_date, last_run_date)
    for month_num in range(num_months):
        years_to_add, month = divmod(first_run_date.month + month_num, 12)
        year: int = first_run_date.year + years_to_add
        if month == 0:
            month = 12
            year -= 1
        month_year: str = f"{year:04}-{month:02}"
        months.append(month_year)
        for runner_index in range(len(frequencies)):
            runner_counts[runner_index].append(frequencies[runner_index].get(month_year, 0))

        # Calculate the maximum number of parkruns that could have been run
        # this month, staying within first_run_date and last_run_date
        date: datetime.date = min(last_run_date + datetime.timedelta(days=1), datetime.date(year, month, 1) + relativedelta(months=1))
        num_parkruns: int = 0
        while True:
            date = parkrun_before(date)
            if date.month != month or date < first_run_date:
                break
            num_parkruns += 1
        max_parkruns.append(num_parkruns)

    # Print the data too
    table = Texttable(get_table_max_width())
    table.header(["Parkrunner"] + [runner.format_identity() for runner in runners] + ["Max Possible"])
    for index, month in enumerate(months):
        table.add_row([month] + [count[index] for count in runner_counts] + [max_parkruns[index]])
    print(table.draw())

    # Plot the data with legend labelled with the runner's identity string
    plt.clf()
    for runner, counts in zip(runners, runner_counts, strict=True):
        plt.plot(months, counts, marker="o", label=runner.format_identity())
    plt.plot(months, max_parkruns, marker="x", label="Max Possible")

    # Make the minimum tick on the y-axis always be 0 by...
    # Include 0 in the y-axis data limits so autoscaling always shows it, with
    # the usual margin below. This must come before anything that calculates
    # the axis limits (e.g. plt.xticks) or it will be ignored
    plt.gca().update_datalim([(0, 0)], updatex=False)

    plt.xlabel("Month")
    plt.ylabel("Number of Runs")
    plt.xticks(rotation=45, ha="right")
    plt.gca().yaxis.set_major_locator(MaxNLocator(integer=True))
    show_graph(f"Parkruns Per Month {date_desc}")
