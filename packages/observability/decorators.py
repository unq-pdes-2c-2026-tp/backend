import time
from functools import wraps

import requests
from opentelemetry.metrics import Histogram, Counter


def measure_time(histogram: Histogram):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            result = func(*args, **kwargs)
            end = time.perf_counter()
            histogram.record(end - start, attributes={"func": func.__name__})
            return result

        return wrapper

    return decorator


def log_http_error_metric(counter: Counter):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except requests.RequestException as error:
                counter.add(
                    1,
                    attributes={
                        "status": error.response.status_code,
                        "func": func.__name__,
                    },
                )
                raise error

        return wrapper

    return decorator
