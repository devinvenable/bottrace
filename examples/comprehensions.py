"""Script with comprehensions for tracing tests."""


def helper(value: int) -> int:
    return value * 2


def main() -> None:
    numbers = [helper(i) for i in range(3)]
    mapping = {i: helper(i) for i in range(2)}
    unique = {helper(i) for i in range(2)}
    total = sum(helper(i) for i in range(2))
    print(numbers, mapping, unique, total)


if __name__ == "__main__":
    main()
