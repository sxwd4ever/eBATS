"""Select mass-first and fan-energy-first feasible points from the C0004 sweep."""
from pathlib import Path

import pandas as pd


def summarize_scan(table, directory, limits):
    feasible = table.loc[
        (table.Tmax_mission_C <= limits.maximum_temperature_C)
        & (table.DeltaT_mission_max_C <= limits.maximum_spread_K)
    ]
    records = []
    for ambient in sorted(table.T_air_in_C.unique()):
        candidates = feasible.loc[feasible.T_air_in_C == ambient]
        objectives = {
            'minimum_speed_then_mass': ['V_air_m_s', 'm_bottom_plate_kg'],
            'minimum_speed_then_mass_in_range': ['V_air_m_s', 'm_bottom_plate_kg'],
            'minimum_fan_energy': ['E_fan_cumulative_J'],
            'minimum_fan_power_law': ['E_fan_power_law_J'],
        }
        for name, columns in objectives.items():
            subset = candidates
            if name.endswith('_in_range'):
                subset = candidates.loc[candidates.pitch_method != 'extrapolated']
            record = dict(T_air_in_C=ambient, criterion=name, feasible_count=len(subset))
            if not subset.empty:
                record.update(subset.sort_values(columns).iloc[0].to_dict())
            records.append(record)
    result = pd.DataFrame(records)
    result.to_csv(Path(directory) / 'C0004R03_selection.csv', index=False)
    return result
