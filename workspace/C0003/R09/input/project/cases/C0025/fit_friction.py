"""Compare Park Eq. 26 with digitized staggered-bank curves from Fig. 4 (1985)."""
import csv
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'out/C0025'
PARK = {
    1.25: (265.4245, 1.0482, 0.0807),
    1.50: (88.2236, 0.9708, 0.6381),
    2.00: (34.7886, 0.8717, 0.4948),
    2.50: (23.2426, 0.7993, 0.3159),
}
RE_BASE = 1.184 * 7.5 * 0.018 / 1.849e-5


def save_table(name, rows):
    with (OUTPUT / name).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def fit_offset(log_re, values, logarithmic):
    """Profile out scale in scale * (weight * exp(-power * log_re) + 1 - weight)."""
    power_bounds = (0.0, 4.0)
    weight_bounds = (0.0, 1.0)
    for iteration in range(6):
        powers = np.linspace(*power_bounds, 81)
        weights = np.linspace(*weight_bounds, 81)
        shape = 1 + weights[:, None] * np.expm1(-powers[:, None, None] * log_re)
        if logarithmic:
            scales = np.exp(np.log(values / shape).mean(axis=2))
            residual = np.log(shape * scales[:, :, None] / values)
        else:
            scales = (shape * values).sum(axis=2) / (shape ** 2).sum(axis=2)
            residual = shape * scales[:, :, None] - values
        loss = (residual ** 2).sum(axis=2)
        row, col = np.unravel_index(loss.argmin(), loss.shape)
        power = powers[row]
        weight = weights[col]
        scale = scales[row, col]
        step_power = 2 * (powers[1] - powers[0])
        step_weight = 2 * (weights[1] - weights[0])
        power_bounds = (max(0, power - step_power), min(4, power + step_power))
        weight_bounds = (max(0, weight - step_weight), min(1, weight + step_weight))
    return scale * weight * RE_BASE ** power, power, scale * (1 - weight)


def draw_panel(parts, index, pitch, reynolds, values, train, predict):
    left = 82 + 558 * (index % 2)
    top = 118 + 345 * (index // 2)

    def horizontal(number):
        return left + 472 * np.log(number / 1400) / np.log(33000 / 1400)

    def vertical(value):
        return top + 232 * (1.05 - value)

    parts.append(f'<text x="{left}" y="{top-14}" font-weight="bold">ST / D = {pitch:.2f}</text>')
    start = horizontal(RE_BASE / 2)
    width = horizontal(RE_BASE * 4 / 3) - start
    parts.append(f'<rect x="{start}" y="{top}" width="{width}" height="232" fill="#e1f3ef"/>')
    for tick in (0.1, 0.3, 0.5, 0.7, 0.9):
        level = vertical(tick)
        parts.append(f'<path d="M{left},{level}h472" stroke="#d0d9e4"/>')
        parts.append(f'<text x="{left-10}" y="{level+5}" text-anchor="end">{tick}</text>')
    for tick in (2000, 5000, 10000, 20000, 30000):
        parts.append(f'<text x="{horizontal(tick)}" y="{top+255}" text-anchor="middle">{tick//1000}k</text>')
    for key, color in [('Park', '#bd4526'), ('log_quadratic', '#00766b')]:
        grid = np.geomspace(reynolds[0], reynolds[-1], 180)
        coords = ' '.join(f'{horizontal(number):.2f},{vertical(value):.2f}' for number, value in zip(grid, predict(key, grid)))
        parts.append(f'<polyline points="{coords}" stroke="{color}" fill="none" stroke-width="2.6"/>')
    for number, value, fitted in zip(reynolds, values, train):
        fill = '#203452' if fitted else 'white'
        parts.append(f'<circle cx="{horizontal(number)}" cy="{vertical(value)}" r="3.6" fill="{fill}" stroke="#203452" stroke-width="1.5"/>')


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pixels = np.loadtxt(ROOT / 'data/C0025/figure4_pixels.csv', delimiter=',', skiprows=1)
    reynolds = 1000 * 10 ** ((pixels[:, 0] - 10) / 636)
    train = np.arange(len(reynolds)) % 2 == 0
    operating = (reynolds >= RE_BASE / 2) & (reynolds <= RE_BASE * 4 / 3)
    parameters = []
    errors = []
    points = []
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="770" font-family="Arial" font-size="16" fill="#203452">',
        '<rect width="1160" height="770" fill="white"/>',
        '<text x="52" y="36" font-size="24" font-weight="bold">Staggered banks   /   Pressure loss coefficient per row</text>',
        '<text x="52" y="68">Fig. 4:  ●   fit     ○   held out</text>',
        '<text x="300" y="68" fill="#00766b">Log-quadratic fit</text>',
        '<text x="485" y="68" fill="#bd4526">Park (2025), Eq. 26</text>',
        '<rect x="720" y="53" width="26" height="18" fill="#e1f3ef"/>',
        '<text x="756" y="68">AC-PARK operating range</text>',
        '<text transform="translate(21,420) rotate(-90)">f = ξ / χ</text>',
        '<text x="580" y="756" text-anchor="middle">Reynolds number based on gap velocity and diameter (log scale)</text>',
    ]
    for index, pitch in enumerate(PARK):
        values = 10 ** ((53 - pixels[:, index + 1]) / 641)
        log_re = np.log(reynolds / RE_BASE)
        coeff = np.polynomial.polynomial.polyfit(log_re[train], np.log(values[train]), 2)
        offset = {'Park': PARK[pitch]}
        for name, logarithmic in [('least_squares', False), ('log_least_squares', True)]:
            offset[name] = fit_offset(log_re[train], values[train], logarithmic)

        def predict(key, grid):
            if key == 'log_quadratic':
                return np.exp(np.polynomial.polynomial.polyval(np.log(grid / RE_BASE), coeff))
            if key == 'log_linear':
                return np.exp(np.interp(np.log(grid), np.log(reynolds[train]), np.log(values[train])))
            amplitude, exponent, constant = offset[key]
            return amplitude * grid ** (-exponent) + constant

        models = [*offset, 'log_quadratic', 'log_linear']
        for model in models:
            params = coeff if model == 'log_quadratic' else offset.get(model, ('', '', ''))
            parameters.append(dict(pitch=pitch, model=model, first=params[0], second=params[1],
                                   third=params[2], f_base=predict(model, RE_BASE)))
            difference = 100 * (predict(model, reynolds) / values - 1)
            for scope, mask in [('held_out', ~train), ('held_out_operating', ~train & operating),
                                ('all_operating', operating), ('all', np.ones_like(train))]:
                residual = difference[mask]
                errors.append(dict(pitch=pitch, model=model, scope=scope, count=len(residual),
                                   bias_pct=residual.mean(), mape_pct=np.abs(residual).mean(),
                                   max_abs_pct=np.abs(residual).max()))
        for number, value, fitted in zip(reynolds, values, train):
            point = dict(pitch=pitch, Re=number, fit=fitted, digitized=value)
            for model in models:
                point[model] = predict(model, number)
            points.append(point)
        draw_panel(parts, index, pitch, reynolds, values, train, predict)

    save_table('parameters.csv', parameters)
    save_table('errors.csv', errors)
    save_table('comparison.csv', points)
    parts.append('</svg>')
    (OUTPUT / 'comparison.svg').write_text('\n'.join(parts), encoding='utf-8')


if __name__ == '__main__':
    main()
