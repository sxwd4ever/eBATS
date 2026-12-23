"""Read an existing Excel heat source using an independent mission definition."""
from pathlib import Path
from types import SimpleNamespace
import json
import numpy as np
from openpyxl import load_workbook


from .config_io import project_root, referenced_file


def mission_files(root, task):
    definition = referenced_file(root, task['definition_file'])
    data = json.loads(definition.read_text(encoding='utf-8'))
    heat = referenced_file(root, data['heat_source']['file'])
    return definition, heat


def load_excel_mission(root, task):
    definition, heat_file = mission_files(root, task)
    d = json.loads(definition.read_text(encoding='utf-8'))
    if d['format_version'] != '1.0.0' or d['terminal_policy'] != 'hold_last':
        raise ValueError('Unsupported mission definition/terminal policy')
    source = d['heat_source']
    if source['unit'] != 'W/cell':
        raise ValueError('Excel heat must be W/cell')
    dt = source['sample_period_s']
    duration = d['duration_s']
    if isinstance(dt, bool) or isinstance(duration, bool):
        raise ValueError('Mission sampling must be numeric')
    if not np.isfinite([dt, duration]).all() or dt <= 0 or duration <= 0:
        raise ValueError('Invalid mission duration/sample period')
    count = round(duration / dt)
    if not np.isclose(duration / dt, count, rtol=0, atol=1e-12):
        raise ValueError('Duration must be an integer number of samples')

    workbook = load_workbook(heat_file, read_only=True, data_only=True)
    try:
        sheet = workbook[source['sheet']]
        rows = sheet.iter_rows(values_only=True)
        headers = next(rows)
        if headers.count(source['column']) != 1:
            raise ValueError('Missing or duplicate Excel heat column')
        column = headers.index(source['column'])
        values = [row[column] for row in rows]
    finally:
        workbook.close()
    while values and values[-1] is None:
        values.pop()
    if len(values) != count:
        raise ValueError(f'Excel heat needs {count} interval samples, got {len(values)}')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise ValueError('Excel heat contains a blank or nonnumeric sample')
    q = np.asarray(values, dtype=float)
    if not np.isfinite(q).all() or np.any(q < 0):
        raise ValueError('Excel heat must be finite and nonnegative')
    time = np.arange(count + 1, dtype=float) * dt
    heat = np.r_[q, q[-1]]

    profile = d['speed_profile']
    knots = np.asarray(profile['time_s'], dtype=float)
    speeds = np.asarray(profile['speed_m_s'], dtype=float)
    if profile['interpolation'] != 'linear':
        raise ValueError('Unsupported speed interpolation')
    if knots.ndim != 1 or speeds.ndim != 1 or len(knots) < 2 or len(knots) != len(speeds):
        raise ValueError('Invalid speed profile arrays')
    if not np.isfinite(knots).all() or not np.isfinite(speeds).all():
        raise ValueError('Nonfinite speed profile')
    if knots[0] != 0 or knots[-1] != duration or np.any(np.diff(knots) <= 0) or np.any(speeds < 0):
        raise ValueError('Invalid speed profile time coverage or speed')
    speed = np.interp(time, knots, speeds)
    return SimpleNamespace(time=time, heat=heat, speed=speed)
