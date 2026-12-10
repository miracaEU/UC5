# -*- coding: utf-8 -*-
"""
# Project: MIRACA
# License: MIT License
# Copyright (c) 2026 miracaEU Contributors
# See LICENSE file for details.
"""
import os
import sys
import geopandas as gpd
import pandas as pd
import pandapower as pp
from pathlib import Path
from UC5_disruption_flooding_events import (
    targeted_disruption,
    plot_affected_regions,
    plot_historical_affected_regions,
    plot_disabled_elements,
    plot_power_flow_static,
    plot_disruption_impact,
    hazard_zone,
)
from pandapower.topology import unsupplied_buses
from time_series_calculations import time_series_calculations
from risk_assesment import scenario_summary
from settings import fix_geodata

if __name__ == "__main__":
    current_folder = Path(__file__).resolve().parent
    sys.path.append(str(current_folder))


""" Plotting historically affected regions """


def get_area(folder_basename, countries_to_filter):
    """Get disruption area geometry"""

    # Check if rivers_gdf is already in memory
    if "rivers_gdf" in globals():
        print("Using existing rivers_gdf from memory.")

    # If not in memory, check if it's cached on disk
    elif os.path.exists(f"{folder_basename}//inputs//geodata_files//rivers_sava_filtered.gpkg"):
        #print("Loading rivers_gdf from local cache...")
        rivers_gdf = gpd.read_file(
            f"{folder_basename}//inputs//geodata_files//rivers_sava_filtered.gpkg"
        )
    else:
        print("No data found. Move rivers_sava_filtered.gpkg to geodata_files.")
        sys.exit()

    sava_gdf = rivers_gdf[rivers_gdf["name"].str.lower() == "sava"]

    sava_lines = sava_gdf[sava_gdf.geometry.geom_type == "LineString"].copy()
    sava_lines.reset_index(drop=True, inplace=True)
    return sava_lines, rivers_gdf


def plot_regions(folder_basename, countries_to_filter):
    """Plot historically affected region"""
    sava_lines, rivers_gdf = get_area(folder_basename, countries_to_filter)

    target_rivers = [
        "sava",
        "tržiška bistrica",
        "kokra",
        "sora",
        "ljubljanica",
        "kamniška bistrica",
        "savinja",
        "mirna",
        "krka",
        "sotla",
    ]

    filtered_rivers_gdf = rivers_gdf[
        rivers_gdf["name"].str.lower().isin(target_rivers)
    ]

    filtered_rivers_gdf = filtered_rivers_gdf[
        filtered_rivers_gdf.geometry.geom_type == "LineString"
    ].copy()
    filtered_rivers_gdf.reset_index(drop=True, inplace=True)

    affected_polygons = plot_historical_affected_regions(
        filtered_rivers_gdf, countries_to_filter, "tributaries", show_plot=True
    )


def create_disruption(
    net,
    folder_basename,
    countries_to_filter,
    automatic=False,
    elements="nodes",
    region="upper",
    buffer=5,
    verbose=False,
    plot=False,
):
    """
    Simulates a disruption in a specified region of the power network.

    Parameters
    ----------
    net : pandapowerNet
        The Pandapower network object containing buses, loads, generators, and other elements.
    automatic : bool, optional
        If True, the disruption is generated automatically based on predefined function.
        If False, manual intervention or specification is required. Default is False.
    elements : str, optional
        The type of network elements to be affected by the disruption.
        Possible inputs: "nodes" or "generators". Default is "nodes".
    region : str, optional
        The geographical or logical region within the network where the disruption will occur.
        Possible inputs include "upper", "lower", "middle". Default is "upper".
    buffer : int or float, optional
        A numerical value representing the buffer zone around the region of disruption.
        This can be used to expand the affected area. Default is 5 (km).
    verbose : bool, optional
        If True, print the affected nodes and the new slack generator.
    plot : bool, optional
        If True, show the "affected regions and infrastructure" map.

    Returns
    -------
    GeoSeries or None
        The hazard footprint (region buffered by ``buffer``) in EPSG:4326, for
        plotting. The network is modified in-place. None if no disruption.
    """

    if automatic:
        disruption = "True"
    else:
        # Prompt the user for disruption event for case study scenario
        disruption = input(
            "Do you want to simulate the case study disruption (True/False): "
        )

    if disruption.lower() == "true":

        sava_lines, rivers_gdf = get_area(folder_basename, countries_to_filter)

        target_rivers = [
            "sava",
            "tržiška bistrica",
            "kokra",
            "sora",
            "ljubljanica",
            "kamniška bistrica",
            "savinja",
            "mirna",
            "krka",
            "sotla",
        ]

        filtered_rivers_gdf = rivers_gdf[
            rivers_gdf["name"].str.lower().isin(target_rivers)
        ]

        filtered_rivers_gdf = filtered_rivers_gdf[
            filtered_rivers_gdf.geometry.geom_type == "LineString"
        ].copy()
        filtered_rivers_gdf.reset_index(drop=True, inplace=True)

        affected_polygons = plot_historical_affected_regions(
            filtered_rivers_gdf, countries_to_filter, "tributaries"
        )

        """ x.2 Calling function - UC5 disruptions and importing targeted_disruption """
        if automatic:
            target_elements = elements
        else:
            # Chose targeted elements: nodes or generators
            target_elements = input(
                "Which elements to target in flooding event (generators/nodes): "
            )

        if (target_elements != "generators") & (target_elements != "nodes"):
            target_elements = "generators"

        if automatic:
            target_region = region
            target_buffer = buffer
        else:
            target_region = input(
                "Choose the target region in a major flooding event: (upper/middle/lower) or (all) for whole Sava River Corridor: "
            )
            target_buffer = float(
                input(
                    "Choose the target buffer zone in a major flooding event: (0.5/1/3/5) in km: "
                )
            )

        if target_region.lower() == "upper":
            region_geo = affected_polygons["Radovljica"]
        elif target_region.lower() == "middle":
            region_geo = affected_polygons["Litija"]
        elif target_region.lower() == "lower":
            region_geo = affected_polygons["Čatež ob Savi"]
        else:
            region_geo = sava_lines

        distruption = targeted_disruption(
            net=net,
            net_type="electrical",
            region_geo=region_geo,
            targeted_elements=target_elements,
            buffer=target_buffer * 1000,
            verbose=verbose,
        )

        affected_nodes_geodata = distruption[0]
        affected_connections_geodata = distruption[1]

        if plot:
            plot_affected_regions(
                net=net,
                place=sava_lines,
                nodes=affected_nodes_geodata,
                connections=affected_connections_geodata,
                countries=countries_to_filter,
                type_=target_elements,
            )

        """ x.3 Reasign the slack generator """
        if target_elements == "nodes":
            # Step 1: Get IDs of in-service buses
            in_service_buses = net.bus[net.bus["in_service"]].index

            # Step 2: Identify valid generators (connected to in-service buses)
            valid_gens = net.gen[net.gen["bus"].isin(in_service_buses)]

            # Step 3: Identify invalid generators (connected to out-of-service buses)
            invalid_gens = net.gen[~net.gen["bus"].isin(in_service_buses)]

            # Step 4: Set invalid generators to inactive and uncontrollable
            net.gen.loc[invalid_gens.index, ["in_service", "controllable"]] = [
                False,
                False,
            ]

            # Step 5: Find the best generator among valid ones
            if not valid_gens.empty:
                best_gen_idx = valid_gens["max_p_mw"].idxmax()
                best_gen = net.gen.loc[best_gen_idx]
                net.gen.at[best_gen_idx, "slack"] = True
                if verbose:
                    print(
                        f"Best generator index: {best_gen_idx}, max_p_mw: {best_gen['max_p_mw']}"
                    )
            else:
                print("No generators connected to in-service buses.")

            # Step 6: Identify invalid loads (connected to out-of-service buses)
            invalid_loads = net.load[~net.load["bus"].isin(in_service_buses)]

            # Step 7: Set invalid loads to inactive
            net.load.loc[invalid_loads.index, ["in_service"]] = [False]

        else:
            valid_gens = net.gen[net.gen.in_service]
            best_gen_idx = valid_gens["max_p_mw"].idxmax()
            best_gen = net.gen.loc[best_gen_idx]
            net.gen.at[best_gen_idx, "slack"] = True
            if verbose:
                print(
                    f"Best generator index: {best_gen_idx}, max_p_mw: {best_gen['max_p_mw']}"
                )

        return hazard_zone(region_geo, target_buffer * 1000)


""" Combine and export the disruption simulation results """


def combine_res_and_export(
    pf_results_before, pf_results_after, title, pd, load_profiles
):
    pf_results = (
        pd.concat([pf_results_before, pf_results_after], axis=0)
        .sort_values("time_step")
        .reset_index(drop=True)
    )

    # Reset index of load_profiles to make 'utc_timestamp' a column
    load_profiles_reset = load_profiles.reset_index()

    # Merge on matching dates
    merged_df = pd.merge(
        pf_results,
        load_profiles_reset,
        left_on="time_step",
        right_on="utc_timestamp",
        how="inner",  # or 'outer' if you want all dates
    )

    # Export results
    merged_df.to_excel(title, index=False)


# Flooding schedule per scenario: (first hour of the event in load_profiles,
# Sava region hit). "all" hits the three regions one after the other.
FLOOD_EVENTS = {
    "upper": [(36, "upper")],
    "middle": [(24, "middle")],
    "lower": [(48, "lower")],
    "all": [(12, "upper"), (24, "middle"), (48, "lower")],
}

FLOOD_OUTPUT_FILES = {
    "upper": "DC_OPF_results_upper_Sava.xlsx",
    "middle": "DC_OPF_results_middle_Sava.xlsx",
    "lower": "DC_OPF_results_lower_Sava.xlsx",
    "all": "DC_OPF_results_Sava_all.xlsx",
}

# Default hour at which the landslide (single point of failure) hits the
# substation when it is simulated on its own.
SPOF_START_HOUR = 36


def flood_start_hour(region):
    """Hour (index into load_profiles) at which the flood in ``region`` starts."""
    return FLOOD_EVENTS.get(region, FLOOD_EVENTS["all"])[0][0]


def _run_event_sequence(
    net,
    load_profiles,
    time_series_calculations,
    events,
    after_baseline=None,
    show_baseline=False,
    plot_impact=True,
    suptitle=None,
    show_power_flow=False,
):
    """
    Run the baseline, then apply each hazard event and continue the time series.

    Parameters
    ----------
    events : list of (int, callable)
        ``(start_hour, apply)`` pairs, sorted by hour. ``apply(net, hazards)``
        disables the affected elements and records what to draw in the
        ``hazards`` dict (keys ``flood_zones`` and ``landslide_buses``).
    after_baseline : callable, optional
        Called with ``net`` once the baseline period has been simulated.
    plot_impact : bool
        If True, map the change in line loading compared with the intact
        network.
    show_power_flow : bool
        If True, also map the rerouted power flow below the change map.

    The intact network is always simulated over the same hours as well, so
    that the impact of the hazard can be separated from what already happens
    without it (e.g. demand at buses that are unsupplied in the base model).

    Returns
    -------
    (pf_results_before, pf_results_after, pf_results_reference) : tuple
        ``pf_results_reference`` covers the same hours as
        ``pf_results_after``, for the network without the hazard.
    """
    first_start = events[0][0]

    pf_results_before = time_series_calculations(
        load_profiles[0:first_start], net, "DC OPF"
    )
    if after_baseline is not None:
        after_baseline(net)
    if show_baseline:
        plot_power_flow_static(net, title="Baseline power flow before interruption")

    # Snapshot of the intact network: the reference for the hazard impact.
    net_ref = net.deepcopy()

    hazards = {"flood_zones": [], "landslide_buses": []}
    pf_results_after = []
    for k, (start, apply_event) in enumerate(events):
        end = events[k + 1][0] if k + 1 < len(events) else None
        apply_event(net, hazards)
        pf_results_after.append(
            time_series_calculations(load_profiles[start:end], net, "DC OPF")
        )
    pf_results_after = (
        pd.concat(pf_results_after, axis=0)
        .sort_values("time_step")
        .reset_index(drop=True)
    )

    # Same hours, no hazard: removes the daily load cycle from the change.
    pf_results_reference = time_series_calculations(
        load_profiles[first_start:], net_ref, "DC OPF"
    )

    if plot_impact:
        last_hour = pd.Timestamp(load_profiles.index[-1])
        title = suptitle or "Network during the disruption"
        plot_disruption_impact(
            net,
            net_ref.res_line["loading_percent"],
            flood_zones=hazards["flood_zones"],
            landslide_buses=hazards["landslide_buses"],
            suptitle=f"{title} ({last_hour:%Y-%m-%d %H:%M} UTC)",
            show_power_flow=show_power_flow,
        )

    return pf_results_before, pf_results_after, pf_results_reference


def _export_with_reference(
    pf_results_before, pf_results_after, pf_results_reference, output_file, load_profiles
):
    """Export the scenario results and, next to them, the intact-network run."""
    combine_res_and_export(
        pf_results_before, pf_results_after, output_file, pd, load_profiles
    )
    combine_res_and_export(
        pf_results_before,
        pf_results_reference,
        reference_file_for(output_file),
        pd,
        load_profiles,
    )


def reference_file_for(output_file):
    """Name of the intact-network results that belong to ``output_file``."""
    return output_file.replace(".xlsx", "_reference.xlsx")


def run_predefined_simulation(
    net,
    folder_basename,
    countries_to_filter,
    pd,
    load_profiles,
    pf_res_plotly,
    time_series_calculations,
    regions="all",
    disrupted_node_names=None,
    show_baseline=False,
    plot_impact=True,
    output_file=None,
    verbose=False,
    suptitle=None,
    show_power_flow=False,
):
    """
    Flood one (or all) Sava regions, optionally together with a landslide.

    ``regions`` is "upper", "middle", "lower" or "all" (anything else is
    treated as "all"). ``disrupted_node_names`` are substations failed by a
    landslide at the same moment as the (first) flood. Results are exported to
    ``output_file`` (default: ``FLOOD_OUTPUT_FILES[regions]``).
    """
    if regions not in FLOOD_EVENTS:
        regions = "all"
    if output_file is None:
        output_file = FLOOD_OUTPUT_FILES[regions]

    def flood(region, with_landslide):
        def apply_event(net, hazards):
            zone = create_disruption(
                net,
                folder_basename,
                countries_to_filter,
                automatic=True,
                elements="nodes",
                region=region,
                buffer=5,
                verbose=verbose,
            )
            hazards["flood_zones"].append(zone)
            if with_landslide and disrupted_node_names is not None:
                # Optional manual node disruptions (by bus name), applied in
                # addition to the flooding disruption.
                apply_node_outage_by_name(net, disrupted_node_names, verbose=verbose)
                hazards["landslide_buses"] += _as_list(disrupted_node_names)

        return apply_event

    events = [
        (start, flood(region, with_landslide=(k == 0)))
        for k, (start, region) in enumerate(FLOOD_EVENTS[regions])
    ]

    pf_results_before, pf_results_after, pf_results_reference = _run_event_sequence(
        net,
        load_profiles,
        time_series_calculations,
        events,
        show_baseline=show_baseline,
        plot_impact=plot_impact,
        suptitle=suptitle,
        show_power_flow=show_power_flow,
    )

    _export_with_reference(
        pf_results_before,
        pf_results_after,
        pf_results_reference,
        output_file,
        load_profiles,
    )
    return pf_results_after


def _as_list(names):
    if names is None:
        return []
    if isinstance(names, str):
        return [names]
    return list(names)


def apply_node_outage_by_name(net, node_names, verbose=False):
    """
    Disables one or more buses by their names and updates connected elements.
    This mirrors the logic you use after a node-based flooding disruption
    (e.g., deactivating generators/loads on out-of-service buses and reassigning a slack generator).

    Parameters
    ----------
    net : pandapowerNet
        The pandapower network
    node_names : str | list[str] | None
        One or multiple bus names to disable. Case-insensitive.
    verbose : bool
        If True, prints what was disabled and replacement slack info.
    """
    if node_names is None:
        return

    # Normalize to list
    if isinstance(node_names, str):
        node_names = [node_names]
    else:
        try:
            node_names = list(node_names)
        except TypeError:
            node_names = [node_names]

    if not node_names:
        return

    # Ensure the 'name' column exists
    if "name" not in net.bus.columns:
        raise ValueError("net.bus has no 'name' column to match bus names against.")

    # Case-insensitive matching
    wanted = {str(n).lower() for n in node_names}
    mask = net.bus["name"].astype(str).str.lower().isin(wanted)
    target_buses = net.bus.index[mask]

    if len(target_buses) == 0:
        if verbose:
            print(f"[apply_node_outage_by_name] No buses found with names: {node_names}")
        return

    # Disable the target buses
    net.bus.loc[target_buses, "in_service"] = False


    # Recompute in-service buses after disabling
    in_service_buses = set(net.bus.index[net.bus["in_service"]])

    # Helper to deactivate single-bus elements
    def _deactivate_single_bus_elements(df_name, also_set=None):
        if not hasattr(net, df_name):
            return
        df = getattr(net, df_name)
        if "bus" not in df.columns:
            return
        invalid = df.index[~df["bus"].isin(in_service_buses)]
        if len(invalid):
            df.loc[invalid, "in_service"] = False
            if also_set:
                for col, val in also_set.items():
                    if col in df.columns:
                        df.loc[invalid, col] = val

    # Helper to deactivate two-bus elements (lines) or transformers
    def _deactivate_two_bus_elements(df_name, bus_cols):
        if not hasattr(net, df_name):
            return
        df = getattr(net, df_name)
        if not all(col in df.columns for col in bus_cols):
            return
        invalid = df.index[~df[bus_cols[0]].isin(in_service_buses) |
                           ~df[bus_cols[1]].isin(in_service_buses)]
        if len(invalid):
            df.loc[invalid, "in_service"] = False

    # Single-bus elements
    _deactivate_single_bus_elements("gen", also_set={"controllable": False})
    _deactivate_single_bus_elements("sgen")
    _deactivate_single_bus_elements("load")
    _deactivate_single_bus_elements("ward")
    _deactivate_single_bus_elements("xward")
    _deactivate_single_bus_elements("shunt")
    _deactivate_single_bus_elements("storage")
    _deactivate_single_bus_elements("ext_grid")  # slacks

    # Two-bus elements
    _deactivate_two_bus_elements("line", ["from_bus", "to_bus"])
    _deactivate_two_bus_elements("trafo", ["hv_bus", "lv_bus"])
    # For 3W transformers, you could disable if any of the three buses is down:
    if hasattr(net, "trafo3w"):
        df = net.trafo3w
        if all(col in df.columns for col in ["hv_bus", "mv_bus", "lv_bus"]):
            invalid = df.index[
                ~df["hv_bus"].isin(in_service_buses) |
                ~df["mv_bus"].isin(in_service_buses) |
                ~df["lv_bus"].isin(in_service_buses)
            ]
            if len(invalid):
                df.loc[invalid, "in_service"] = False

    # Reassign a slack generator like your existing pattern (when nodes are targeted)
    # 1) Get in-service buses again (post element updates)
    in_service_buses = net.bus[net.bus["in_service"]].index

    # 2) Valid generators = those on in-service buses
    if hasattr(net, "gen") and "bus" in net.gen.columns:
        valid_gens = net.gen[net.gen["bus"].isin(in_service_buses)]
        invalid_gens = net.gen[~net.gen["bus"].isin(in_service_buses)]
        if len(invalid_gens):
            net.gen.loc[invalid_gens.index, ["in_service", "controllable"]] = [False, False]

        # 3) Set new slack (your existing approach)
        if not valid_gens.empty:
            best_gen_idx = valid_gens["max_p_mw"].idxmax()
            # ensure 'slack' exists
            if "slack" not in net.gen.columns:
                net.gen["slack"] = False
            net.gen["slack"] = False
            net.gen.at[best_gen_idx, "slack"] = True
            if verbose:
                print(f"[apply_node_outage_by_name] New slack generator index: {best_gen_idx}, "
                      f"max_p_mw: {net.gen.at[best_gen_idx, 'max_p_mw']}")
        else:
            if verbose:
                print("[apply_node_outage_by_name] No generators connected to in-service buses.")

    # 4) Also deactivate loads on out-of-service buses (if any remain)
    if hasattr(net, "load") and "bus" in net.load.columns:
        invalid_loads = net.load[~net.load["bus"].isin(in_service_buses)]
        if len(invalid_loads):
            net.load.loc[invalid_loads.index, "in_service"] = False



def single_point_of_failure(
    net,
    folder_basename,
    countries_to_filter,
    pd,
    load_profiles,
    pf_res_plotly,
    time_series_calculations,
    regions="all",
    disrupted_node_names=None,
    show_baseline=False,
    plot_impact=True,
    output_file="DC_OPF_results_SPOF.xlsx",
    verbose=False,
    suptitle=None,
    show_power_flow=False,
    start_hour=SPOF_START_HOUR,
):
    """
    A landslide disables the substation(s) ``disrupted_node_names`` at hour
    ``start_hour``. ``regions`` is unused and kept for compatibility.
    """

    def landslide(net, hazards):
        # Optional manual node disruptions (by bus name)
        apply_node_outage_by_name(net, disrupted_node_names, verbose=verbose)
        hazards["landslide_buses"] += _as_list(disrupted_node_names)

    pf_results_before, pf_results_after, pf_results_reference = _run_event_sequence(
        net,
        load_profiles,
        time_series_calculations,
        [(start_hour, landslide)],
        show_baseline=show_baseline,
        plot_impact=plot_impact,
        suptitle=suptitle,
        show_power_flow=show_power_flow,
    )

    # Export resuts
    _export_with_reference(
        pf_results_before,
        pf_results_after,
        pf_results_reference,
        output_file,
        load_profiles,
    )
    return pf_results_after


def enable_all_elements(net, verbose=True):
    """
    Enables all nodes (buses) and all edges (lines, transformers),
    as well as loads, generators, and all other elements in a pandapower network.
    """
    # 1. Enable all buses (nodes)
    if verbose: 
        net.bus["in_service"] = True

    # 2. Enable all lines (edges)
    if verbose: 
        net.line["in_service"] = True

    # 3. Enable all transformers
    if hasattr(net, "trafo"):
        if verbose: 
            net.trafo["in_service"] = True

    if hasattr(net, "trafo3w"):
        if verbose:     
            net.trafo3w["in_service"] = True

    # 4. Enable all loads & generation units
    if hasattr(net, "load"):
        net.load["in_service"] = True
    if hasattr(net, "sgen"):
        net.sgen["in_service"] = True
    if hasattr(net, "gen"):
        net.gen["in_service"] = True
    if hasattr(net, "ext_grid"):
        net.ext_grid["in_service"] = True
    if hasattr(net, "shunt"):
        net.shunt["in_service"] = True
    if hasattr(net, "storage"):
        net.storage["in_service"] = True


""" Notebook-level helpers: one call per scenario """


def load_network(folder_basename):
    """Load the intact UC5 pandapower network and prepare its geodata.

    Elements that are already out of operation in the base model are recorded
    with ``mark_base_outages``, so maps and indicators can tell them apart
    from the elements lost to a hazard.
    """
    net = pp.from_pickle(
        os.path.join(folder_basename, "inputs", "pickle_files", "uc5_network.p")
    )
    fix_geodata(net)
    mark_base_outages(net)
    return net


def mark_base_outages(net):
    """
    Record which elements are out of operation before any hazard.

    The UC5 base model has lines switched off (``in_service=False``) without
    any status information, and some buses are left without supply as a
    result. They are stored in ``net["base_outages"]``:
    ``{"line": [...], "bus": [...]}``.
    """
    net["base_outages"] = {
        "line": list(net.line.index[~net.line["in_service"].astype(bool)]),
        "bus": sorted(int(b) for b in unsupplied_buses(net)),
    }


def plot_baseline(net, load_profiles, n_hours=48):
    """
    Show the power flow of the intact network after ``n_hours`` of the period.

    Runs on a copy, so ``net`` itself is left untouched.
    """
    net_base = net.deepcopy()
    time_series_calculations(load_profiles[0:n_hours], net_base, "DC OPF")
    hour = pd.Timestamp(load_profiles.index[n_hours - 1])
    plot_power_flow_static(
        net_base,
        title=f"Baseline power flow in the intact network ({hour:%Y-%m-%d %H:%M} UTC)",
    )


def run_scenario(
    name,
    folder_basename,
    load_profiles,
    flood_region=None,
    failed_substation=None,
    countries_to_filter="SI",
    verbose=False,
    show_power_flow=False,
    event_hour=None,
):
    """
    Run one hazard scenario on a freshly loaded network and summarise it.

    Parameters
    ----------
    name : str
        Scenario label, used as figure title and table column.
    flood_region : str, optional
        "upper", "middle", "lower" or "all" to flood that part of the Sava.
    failed_substation : str or list of str, optional
        Substation(s) disabled by a landslide. Combined with ``flood_region``
        this gives the compound scenario.
    show_power_flow : bool
        If True, also show the map of the rerouted power flow (bus voltage
        and line loading) below the map of the change in line loading.
    event_hour : int, optional
        Hour at which a landslide on its own hits (default
        ``SPOF_START_HOUR``). Use ``flood_start_hour(region)`` to let it hit
        at the same moment as the flood it is compared with. Floods always
        follow ``FLOOD_EVENTS``.

    Returns
    -------
    pd.Series
        Key indicators (see ``risk_assesment.scenario_summary``).
    """
    if flood_region is None and failed_substation is None:
        raise ValueError("Give a flood_region, a failed_substation or both.")

    net = load_network(folder_basename)
    args = (
        net,
        folder_basename,
        countries_to_filter,
        pd,
        load_profiles,
        None,  # pf_res_plotly (interactive plot not used)
        time_series_calculations,
    )

    if flood_region is None:
        output_file = "DC_OPF_results_SPOF.xlsx"
        single_point_of_failure(
            *args,
            disrupted_node_names=failed_substation,
            output_file=output_file,
            verbose=verbose,
            suptitle=name,
            show_power_flow=show_power_flow,
            start_hour=SPOF_START_HOUR if event_hour is None else event_hour,
        )
    else:
        region = flood_region if flood_region in FLOOD_EVENTS else "all"
        output_file = FLOOD_OUTPUT_FILES[region]
        if failed_substation is not None:
            output_file = output_file.replace("DC_OPF_results_", "DC_OPF_results_compound_")
        run_predefined_simulation(
            *args,
            regions=region,
            disrupted_node_names=failed_substation,
            output_file=output_file,
            verbose=verbose,
            suptitle=name,
            show_power_flow=show_power_flow,
        )

    summary = scenario_summary(net, output_file, reference_file_for(output_file))
    summary.name = name
    gens = summary.attrs.get("generators_on_disconnected_buses", [])
    print(f"Generators on disconnected buses: {', '.join(gens) if gens else 'none'}")
    return summary
