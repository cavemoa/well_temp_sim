from __future__ import annotations

from matplotlib.patches import Rectangle
import numpy as np

from welltempsim.domain import WellConstruction


def _half_width(x_scale: float, diameter_in: float) -> float:
    return diameter_in * x_scale / 2.0


def _add_centered_rect(axis, x_scale: float, diameter_in: float, top_m: float, bottom_m: float, **kwargs) -> None:
    scaled_width = diameter_in * x_scale
    axis.add_patch(
        Rectangle(
            (-scaled_width / 2.0, top_m),
            scaled_width,
            bottom_m - top_m,
            **kwargs,
        )
    )


def _add_annulus_band(
    axis,
    x_scale: float,
    inner_diameter_in: float,
    outer_diameter_in: float,
    top_m: float,
    bottom_m: float,
    **kwargs,
) -> None:
    if bottom_m <= top_m or outer_diameter_in <= inner_diameter_in:
        return

    inner_half_width = _half_width(x_scale, inner_diameter_in)
    outer_half_width = _half_width(x_scale, outer_diameter_in)
    band_width = outer_half_width - inner_half_width
    if band_width <= 0.0:
        return

    axis.add_patch(
        Rectangle(
            (-outer_half_width, top_m),
            band_width,
            bottom_m - top_m,
            **kwargs,
        )
    )
    axis.add_patch(
        Rectangle(
            (inner_half_width, top_m),
            band_width,
            bottom_m - top_m,
            **kwargs,
        )
    )


def _add_vertical_boundaries(
    axis,
    x_scale: float,
    diameter_in: float,
    top_m: float,
    bottom_m: float,
    **kwargs,
) -> None:
    if bottom_m <= top_m or diameter_in <= 0.0:
        return
    half_width = _half_width(x_scale, diameter_in)
    axis.plot([-half_width, -half_width], [top_m, bottom_m], **kwargs)
    axis.plot([half_width, half_width], [top_m, bottom_m], **kwargs)


def draw_well_schematic(axis, construction: WellConstruction, x_scale: float = 12.0) -> None:
    axis.clear()
    axis.set_title("Well Construction")
    axis.set_ylabel("Depth (m)")
    axis.grid(True, linestyle=":", alpha=0.55)

    construction_rows = construction.summary_rows()
    open_hole = construction.open_hole
    max_diameter = max(
        [open_hole.diameter_in]
        + [float(row["hole_diameter_in"]) for row in construction_rows]
        + [float(row["od_in"]) for row in construction_rows]
    )

    fill_segments: list[dict] = []
    hole_segments: list[dict] = []
    casing_segments: list[dict] = []
    labels: list[dict] = []

    for index, row in enumerate(construction_rows):
        outer_row = construction_rows[index - 1] if index > 0 else None
        outer_shoe = float(outer_row["shoe_depth_m"]) if outer_row is not None else 0.0
        outer_boundary_inside = (
            float(outer_row["id_in"]) if outer_row is not None else float(row["hole_diameter_in"])
        )
        shoe_depth = float(row["shoe_depth_m"])
        label_top = outer_shoe
        label_bottom = shoe_depth

        casing_segments.append(
            {
                "top": 0.0,
                "bottom": shoe_depth,
                "od_in": float(row["od_in"]),
                "id_in": float(row["id_in"]),
                "label_x": max(outer_boundary_inside, float(row["hole_diameter_in"])) * x_scale * 0.55,
                "label_y": 0.5 * (label_top + label_bottom),
                "label": f"{row['name']}\n{float(row['od_in']):.3f} in, {float(row['weight_lbft']):.1f} lb/ft",
            }
        )

        annulus_segments = []
        if outer_row is None:
            annulus_segments.append((0.0, shoe_depth, float(row["hole_diameter_in"]), True))
        else:
            if outer_shoe > 0.0:
                annulus_segments.append(
                    (0.0, min(outer_shoe, shoe_depth), float(outer_row["id_in"]), False)
                )
            if shoe_depth > outer_shoe:
                annulus_segments.append(
                    (outer_shoe, shoe_depth, float(row["hole_diameter_in"]), True)
                )

        for seg_top, seg_bottom, outer_diameter_in, is_open_hole in annulus_segments:
            if seg_bottom <= seg_top:
                continue
            if is_open_hole:
                hole_segments.append(
                    {"top": seg_top, "bottom": seg_bottom, "diameter_in": outer_diameter_in}
                )

            cement_top = float(row["cement_top_m"])
            fill_above_cement = str(row.get("fill_above_cement", "water"))
            if cement_top <= seg_top:
                fill_segments.append(
                    {
                        "top": seg_top,
                        "bottom": seg_bottom,
                        "inner_diameter_in": float(row["od_in"]),
                        "diameter_in": outer_diameter_in,
                        "kind": "cement",
                    }
                )
            elif cement_top < seg_bottom:
                fill_segments.append(
                    {
                        "top": seg_top,
                        "bottom": cement_top,
                        "inner_diameter_in": float(row["od_in"]),
                        "diameter_in": outer_diameter_in,
                        "kind": fill_above_cement,
                    }
                )
                fill_segments.append(
                    {
                        "top": cement_top,
                        "bottom": seg_bottom,
                        "inner_diameter_in": float(row["od_in"]),
                        "diameter_in": outer_diameter_in,
                        "kind": "cement",
                    }
                )
            else:
                fill_segments.append(
                    {
                        "top": seg_top,
                        "bottom": seg_bottom,
                        "inner_diameter_in": float(row["od_in"]),
                        "diameter_in": outer_diameter_in,
                        "kind": fill_above_cement,
                    }
                )

    if open_hole.bottom_depth_m > open_hole.top_depth_m:
        hole_segments.append(
            {
                "top": open_hole.top_depth_m,
                "bottom": open_hole.bottom_depth_m,
                "diameter_in": open_hole.diameter_in,
            }
        )
        labels.append(
            {
                "x": open_hole.diameter_in * x_scale * 0.60,
                "y": 0.5 * (open_hole.top_depth_m + open_hole.bottom_depth_m),
                "text": f"Open hole\n{open_hole.diameter_in:.3f} in bit",
            }
        )

    fill_style = {
        "cement": {"facecolor": "#d7ccc8", "edgecolor": "none", "alpha": 0.90},
        "water": {"facecolor": "#cfe8ff", "edgecolor": "none", "alpha": 0.90},
    }
    for segment in fill_segments:
        _add_annulus_band(
            axis,
            x_scale,
            segment["inner_diameter_in"],
            segment["diameter_in"],
            segment["top"],
            segment["bottom"],
            **fill_style[segment["kind"]],
        )

    for segment in hole_segments:
        _add_vertical_boundaries(
            axis,
            x_scale,
            segment["diameter_in"],
            segment["top"],
            segment["bottom"],
            linestyle=":",
            linewidth=1.0,
            color="#424242",
        )

    for segment in casing_segments:
        _add_annulus_band(
            axis,
            x_scale,
            segment["id_in"],
            segment["od_in"],
            segment["top"],
            segment["bottom"],
            facecolor="white",
            edgecolor="black",
            linewidth=1.4,
        )
        _add_vertical_boundaries(
            axis,
            x_scale,
            segment["id_in"],
            segment["top"],
            segment["bottom"],
            linestyle="--",
            linewidth=0.9,
            color="#607d8b",
        )
        labels.append(
            {
                "x": segment["label_x"],
                "y": segment["label_y"],
                "text": segment["label"],
            }
        )

    for label in labels:
        axis.text(
            label["x"],
            label["y"],
            label["text"],
            fontsize=7.5,
            va="center",
            ha="left",
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 1.2},
        )

    axis.set_ylim(construction.total_depth_m, 0.0)
    x_limit = 20.0 * x_scale
    axis.set_xlim(-x_limit, x_limit)
    ticks = np.arange(-20.0, 20.1, 5.0) * x_scale
    axis.set_xticks(ticks)
    axis.set_xticklabels([f"{abs(tick) / x_scale:.1f}" for tick in ticks])
    axis.set_xlabel("Diameter (in)")
