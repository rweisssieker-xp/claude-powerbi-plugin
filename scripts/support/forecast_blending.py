def blended_forecast(values, expected, month, start_month, segment):
    components = [
        (0.25, values["seasonal"] * (1 + segment["growth"])),
        (0.15, values["trend"] * (1 + segment["growth"])),
        (0.10, segment["intermittent"]),
        (0.15, values["budget"]),
        (0.15, values["roll"]),
    ]
    if values["actual"] > 0 and month == start_month:
        components.append((0.25, values["actual"] * 18.0 / 5.0))
    positive = [(weight, value) for weight, value in components if value > 0]
    total_weight = sum(weight for weight, _ in positive)
    estimate = sum(weight * value for weight, value in positive) / total_weight if total_weight else 0.0
    # Expected backlog revenue is a floor for the month, not one more estimate of it.
    return max(estimate, values["actual"] + expected)
