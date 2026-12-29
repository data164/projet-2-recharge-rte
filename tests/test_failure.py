from common.failure import failure_reason


def test_the_failed_check_is_given_with_its_measure():
    output = "ok     CO2 always between 1 and 300 g/kWh       0 absurd values\nFAILED at least 95 % of the last 14 days         900 quarter-hours out of 1344, 67.0 %\n"
    assert failure_reason(output) == "at least 95 % of the last 14 days (900 quarter-hours out of 1344, 67.0 %)"


def test_the_last_error_is_given_after_a_crash():
    output = "Traceback (most recent call last):\n  File x\ningestion.api.ApiError: eco2mix-national-tr: no valid answer after 4 attempts (HTTP 503)\n"
    assert "4 attempts (HTTP 503)" in failure_reason(output)


def test_dbt_and_unknown_messages():
    assert failure_reason("23:07  Failure in test unique_co2 (models/marts.yml)\n") == "Failure in test unique_co2"
    assert failure_reason("strange\n\n") == "strange"
    assert "see the log" in failure_reason("")
