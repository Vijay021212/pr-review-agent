SANDBOX_RETRIES = 2


def run_test(test) -> bool:
    tries = 1 + (SANDBOX_RETRIES if getattr(test, "sandbox", False) else 0)
    for _ in range(tries):
        if test():
            return True
    return False
