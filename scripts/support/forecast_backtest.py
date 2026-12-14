from forecast_engine import calculate_forecast
from forecast_primitives import MONTH_NAMES, month_label, num
from forecast_summary import build_summary_rows


BACKTEST_FIELDNAMES = [
    "as_of_month", "forecast_month", "horizon_months", "actual_sales",
    "ai_forecast", "roll_forecast", "absolute_error", "roll_absolute_error", "bias",
]


def build_backtest_rows(rows, forecast_year, start_month, horizon_months, grain):
    detail_rows = []
    last_closed_month = start_month - 1
    for as_of_month in range(1, max(1, start_month)):
        detail_rows.extend(
            backtest_month(rows, forecast_year, as_of_month, horizon_months, grain, last_closed_month)
        )
    return detail_rows


def backtest_month(rows, forecast_year, as_of_month, horizon_months, grain, last_closed_month=12):
    # Only score months whose actuals are complete, and hide every actual after the
    # simulated as-of month: otherwise the engine sees the answer and counts it twice.
    horizon_end = min(12, last_closed_month, as_of_month + horizon_months)
    if horizon_end <= as_of_month:
        return []
    actuals = monthly_actuals(rows, forecast_year)
    simulated = calculate_forecast(
        mask_after(rows, forecast_year, as_of_month),
        forecast_year,
        as_of_month + 1,
        horizon_end,
        month_label(forecast_year, as_of_month),
        horizon_months,
        grain,
    )
    return [
        backtest_row(row, as_of_month, actuals.get(month_number(row["forecast_month"]), 0.0))
        for row in build_summary_rows(simulated)
    ]


def mask_after(rows, forecast_year, as_of_month):
    masked = []
    for row in rows:
        year = int(row["Dates[Calendar Year]"])
        month = int(row["Dates[Calendar MonthNumber]"])
        if year > forecast_year or (year == forecast_year and month > as_of_month):
            row = dict(row)
            row["[Sales]"] = 0.0
            row["[Qty]"] = 0.0
        masked.append(row)
    return masked


def monthly_actuals(rows, forecast_year):
    totals = {}
    for row in rows:
        if int(row["Dates[Calendar Year]"]) == forecast_year:
            month = int(row["Dates[Calendar MonthNumber]"])
            totals[month] = totals.get(month, 0.0) + num(row.get("[Sales]"))
    return totals


def backtest_row(row, as_of_month, actual):
    ai_forecast = num(row["final_ai_forecast"])
    roll = num(row["roll_forecast"])
    return {
        "as_of_month": month_label(forecast_year_of(row["forecast_month"]), as_of_month),
        "forecast_month": row["forecast_month"],
        "horizon_months": month_number(row["forecast_month"]) - as_of_month,
        "actual_sales": round(actual, 2),
        "ai_forecast": round(ai_forecast, 2),
        "roll_forecast": round(roll, 2),
        "absolute_error": round(abs(ai_forecast - actual), 2),
        "roll_absolute_error": round(abs(roll - actual), 2),
        "bias": round(ai_forecast - actual, 2),
    }


def forecast_year_of(label):
    return int(str(label).split()[-1])


def month_number(label):
    return next(number for number, name in MONTH_NAMES.items() if label.startswith(name))
