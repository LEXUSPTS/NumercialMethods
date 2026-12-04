import math
import nm_steps as S

ok = True
def t(name, fn):
    global ok
    try:
        r, st = fn()
        print("OK   %-10s шагов: %d" % (name, len(st)))
    except Exception as ex:
        ok = False
        print("FAIL %-10s %s: %s" % (name, type(ex).__name__, ex))

A = [[4, -1, 1], [2, 5, -2], [1, 2, 4]]; b = [12, 9, 1]
t("jacobi", lambda: S.jacobi_seidel(A, b))
t("seidel", lambda: S.jacobi_seidel(A, b, True))
T = [[2, -1, 0], [-1, 4, -1], [0, -1, 3]]; tb = [1, 2, 3]
t("progonka", lambda: S.progonka(T, tb))
pts = [(0, 1), (1, 3), (2, 7), (3, 13)]
t("lagrange", lambda: S.lagrange(pts, 1.5))
t("spline", lambda: S.spline(pts))
t("mnk", lambda: S.mnk(pts, 2))
t("ode", lambda: S.ode(lambda x, y: x + y, 1, 0, 1, 0.1))
t("golden", lambda: S.golden(lambda x: (x - 2) ** 2 + 1, 0, 4))
smp = [math.sin(2 * math.pi * 5 * i / 64) for i in range(64)]
t("fft", lambda: S.fft_steps(smp))
print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")