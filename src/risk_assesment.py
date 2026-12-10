# -*- coding: utf-8 -*-
"""
# Project: MIRACA
# License: MIT License
# Copyright (c) 2026 miracaEU Contributors
# See LICENSE file for details.
"""

import os
import pandas as pd
import glob
import matplotlib.pyplot as plt

# Get the current working directory
current_folder = os.getcwd()


def _base_line_outages(net):
    """Lines already out of operation in the base model (see load_network)."""
    return net.get("base_outages", {}).get("line", [])


def _cut_off_buses(net):
    """
    Buses out of service or cut off from all supply by the hazard.

    A bus counts as cut off if the last power flow left it without a solved
    voltage (the same rule the maps use). Buses already unsupplied in the base
    model (``net["base_outages"]``) are not counted.
    """
    cut_off = ~net.bus["in_service"].astype(bool)
    if not net.res_bus.empty and "vm_pu" in net.res_bus.columns:
        cut_off |= net.res_bus["vm_pu"].reindex(net.bus.index).isna()
    base_buses = net.get("base_outages", {}).get("bus", [])
    return net.bus.index[cut_off].difference(base_buses)


def _cut_off_elements(df, buses):
    """Rows of a load/gen table that are out of service or sit on ``buses``."""
    return df[~df["in_service"].astype(bool) | df["bus"].isin(buses)]


""" 1. Display results """


def case_study_results(analysis=None, file_name=None, verbose=True, reference_file=None):
    """
    Load and summarize DC OPF case study results.

    Parameters
    ----------
    analysis : str or None
        One of {"lower", "middle", "upper", "all", "SPOF"} to load a specific
        file. If None or invalid, falls back to scanning all
        DC_OPF_results*.xlsx.
    file_name : str or None
        Results file to load directly (overrides ``analysis``).
    verbose : bool
        If True, print the summary.
    reference_file : str or None
        Results of the intact network over the same hours. If given, energy
        not supplied and indirect losses are reported as the difference, i.e.
        only what the hazard causes.

    Returns
    -------
    dict
        Total generator costs (million €), max line loading (%), indirect
        losses (million €) and energy not supplied (MWh).
    """

    # Map analysis keywords to filenames
    lookup = {
        "lower": "DC_OPF_results_lower_Sava.xlsx",
        "middle": "DC_OPF_results_middle_Sava.xlsx",
        "upper": "DC_OPF_results_upper_Sava.xlsx",
        "all": "DC_OPF_results_Sava_all.xlsx",
        "spof": "DC_OPF_results_SPOF.xlsx",
    }

    # Normalize argument
    chosen = str(analysis).lower() if analysis is not None else None
    if file_name is None and chosen in lookup:
        file_name = lookup[chosen]

    # --- CASE 1: Valid specific choice ---------------------------------------
    if file_name is not None:
        file_path = os.path.join(current_folder, file_name)

        if not os.path.exists(file_path):
            raise FileNotFoundError(
                f"Requested analysis='{analysis}', but file not found:\n  {file_path}"
            )

    # --- CASE 2: No / invalid argument → fallback to original behavior -------
    else:
        files = glob.glob(os.path.join(current_folder, "*DC_OPF_results*.xlsx"))

        if not files:
            raise FileNotFoundError(
                "No Excel files with 'DC_OPF_results' found in the folder."
            )

        # Use the first matching file (original behavior)
        file_path = files[0]

    dc_opf_results_df = pd.read_excel(file_path)

    def _energy_not_supplied(df):
        return df["total_load_ref (MW)"].sum() - df["total_load_res (MW)"].sum()

    # --- Summary ------------------------------------------------------------
    results = {
        "total_gen_costs": dc_opf_results_df["total_gen_costs (€)"].sum() / 1e6,
        "max_line_loading": dc_opf_results_df["max_line_loading (%)"].max(),
        "indirect_losses": dc_opf_results_df["indirect_losses (million €)"].sum(),
        "energy_not_supplied": _energy_not_supplied(dc_opf_results_df),
    }

    if reference_file is not None:
        reference_df = pd.read_excel(os.path.join(current_folder, reference_file))
        results["energy_not_supplied"] -= _energy_not_supplied(reference_df)
        results["indirect_losses"] -= reference_df["indirect_losses (million €)"].sum()

    if verbose:
        print(f"Case study results  ({os.path.basename(file_path)})")
        print(f"  Total generator costs : {results['total_gen_costs']:7.2f} million €")
        print(f"  Max line loading      : {results['max_line_loading']:7.2f} %")
        print(f"  Indirect losses       : {results['indirect_losses']:7.2f} million €")
        print(f"  Energy not supplied   : {results['energy_not_supplied']:7.2f} MWh")

    return results


""" 2 Check and save disconnected elements """


def disconnected_elements(
    net,
    verbose=True,
    save=True,
    file_name="Disconnected_elements_from_DC_OPF_results.xlsx",
):
    """
    Count (and optionally export) the buses, lines, loads and generators that
    are out of service or cut off from all supply by the hazard. Elements
    already out of operation in the base model (``net["base_outages"]``) are
    not counted.

    Returns
    -------
    dict
        Counts per element type and the names of the generators located on
        disconnected buses.
    """

    cut_off = _cut_off_buses(net)
    disconnected_buses = net.bus.loc[cut_off]
    disconnected_lines = net.line[~net.line["in_service"]].drop(
        index=_base_line_outages(net), errors="ignore"
    )
    disconnected_loads = _cut_off_elements(net.load, cut_off)
    disconnected_gens = _cut_off_elements(net.gen, cut_off)

    def _by_level(counts):
        """Compact ' (400 kV: 10, 110 kV: 5)' breakdown, high voltage first."""
        if counts.empty:
            return ""
        parts = ", ".join(
            f"{int(level)} kV: {cnt}"
            for level, cnt in counts.sort_index(ascending=False).items()
        )
        return f"  ({parts})"

    gens_on_dc_buses = net.gen[net.gen["bus"].isin(disconnected_buses.index)]
    gen_names = list(gens_on_dc_buses["name"].astype(str))

    if verbose:
        print("Disconnected elements:")
        print(f"  Buses : {len(disconnected_buses):3d}{_by_level(disconnected_buses['vn_kv'].value_counts())}")
        print(f"  Lines : {len(disconnected_lines):3d}{_by_level(disconnected_lines['voltage'].value_counts())}")
        print(f"  Loads : {len(disconnected_loads):3d}")
        print(f"  Gens  : {len(disconnected_gens):3d}")
        print(f"  Generators on disconnected buses: {', '.join(gen_names) if gen_names else 'none'}")

    # set save=False to avoid saving a list of the disconnected elements to Excel
    if save:
        # Build the export table (one row per disconnected element)
        frames = []
        for df, element_type in [
            (disconnected_buses, "bus"),
            (disconnected_lines, "line"),
            (disconnected_loads, "load"),
            (disconnected_gens, "gen"),
        ]:
            df = df.copy()
            df["element_type"] = element_type
            frames.append(df)
        combined_df = pd.concat(frames, ignore_index=True)
        combined_df.to_excel(file_name, index=False)

    return {
        "buses": len(disconnected_buses),
        "lines": len(disconnected_lines),
        "loads": len(disconnected_loads),
        "gens": len(disconnected_gens),
        "generators_on_disconnected_buses": gen_names,
    }


""" 3 Diagnostics of the disruption """


def disruption_diagnostics(net, verbose=True):
    """
    Share of the national total that is lost (load, generation, buses, lines).
    Includes elements cut off from all supply (see ``disconnected_elements``).

    Returns
    -------
    dict
        Percentages of load not supplied, generation lost, buses out, lines out.
    """

    cut_off = _cut_off_buses(net)
    results = {
        "load_pct": _cut_off_elements(net.load, cut_off).load_factor.sum() * 100,
        "gen_pct": _cut_off_elements(net.gen, cut_off).p_mw.sum()
        / net.gen.p_mw.sum()
        * 100,
        "bus_pct": len(cut_off) / len(net.bus) * 100,
        "line_pct": len(
            net.line[~net.line["in_service"]].drop(
                index=_base_line_outages(net), errors="ignore"
            )
        )
        / len(net.line)
        * 100,
    }

    if verbose:
        print("Systemic impact (share of national total):")
        print(f"  Load not supplied : {results['load_pct']:5.2f} %")
        print(f"  Generation lost   : {results['gen_pct']:5.2f} %")
        print(f"  Buses out         : {results['bus_pct']:5.2f} %")
        print(f"  Lines out         : {results['line_pct']:5.2f} %")

    return results


""" 4 One table for all scenarios """

# Rows of the scenario summary that hold whole numbers (shown without decimals)
COUNT_ROWS = ["Buses out", "Lines out", "Loads out", "Generators out"]


def scenario_summary(net, results_file, reference_file=None):
    """
    Combine the case-study, asset-level and systemic indicators of one
    scenario into a single Series (one table row per indicator).

    With ``reference_file`` (intact network, same hours), energy not supplied
    and indirect losses only include what the hazard causes.

    The names of the generators on disconnected buses are kept in
    ``summary.attrs["generators_on_disconnected_buses"]``.
    """
    case = case_study_results(
        file_name=results_file, verbose=False, reference_file=reference_file
    )
    elements = disconnected_elements(net, verbose=False)
    systemic = disruption_diagnostics(net, verbose=False)

    summary = pd.Series(
        {
            "Energy not supplied due to hazard [MWh]": case["energy_not_supplied"],
            "Indirect losses due to hazard [million €]": case["indirect_losses"],
            "Total generator costs [million €]": case["total_gen_costs"],
            "Max line loading [%]": case["max_line_loading"],
            "Load not supplied [% of national]": systemic["load_pct"],
            "Generation lost [% of national]": systemic["gen_pct"],
            "Buses out": elements["buses"],
            "Lines out": elements["lines"],
            "Loads out": elements["loads"],
            "Generators out": elements["gens"],
        },
        dtype=float,
    ).round(2)
    summary.attrs["generators_on_disconnected_buses"] = elements[
        "generators_on_disconnected_buses"
    ]
    return summary


def summary_table(results):
    """
    Display-ready table of one or more scenario summaries.

    ``results`` is a Series (one scenario) or a dict of Series / a DataFrame
    (several scenarios). Counts are shown as whole numbers, all other
    indicators with two decimals. Returns a pandas Styler; the numbers
    themselves stay available as ``.data``.
    """
    if isinstance(results, pd.Series):
        table = results.to_frame()
    else:
        table = pd.DataFrame(results)
    count_rows = [row for row in table.index if row in COUNT_ROWS]
    return table.style.format("{:.2f}").format(
        "{:.0f}", subset=pd.IndexSlice[count_rows, :]
    )


def compare_scenarios(results):
    """
    Side-by-side comparison of scenario summaries.

    Parameters
    ----------
    results : dict of {str: pd.Series}
        Scenario name -> output of ``scenario_summary`` / ``run_scenario``.

    Shows bar charts of energy not supplied and indirect losses, and returns
    the full comparison table (indicators as rows, scenarios as columns),
    formatted by ``summary_table``.
    """
    table = pd.DataFrame(results)

    panels = ["Energy not supplied due to hazard [MWh]", "Indirect losses due to hazard [million €]"]
    fig, axes = plt.subplots(1, len(panels), figsize=(12, 4))
    for ax, metric in zip(axes, panels):
        values = table.loc[metric]
        bars = ax.bar(values.index, values.values, width=0.55, color="#257de0")
        ax.bar_label(bars, fmt="%.2f", padding=3, color="#191919")
        ax.set_title(metric, fontsize=12)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e6e6e6")
        ax.set_axisbelow(True)
        ax.margins(y=0.15)
    fig.tight_layout()
    plt.show()

    return summary_table(table)
