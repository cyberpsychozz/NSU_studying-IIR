
"""Метод ломаных и метод Ньютона для f(x) = x + x²/10 + sin(x)."""

import argparse
from dataclasses import dataclass
from heapq import heappop, heappush
from math import asin, ceil, cos, floor, isfinite, pi, sin


A, B, L = -10.0, 0.0, 2.0
EPSILONS = (1e-3, 1e-5)


def f(x: float) -> float:
    return x + x * x / 10 + sin(x)


def df(x: float) -> float:
    return 1 + x / 5 + cos(x)


def ddf(x: float) -> float:
    return 0.2 - sin(x)


@dataclass(frozen=True)
class BrokenLineStep:
    number: int
    x: float
    value: float
    best_x: float
    best_value: float
    lower_bound: float


@dataclass(frozen=True)
class BrokenLineResult:
    x: float
    value: float
    lower_bound: float
    steps: list[BrokenLineStep]


def _interval(left: float, f_left: float, right: float, f_right: float,
              lipschitz: float) -> tuple[float, float]:
    """Минимум двух опорных прямых и абсцисса их пересечения."""
    x = (left + right) / 2 + (f_left - f_right) / (2 * lipschitz)
    lower = (f_left + f_right - lipschitz * (right - left)) / 2
    return lower, x


def broken_line(eps: float, a: float = A, b: float = B,
                lipschitz: float = L, max_iterations: int = 1_000_000
                ) -> BrokenLineResult:
    """Глобальный поиск по нижней ломаной (алгоритм Пиявского–Шуберта).

    Каждому интервалу соответствует V-образная нижняя оценка функции.
    На очередной итерации исследуется самая низкая вершина этих оценок.
    """
    if not (a < b and eps > 0 and lipschitz > 0 and max_iterations > 0):
        raise ValueError("Требуется a < b, eps > 0, L > 0 и max_iterations > 0")

    fa, fb = f(a), f(b)
    best_x, best_value = min(((a, fa), (b, fb)), key=lambda pair: pair[1])
    lower, x = _interval(a, fa, b, fb, lipschitz)
    # (нижняя оценка, порядковый номер, левая точка, f(левая),
    #  правая точка, f(правая), новая пробная точка)
    heap = [(lower, 0, a, fa, b, fb, x)]
    serial = 0
    steps: list[BrokenLineStep] = []

    while best_value - heap[0][0] > eps:
        if len(steps) >= max_iterations:
            raise RuntimeError("Метод ломаных достиг лимита итераций")
        _, _, left, f_left, right, f_right, x = heappop(heap)
        if not left < x < right:
            raise ArithmeticError("Пробная точка неразличима с границей интервала")
        value = f(x)
        if value < best_value:
            best_x, best_value = x, value

        for l, fl, r, fr in ((left, f_left, x, value),
                             (x, value, right, f_right)):
            lower, candidate = _interval(l, fl, r, fr, lipschitz)
            serial += 1
            heappush(heap, (lower, serial, l, fl, r, fr, candidate))

        steps.append(BrokenLineStep(len(steps) + 1, x, value,
                                    best_x, best_value, heap[0][0]))

    return BrokenLineResult(best_x, best_value, heap[0][0], steps)


@dataclass(frozen=True)
class NewtonStep:
    number: int
    x: float
    value: float
    derivative: float
    second_derivative: float


@dataclass(frozen=True)
class NewtonResult:
    start: float
    x: float
    value: float
    kind: str
    status: str
    steps: list[NewtonStep]


def automatic_newton_starts(a: float = A, b: float = B) -> list[tuple[float, str]]:
    """Строит старты по интервалам монотонности f' и концам [a, b].

    Границы интервалов — корни f''(x) = 0. На каждом таком интервале
    f' монотонна, поэтому смена её знака означает ровно один корень.
    """
    if not a < b:
        raise ValueError("Требуется a < b")

    angle = asin(0.2)
    curvature_roots = []
    for k in range(floor((a - pi) / (2 * pi)) - 1,
                   ceil((b + pi) / (2 * pi)) + 2):
        for root in (angle + 2 * pi * k, pi - angle + 2 * pi * k):
            if a < root < b:
                curvature_roots.append(root)
    partition = [a, *sorted(curvature_roots), b]

    starts = [(a, "левая граница отрезка"),
              (b, "правая граница отрезка")]
    for left, right in zip(partition, partition[1:]):
        if df(left) * df(right) < 0:
            starts.append(((left + right) / 2,
                           f"середина [{left:.6f}, {right:.6f}], "
                           "где f' меняет знак"))
        elif df(left) == 0:
            starts.append((left, "граница: f'(x) = 0"))
    return sorted(set(starts), key=lambda item: item[0])


def newton(start: float, eps: float = 1e-10, a: float = A, b: float = B,
           max_iterations: int = 50) -> NewtonResult:
    """Классический Ньютон для f'(x)=0 с контролем выхода из [a,b]."""
    if not (a <= start <= b and eps > 0 and max_iterations > 0):
        raise ValueError("Требуется start в [a,b], eps > 0, max_iterations > 0")

    x = start
    steps: list[NewtonStep] = []
    status = "достигнут лимит итераций"
    for number in range(max_iterations + 1):
        gradient, curvature = df(x), ddf(x)
        steps.append(NewtonStep(number, x, f(x), gradient, curvature))
        if abs(gradient) <= eps:
            status = "f'(x) ≈ 0"
            break
        if number == max_iterations:
            break
        if abs(curvature) < 1e-12:
            status = "f''(x) ≈ 0: шаг не определён"
            break
        next_x = x - gradient / curvature
        if not isfinite(next_x) or not a <= next_x <= b:
            status = f"следующий шаг вышел из [{a:g}, {b:g}]: x = {next_x:.9f}"
            break
        x = next_x

    if status == "f'(x) ≈ 0":
        kind = "локальный минимум" if ddf(x) > 0 else (
            "локальный максимум" if ddf(x) < 0 else "вырожденная точка")
    else:
        kind = "нет найденной стационарной точки"
    return NewtonResult(start, x, f(x), kind, status, steps)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=("all", "broken", "newton"),
                        default="all", help="метод расчёта (по умолчанию: all)")
    parser.add_argument("--eps", type=float, action="append", metavar="EPS",
                        help="точность метода ломаных; можно указать несколько раз")
    parser.add_argument("--start", type=float, action="append", metavar="X0",
                        help="старт Ньютона; без этого ключа точки выбираются автоматически")
    parser.add_argument("--newton-eps", type=float, default=1e-10,
                        help="точность условия |f'(x)| <= eps для Ньютона")
    args = parser.parse_args(argv)
    epsilons = args.eps if args.eps is not None else EPSILONS
    if any(eps <= 0 for eps in epsilons) or args.newton_eps <= 0:
        parser.error("все значения точности должны быть положительными")
    if args.start is not None and any(not A <= x <= B for x in args.start):
        parser.error(f"все старты должны принадлежать [{A:g}, {B:g}]")

    print("f(x) = x + x²/10 + sin(x), x ∈ [-10, 0], L = 2")
    if args.method in ("all", "broken"):
        for eps in epsilons:
            result = broken_line(eps)
            print(f"\nМЕТОД ЛОМАНЫХ, eps = {eps:g}")
            print(f"{'№':>5} {'x':>15} {'f(x)':>15} {'лучший x':>15} "
                  f"{'лучшее f':>15} {'нижняя оценка':>17}")
            for step in result.steps:
                print(f"{step.number:5d} {step.x:15.9f} {step.value:15.9f} "
                      f"{step.best_x:15.9f} {step.best_value:15.9f} "
                      f"{step.lower_bound:17.9f}")
            print(f"Итераций: {len(result.steps)}, x_min ≈ {result.x:.10f}, "
                  f"f_min ≈ {result.value:.10f}")
            print(f"Гарантия по значению: {result.lower_bound:.10f} ≤ f_min ≤ "
                  f"{result.value:.10f}; зазор = "
                  f"{result.value - result.lower_bound:.3g}")

    if args.method in ("all", "newton"):
        print("\nМЕТОД НЬЮТОНА: решение f'(x) = 0 из разных начальных точек")
        if args.start is None:
            starts = automatic_newton_starts()
            print("Старты выбраны автоматически по смене знака f' "
                  "между корнями f'' и по границам отрезка.")
        else:
            starts = [(x, "задан пользователем") for x in args.start]
        for start, reason in starts:
            result = newton(start, eps=args.newton_eps)
            print(f"\nСтарт x₀ = {start:.9f} ({reason})")
            print(f"{'№':>4} {'x':>15} {'f(x)':>15} "
                  f"{"f'(x)":>15} {"f''(x)":>15}")
            for step in result.steps:
                print(f"{step.number:4d} {step.x:15.9f} {step.value:15.9f} "
                      f"{step.derivative:15.9f} {step.second_derivative:15.9f}")
            print(f"Итераций: {len(result.steps) - 1}; {result.status}; "
                  f"{result.kind}; x ≈ {result.x:.10f}, f(x) ≈ {result.value:.10f}")


if __name__ == "__main__":
    main()
