import math


def _validate_amount(name: str, amount: float, maximum: float = 1_000_000_000_000) -> None:
    if not math.isfinite(amount) or amount < 0 or amount > maximum:
        raise ValueError(f"{name} must be between 0 and {maximum}.")


def _validate_rate(name: str, rate_percent: float) -> None:
    if not math.isfinite(rate_percent) or rate_percent < 0 or rate_percent > 100:
        raise ValueError(f"{name} must be between 0 and 100 percent.")


def sip_future_value(monthly_amount: float, annual_rate_percent: float, months: int) -> float:
    """Return an illustrative end-of-month contribution projection."""
    _validate_amount("monthly_amount", monthly_amount, 10_000_000)
    _validate_rate("annual_rate_percent", annual_rate_percent)
    if months < 0 or months > 1200:
        raise ValueError("months must be between 0 and 1200")

    monthly_rate = annual_rate_percent / 100 / 12
    if monthly_rate == 0:
        return round(monthly_amount * months, 2)
    return round(monthly_amount * (((1 + monthly_rate) ** months - 1) / monthly_rate), 2)


def lump_sum_future_value(principal: float, annual_rate_percent: float, years: float) -> float:
    _validate_amount("principal", principal)
    _validate_rate("annual_rate_percent", annual_rate_percent)
    if not math.isfinite(years) or years < 0 or years > 100:
        raise ValueError("years must be between 0 and 100.")
    return round(principal * (1 + annual_rate_percent / 100) ** years, 2)


def goal_required_sip(goal_amount: float, annual_rate_percent: float, months: int) -> float:
    _validate_amount("goal_amount", goal_amount)
    _validate_rate("annual_rate_percent", annual_rate_percent)
    if months < 0 or months > 1200:
        raise ValueError("months must be between 0 and 1200.")
    if months == 0:
        if goal_amount == 0:
            return 0.0
        raise ValueError("A positive goal requires at least one month.")
    monthly_rate = annual_rate_percent / 100 / 12
    if monthly_rate == 0:
        return round(goal_amount / months, 2)
    return round(goal_amount * monthly_rate / ((1 + monthly_rate) ** months - 1), 2)


def inflation_adjusted_value(amount: float, annual_inflation_percent: float, years: float) -> float:
    _validate_amount("amount", amount)
    _validate_rate("annual_inflation_percent", annual_inflation_percent)
    if not math.isfinite(years) or years < 0 or years > 100:
        raise ValueError("years must be between 0 and 100.")
    return round(amount / (1 + annual_inflation_percent / 100) ** years, 2)


def inflation_future_cost(amount_today: float, annual_inflation_percent: float, years: float) -> float:
    _validate_amount("amount_today", amount_today)
    _validate_rate("annual_inflation_percent", annual_inflation_percent)
    if not math.isfinite(years) or years < 0 or years > 100:
        raise ValueError("years must be between 0 and 100.")
    return round(amount_today * (1 + annual_inflation_percent / 100) ** years, 2)


def retirement_corpus_target(
    monthly_expenses_today: float,
    years_to_retirement: float,
    years_in_retirement: float,
    annual_inflation_percent: float,
    annual_retirement_return_percent: float,
) -> float:
    _validate_amount("monthly_expenses_today", monthly_expenses_today)
    _validate_rate("annual_inflation_percent", annual_inflation_percent)
    _validate_rate("annual_retirement_return_percent", annual_retirement_return_percent)
    if not math.isfinite(years_to_retirement) or years_to_retirement < 0 or years_to_retirement > 80:
        raise ValueError("years_to_retirement must be between 0 and 80.")
    if not math.isfinite(years_in_retirement) or years_in_retirement < 1 or years_in_retirement > 80:
        raise ValueError("years_in_retirement must be between 1 and 80.")

    monthly_expenses_at_retirement = monthly_expenses_today * (
        1 + annual_inflation_percent / 100
    ) ** years_to_retirement
    months = round(years_in_retirement * 12)
    monthly_return = annual_retirement_return_percent / 100 / 12
    if monthly_return == 0:
        return round(monthly_expenses_at_retirement * months, 2)
    present_value_factor = (1 - (1 + monthly_return) ** -months) / monthly_return
    return round(monthly_expenses_at_retirement * present_value_factor, 2)


def capital_gains_tax_estimate(
    gain: float,
    tax_rate_percent: float,
    exemption_amount: float = 0,
) -> float:
    _validate_amount("gain", gain)
    _validate_amount("exemption_amount", exemption_amount)
    _validate_rate("tax_rate_percent", tax_rate_percent)
    taxable_gain = max(0.0, gain - exemption_amount)
    return round(taxable_gain * tax_rate_percent / 100, 2)