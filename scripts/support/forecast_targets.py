from forecast_primitives import conversion_probability


def build_global_context(monthly_totals, forecast_year, start_month):
    ytd_months = range(1, max(1, start_month))
    current = sum(monthly_totals[(forecast_year, month)]["sales"] for month in ytd_months)
    prior = sum(
        monthly_totals[(forecast_year - 1, month)]["sales"] for month in ytd_months
    )
    annual_current = annual_sales(monthly_totals, forecast_year - 1)
    annual_prior = annual_sales(monthly_totals, forecast_year - 2)
    return {
        "ytd_months": ytd_months,
        "growth": growth_rate(current, prior),
        "annual_growth": growth_rate(annual_current, annual_prior),
        "monthly_fallback": annual_current / 12.0 if annual_current else 0.0,
    }


def annual_sales(monthly_totals, year):
    return sum(monthly_totals[(year, month)]["sales"] for month in range(1, 13))


def growth_rate(current, prior):
    return current / prior - 1 if prior else 0.0


def build_top_down_targets(
    monthly_totals,
    forecast_year,
    start_month,
    end_month,
    context,
    global_rate,
):
    return {
        month: month_target(
            monthly_totals[(forecast_year, month)],
            monthly_totals[(forecast_year - 1, month)],
            month,
            start_month,
            context,
            global_rate,
        )
        for month in range(start_month, end_month + 1)
    }


def month_target(current, previous, month, start_month, context, global_rate):
    actual = current["sales"]
    seasonal = previous["sales"] * (1 + context["growth"])
    expected = current["backlog"] * conversion_probability(
        current["backlog"], actual, global_rate
    )
    target = regular_target(current, seasonal, expected, context["annual_growth"])
    if month == start_month and actual > 0:
        target = first_month_target(current, actual, seasonal, expected)
    return target if target > 0 else context["monthly_fallback"]


def weighted_mean(components):
    """Weighted mean over the components that are present (> 0).

    A missing input (no backlog in later months, no budget loaded yet) must not
    count as a zero forecast: that would pull every such month down by its weight.
    """
    present = [(weight, value) for weight, value in components if value > 0]
    total_weight = sum(weight for weight, _ in present)
    return sum(weight * value for weight, value in present) / total_weight if total_weight else 0.0


def regular_target(current, seasonal, expected, annual_growth):
    trend = seasonal * (1 + annual_growth)
    estimate = weighted_mean([
        (0.30, seasonal),
        (0.20, current["budget"]),
        (0.20, current["roll"]),
        (0.10, trend),
    ])
    # Open backlog is part of a month, not an estimate of the whole month: use it
    # as a floor (what is already ordered and expected to invoice).
    return max(estimate, current["sales"] + expected)


def first_month_target(current, actual, seasonal, expected):
    estimate = weighted_mean([
        (0.35, actual * 18.0 / 5.0),
        (0.25, seasonal),
        (0.20, current["budget"]),
        (0.10, current["roll"]),
    ])
    return max(estimate, actual + expected)
