"""Camera position from an M2_CAMLOG file (src/main.c): per frame, the 12 floats of the Model 2 view matrix
(m[0..8] 3x3, m[9..11] translation). Prints the frame, both candidate camera positions (-R^T t and -R t) and the
step length per frame for each, so the convention that gives a smooth path can be picked from the data."""
import sys


def main():
    prev = [None, None]
    every = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    for line in open(sys.argv[1]):
        p = line.split()
        if len(p) < 13:
            continue
        f = int(p[0])
        m = [float(x) for x in p[1:13]]
        r = [m[0:3], m[3:6], m[6:9]]   # r[i] = row i as stored (m0 m1 m2 / m3 m4 m5 / m6 m7 m8)
        t = m[9:12]
        a = [-(r[0][j] * t[0] + r[1][j] * t[1] + r[2][j] * t[2]) for j in range(3)]   # -R^T t
        b = [-(r[i][0] * t[0] + r[i][1] * t[1] + r[i][2] * t[2]) for i in range(3)]   # -R t
        steps = []
        for k, c in enumerate((a, b)):
            steps.append(sum((c[j] - prev[k][j]) ** 2 for j in range(3)) ** 0.5 if prev[k] else 0.0)
            prev[k] = c
        if f % every == 0:
            print('%d  A %10.2f %10.2f %10.2f step %7.2f   B %10.2f %10.2f %10.2f step %7.2f' % (f, *a, steps[0], *b, steps[1]))


main()
