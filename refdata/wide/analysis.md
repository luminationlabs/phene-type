# Wide-corpus analysis — identity vs class norm vs style

46 faces, 168 measured properties.

| Style class | Faces |
| --- | --- |
| grotesque | 12 |
| humanist | 10 |
| geometric | 10 |
| serif | 14 |
| **total** | **46** |

| Verdict | Properties | Meaning |
| --- | --- | --- |
| INVARIANT | 9 | letter identity — the language must fix it |
| BANDED | 48 | class norm — expose as a class-level parameter |
| FREE | 111 | style — a free parameter |

## How to read the table

* `CV` is `sd / |mean|` over the whole corpus. It is **not** the
  deciding statistic on its own: several properties are residuals whose
  correct value is zero, and CV explodes there even when every face agrees.
* `range` is `max - min`; `tol` is the absolute tolerance for that
  measure's unit (0.030 of a reference length, 0.100 for a stroke ratio,
  3 degrees, 15 per-mille). A property whose whole range fits inside `tol`
  is INVARIANT whatever its CV; a property with CV < 0.05 also needs its
  range inside 2x`tol` and no class mean more than 8% off the grand mean.
* `eta2` is the fraction of total variance explained by style class.
  BANDED needs `eta2 >= 0.55`, within-class scatter under 70% of the
  overall scatter, and a between-class gap wider than `tol`.
* Angles (`*_angle_deg`) are the direction of the stroke's centreline
  measured counter-clockwise from the positive x-axis, travelling
  **upwards**. A forward-leaning stroke reads between 0 and 90; a
  back-leaning one, such as an S spine, reads between 90 and 180, so
  `S_spine_angle_deg` of 153 is 27 degrees of backward lean. No measure
  wraps across a quadrant boundary within the corpus, so the comparisons
  are valid as they stand.
* `lo@` / `hi@` name the faces at the extremes — the fastest way to see
  whether a wide range is a real spread or one outlier.

## Contradictions of the 3-font conclusions

face-76, face-77 and face-78 agree on each of these to within the
measure's tolerance — the test the `corpus` headers used to
call a number *structural*. A quarter or more of the wide corpus falls
outside the band those three define, so the agreement was a
neo-grotesque convention, not a letter fact.

| Property | 3-font band | corpus min–max | outside the band | verdict |
| --- | --- | --- | --- | --- |
| `one_width_over_cap_height` | 0.360 – 0.374 | 0.207 – 0.711 | 76% of faces | FREE |
| `six_terminal_height_over_ink_height` | 0.745 – 0.758 | 0.720 – 0.997 | 76% of faces | FREE |
| `M_diagonals_meet_over_cap_height` | 0.141 – 0.153 | 0.126 – 0.583 | 74% of faces | FREE |
| `nine_terminal_height_over_ink_height` | 0.241 – 0.259 | 0.000 – 0.280 | 74% of faces | FREE |
| `font_ascender_over_cap_height` | 1.000 – 1.003 | 1.000 – 1.182 | 72% of faces | FREE |
| `y_tail_left_travel_over_x_height` | 0.364 – 0.388 | 0.241 – 0.592 | 72% of faces | FREE |
| `K_joint_ink_trap_over_ink_width` | 0.304 – 0.319 | 0.131 – 0.363 | 70% of faces | FREE |
| `J_tail_left_reach_over_ink_width` | 0.759 – 0.786 | 0.323 – 0.844 | 67% of faces | BANDED |
| `y_width_over_x_height` | 0.914 – 0.933 | 0.812 – 1.202 | 65% of faces | BANDED |
| `e_aperture_upper_height_over_x_height` | 0.445 – 0.457 | 0.191 – 0.892 | 63% of faces | FREE |
| `nine_terminal_reach_over_ink_width` | 0.972 – 0.988 | 0.601 – 1.000 | 59% of faces | FREE |
| `E_mid_arm_reach_over_ink_width` | 0.919 – 0.937 | 0.690 – 0.955 | 57% of faces | BANDED |
| `K_joint_x_over_ink_width` | 0.471 – 0.481 | 0.294 – 0.556 | 54% of faces | FREE |
| `U_point_symmetry_defect` | 0.560 – 0.569 | 0.480 – 0.772 | 54% of faces | BANDED |
| `l_width_over_lc_stem` | 1.000 – 1.000 | 0.979 – 3.021 | 54% of faces | BANDED |
| `six_terminal_reach_over_ink_width` | 0.968 – 0.988 | 0.650 – 0.997 | 54% of faces | FREE |
| `A_apex_flat_over_cap_stem` | 1.197 – 1.273 | 0.146 – 1.430 | 52% of faces | FREE |
| `K_leg_angle_deg` | 54.251 – 54.749 | 42.540 – 59.918 | 52% of faces | FREE |
| `S_spine_angle_deg` | 156.014 – 157.773 | 142.089 – 160.019 | 52% of faces | BANDED |
| `l_foot_left_over_lc_stem` | 0.000 – 0.000 | -0.743 – 1.011 | 52% of faces | BANDED |
| `l_foot_right_over_lc_stem` | 0.000 – 0.000 | -0.010 – 1.856 | 52% of faces | FREE |
| `u_counter_width_over_ink_width` | 0.578 – 0.597 | 0.383 – 0.705 | 52% of faces | BANDED |
| `y_depth_over_x_height` | 0.381 – 0.410 | 0.311 – 0.711 | 52% of faces | FREE |
| `A_foot_gap_over_ink_width` | 0.655 – 0.669 | 0.198 – 0.756 | 50% of faces | BANDED |
| `M_vertex_over_cap_height` | 0.000 – 0.000 | -0.016 – 0.446 | 48% of faces | FREE |
| `font_descender_over_x_height` | 0.395 – 0.423 | 0.330 – 0.716 | 48% of faces | FREE |
| `s_spine_angle_deg` | 153.290 – 154.787 | 141.444 – 159.546 | 48% of faces | FREE |
| `u_mirror_symmetry_defect` | 0.159 – 0.171 | 0.002 – 0.851 | 48% of faces | FREE |
| `U_counter_width_over_ink_width` | 0.651 – 0.674 | 0.488 – 0.770 | 46% of faces | BANDED |
| `A_apex_flat_over_ink_width` | 0.169 – 0.188 | 0.019 – 0.230 | 43% of faces | FREE |
| `U_mirror_over_point_defect` | 0.002 – 0.011 | 0.000 – 0.715 | 43% of faces | BANDED |
| `e_bar_weight_over_lc_stem` | 0.794 – 0.844 | 0.339 – 0.933 | 43% of faces | BANDED |
| `J_depth_over_cap_height` | -0.027 – -0.013 | -0.454 – -0.009 | 41% of faces | FREE |
| `s_crown_over_spine` | 0.625 – 0.717 | 0.259 – 0.887 | 41% of faces | BANDED |
| `t_bar_weight_over_lc_stem` | 0.778 – 0.856 | 0.260 – 1.000 | 41% of faces | BANDED |
| `f_bar_weight_over_lc_stem` | 0.778 – 0.856 | 0.333 – 1.000 | 39% of faces | BANDED |
| `U_mirror_symmetry_defect` | 0.001 – 0.006 | 0.000 – 0.531 | 37% of faces | BANDED |
| `s_base_thickness_over_body_height` | 0.139 – 0.142 | 0.058 – 0.173 | 37% of faces | BANDED |
| `H_bar_weight_over_cap_stem` | 0.871 – 0.892 | 0.373 – 1.000 | 35% of faces | BANDED |
| `G_aperture_over_cap_height` | 0.162 – 0.184 | 0.130 – 0.262 | 35% of faces | FREE |
| `u_mirror_edge_residual_max_over_ink_width` | 0.106 – 0.133 | 0.002 – 0.256 | 35% of faces | FREE |
| `G_bar_left_over_ink_width` | 0.841 – 0.860 | 0.601 – 0.879 | 33% of faces | BANDED |
| `K_joint_height_over_body_height` | 0.567 – 0.596 | 0.499 – 0.622 | 33% of faces | FREE |
| `o_contrast_h_over_v` | 0.803 – 0.882 | 0.363 – 1.000 | 33% of faces | BANDED |
| `k_arm_angle_deg` | 44.543 – 45.805 | 39.565 – 60.345 | 33% of faces | FREE |
| `t_foot_right_over_ink_width` | 0.980 – 1.000 | 0.572 – 1.000 | 33% of faces | FREE |
| `three_upper_widest_v_over_ink_height` | 0.738 – 0.748 | 0.723 – 0.940 | 33% of faces | FREE |
| `A_bar_weight_over_cap_stem` | 0.806 – 0.874 | 0.373 – 1.000 | 30% of faces | BANDED |
| `E_midarm_weight_over_cap_stem` | 0.846 – 0.887 | 0.369 – 1.000 | 30% of faces | BANDED |
| `o_contrast_perp_thin_over_thick` | 0.798 – 0.880 | 0.279 – 0.990 | 30% of faces | BANDED |
| `n_junction_ratio` | 1.107 – 1.170 | 0.781 – 1.226 | 30% of faces | BANDED |
| `s_crown_thickness_over_body_height` | 0.137 – 0.144 | 0.061 – 0.173 | 30% of faces | BANDED |
| `font_ascender_over_em` | 0.716 – 0.728 | 0.678 – 0.830 | 28% of faces | FREE |
| `A_bar_centre_over_cap_height` | 0.335 – 0.357 | 0.237 – 0.481 | 26% of faces | FREE |
| `S_base_thickness_over_body_height` | 0.114 – 0.119 | 0.043 – 0.139 | 26% of faces | BANDED |
| `S_crown_thickness_over_body_height` | 0.113 – 0.117 | 0.042 – 0.139 | 26% of faces | BANDED |
| `font_cap_height_over_em` | 0.716 – 0.728 | 0.573 – 0.770 | 26% of faces | FREE |
| `o_counter_aspect_ratio` | 0.754 – 0.785 | 0.605 – 0.966 | 26% of faces | BANDED |

## Serif faces breaking a sans invariant

The three sans classes agree on these; the serif class does not. These
are scope notes for the description language: the invariant is real,
*for sans*.

`SERIF-BREAKS-SANS-INVARIANT` is the strict test — the sans range fits
inside 2.5 tolerances and the serif mean sits more than two tolerances
outside it. The longer `SERIF-OUTSIDE-SANS-RANGE` list below is the
criterion-free version: the *average* serif is more extreme than every
single sans face in the corpus.

| Property | sans mean | sans range | serif mean | gap | tol |
| --- | --- | --- | --- | --- | --- |
| `E_midarm_weight_over_cap_stem` | 0.867 | 0.240 | 0.543 | -0.325 | 0.100 |
| `G_bar_left_over_ink_width` | 0.843 | 0.070 | 0.726 | -0.117 | 0.030 |
| `E_top_arm_reach_over_ink_width` | 0.989 | 0.037 | 0.929 | -0.061 | 0.030 |
| `e_bar_centre_over_x_height` | 0.522 | 0.064 | 0.583 | +0.060 | 0.030 |

### Serif mean outside the entire sans range

| Property | sans min–max | serif mean | verdict |
| --- | --- | --- | --- |
| `S_spine_angle_deg` | 148.574 – 160.019 | 147.836 | BANDED |
| `l_foot_left_over_lc_stem` | -0.743 – 0.075 | 0.863 | BANDED |
| `a_spur_over_lc_stem` | 0.000 – 0.919 | 0.926 | BANDED |
| `u_mirror_over_point_defect` | 0.003 – 1.035 | 1.094 | BANDED |
| `U_mirror_over_point_defect` | 0.000 – 0.240 | 0.454 | BANDED |
| `O_contrast_perp_thin_over_thick` | 0.730 – 0.989 | 0.451 | BANDED |
| `A_foot_gap_over_ink_width` | 0.628 – 0.756 | 0.287 | BANDED |
| `O_contrast_h_over_v` | 0.730 – 1.000 | 0.468 | BANDED |
| `o_contrast_perp_thin_over_thick` | 0.721 – 0.990 | 0.453 | BANDED |
| `S_crown_over_spine` | 0.685 – 0.948 | 0.444 | BANDED |
| `four_diagonal_over_lc_stem` | 0.638 – 1.078 | 0.494 | BANDED |
| `o_contrast_h_over_v` | 0.727 – 1.000 | 0.473 | BANDED |
| `H_bar_weight_over_cap_stem` | 0.732 – 1.000 | 0.539 | BANDED |
| `s_crown_over_spine` | 0.625 – 0.887 | 0.418 | BANDED |
| `A_bar_weight_over_cap_stem` | 0.722 – 1.000 | 0.531 | BANDED |
| `U_mirror_symmetry_defect` | 0.000 – 0.132 | 0.315 | BANDED |
| `f_bar_weight_over_lc_stem` | 0.601 – 1.000 | 0.513 | BANDED |
| `M_width_over_cap_height` | 0.754 – 1.092 | 1.249 | BANDED |
| `t_bar_weight_over_lc_stem` | 0.644 – 1.000 | 0.534 | BANDED |
| `e_bar_weight_over_lc_stem` | 0.615 – 0.933 | 0.515 | BANDED |
| `J_tail_left_reach_over_ink_width` | 0.513 – 0.844 | 0.508 | BANDED |
| `u_counter_width_over_ink_width` | 0.537 – 0.704 | 0.443 | BANDED |
| `b_foot_spur_over_lc_stem` | 0.000 – 0.078 | 0.153 | FREE |
| `y_width_over_x_height` | 0.812 – 1.088 | 1.095 | BANDED |
| `c_aperture_over_x_height` | 0.259 – 0.492 | 0.248 | BANDED |
| `a_spur_over_ink_width` | 0.000 – 0.162 | 0.180 | BANDED |
| `e_aperture_upper_height_over_x_height` | 0.194 – 0.505 | 0.515 | FREE |
| `U_counter_width_over_ink_width` | 0.604 – 0.768 | 0.546 | BANDED |
| `C_aperture_over_cap_height` | 0.280 – 0.483 | 0.251 | BANDED |
| `u_point_symmetry_defect` | 0.337 – 0.822 | 0.327 | FREE |
| `e_terminal_reach_over_ink_width` | 0.804 – 0.995 | 0.766 | FREE |
| `O_thick_over_lc_stem` | 0.974 – 1.120 | 1.150 | BANDED |
| `o_thick_over_lc_stem` | 1.000 – 1.094 | 1.127 | BANDED |
| `S_upper_terminal_over_body_height` | 0.067 – 0.213 | 0.223 | BANDED |
| `font_descender_over_x_height` | 0.330 – 0.514 | 0.515 | FREE |
| `s_upper_terminal_over_body_height` | 0.074 – 0.195 | 0.228 | BANDED |
| `u_mirror_edge_residual_max_over_ink_width` | 0.002 – 0.186 | 0.194 | FREE |
| `A_bar_centre_over_cap_height` | 0.237 – 0.369 | 0.379 | FREE |
| `t_bar_left_over_ink_width` | 0.000 – 0.002 | 0.052 | FREE |
| `s_base_thickness_over_body_height` | 0.106 – 0.173 | 0.083 | BANDED |
| `s_crown_thickness_over_body_height` | 0.105 – 0.173 | 0.085 | BANDED |
| `S_crown_thickness_over_body_height` | 0.087 – 0.139 | 0.068 | BANDED |
| `S_base_thickness_over_body_height` | 0.087 – 0.139 | 0.069 | BANDED |
| `E_bot_arm_reach_over_ink_width` | 0.994 – 1.000 | 0.975 | FREE |

## Full verdict table

### Global proportions

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `font_ascender_over_cap_height` | 46 | 1.000 | 1.182 | 1.063 | 0.042 | 0.182 | 0.030 | 0.040 | 0.33 | 1.039 | 1.056 | 1.051 | 1.098 | **FREE** | CONTRADICTS-3FONT |
| `font_ascender_over_em` | 46 | 0.678 | 0.830 | 0.739 | 0.035 | 0.152 | 0.030 | 0.048 | 0.16 | 0.727 | 0.732 | 0.732 | 0.760 | **FREE** | CONTRADICTS-3FONT |
| `font_cap_height_over_em` | 46 | 0.573 | 0.770 | 0.696 | 0.034 | 0.197 | 0.030 | 0.049 | 0.01 | 0.701 | 0.694 | 0.697 | 0.693 | **FREE** | CONTRADICTS-3FONT |
| `font_cap_stem_over_lc_stem` | 46 | 0.999 | 1.250 | 1.056 | 0.052 | 0.251 | 0.100 | 0.049 | 0.27 | 1.052 | 1.041 | 1.024 | 1.094 | **FREE** |  |
| `font_cap_stem_pm` | 46 | 70.0 | 112.5 | 89.3 | 10.4 | 42.5 | 15.0 | 0.116 | 0.16 | 88.9 | 88.2 | 83.3 | 94.8 | **FREE** |  |
| `font_descender_over_em` | 46 | 0.171 | 0.312 | 0.226 | 0.029 | 0.141 | 0.030 | 0.130 | 0.31 | 0.207 | 0.220 | 0.224 | 0.249 | **FREE** |  |
| `font_descender_over_x_height` | 46 | 0.330 | 0.716 | 0.453 | 0.078 | 0.386 | 0.030 | 0.173 | 0.33 | 0.400 | 0.435 | 0.445 | 0.515 | **FREE** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `font_lc_stem_over_x_height` | 46 | 0.131 | 0.196 | 0.168 | 0.015 | 0.066 | 0.030 | 0.089 | 0.20 | 0.163 | 0.167 | 0.161 | 0.178 | **FREE** |  |
| `font_lc_stem_pm` | 46 | 68.0 | 105.5 | 84.6 | 9.2 | 37.5 | 15.0 | 0.109 | 0.05 | 84.4 | 84.8 | 81.3 | 86.9 | **FREE** |  |
| `font_x_height_over_cap_height` | 46 | 0.620 | 0.786 | 0.724 | 0.035 | 0.166 | 0.030 | 0.049 | 0.14 | 0.739 | 0.730 | 0.724 | 0.706 | **FREE** |  |
| `font_x_height_over_em` | 46 | 0.405 | 0.555 | 0.504 | 0.035 | 0.150 | 0.030 | 0.069 | 0.10 | 0.518 | 0.506 | 0.505 | 0.489 | **FREE** |  |

Extremes: `font_ascender_over_cap_height` lo@face-07 hi@face-14; `font_ascender_over_em` lo@face-14 hi@face-39; `font_cap_height_over_em` lo@face-14 hi@face-39; `font_cap_stem_over_lc_stem` lo@face-32 hi@face-11; `font_cap_stem_pm` lo@face-60 hi@face-40; `font_descender_over_em` lo@face-58 hi@face-11; `font_descender_over_x_height` lo@face-41 hi@face-20; `font_lc_stem_over_x_height` lo@face-60 hi@face-34; `font_lc_stem_pm` lo@face-60 hi@face-43; `font_x_height_over_cap_height` lo@face-20 hi@face-57; `font_x_height_over_em` lo@face-20 hi@face-43

### Overshoot

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `font_overshoot_cap_top_over_cap_height` | 46 | 0.006 | 0.029 | 0.015 | 0.005 | 0.023 | 0.030 | 0.312 | 0.08 | 0.015 | 0.015 | 0.013 | 0.016 | **FREE** |  |
| `font_overshoot_lc_bottom_over_x_height` | 46 | 0.010 | 0.036 | 0.021 | 0.005 | 0.026 | 0.030 | 0.243 | 0.08 | 0.021 | 0.020 | 0.019 | 0.023 | **FREE** |  |
| `font_overshoot_lc_top_over_x_height` | 46 | 0.006 | 0.032 | 0.020 | 0.005 | 0.026 | 0.030 | 0.278 | 0.02 | 0.019 | 0.019 | 0.019 | 0.021 | **FREE** |  |
| `o_overshoot_top_over_x_height` | 46 | 0.007 | 0.032 | 0.020 | 0.005 | 0.025 | 0.030 | 0.278 | 0.02 | 0.019 | 0.019 | 0.019 | 0.021 | **FREE** |  |

Extremes: `font_overshoot_cap_top_over_cap_height` lo@face-05 hi@face-11; `font_overshoot_lc_bottom_over_x_height` lo@face-44 hi@face-20; `font_overshoot_lc_top_over_x_height` lo@face-15 hi@face-42; `o_overshoot_top_over_x_height` lo@face-15 hi@face-11

### Contrast and round strokes

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `O_thick_over_lc_stem` | 46 | 0.974 | 1.255 | 1.072 | 0.067 | 0.281 | 0.100 | 0.063 | 0.65 | 1.032 | 1.059 | 1.022 | 1.150 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `O_contrast_h_over_v` | 46 | 0.341 | 1.000 | 0.743 | 0.198 | 0.659 | 0.100 | 0.266 | 0.89 | 0.847 | 0.833 | 0.916 | 0.468 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `O_contrast_perp_thin_over_thick` | 46 | 0.298 | 0.989 | 0.735 | 0.204 | 0.691 | 0.100 | 0.277 | 0.89 | 0.843 | 0.825 | 0.912 | 0.451 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `o_contrast_h_over_v` | 46 | 0.363 | 1.000 | 0.726 | 0.182 | 0.637 | 0.100 | 0.250 | 0.89 | 0.824 | 0.799 | 0.889 | 0.473 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `o_contrast_perp_thin_over_thick` | 46 | 0.279 | 0.990 | 0.717 | 0.191 | 0.712 | 0.100 | 0.266 | 0.88 | 0.819 | 0.793 | 0.886 | 0.453 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `o_counter_aspect_ratio` | 46 | 0.605 | 0.966 | 0.766 | 0.095 | 0.360 | 0.100 | 0.124 | 0.76 | 0.761 | 0.755 | 0.907 | 0.678 | **BANDED** | CONTRADICTS-3FONT |
| `o_thick_over_lc_stem` | 46 | 1.000 | 1.207 | 1.058 | 0.058 | 0.207 | 0.100 | 0.055 | 0.66 | 1.026 | 1.041 | 1.016 | 1.127 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |

Extremes: `O_thick_over_lc_stem` lo@face-29 hi@face-20; `O_contrast_h_over_v` lo@face-11 hi@face-72; `O_contrast_perp_thin_over_thick` lo@face-11 hi@face-72; `o_contrast_h_over_v` lo@face-11 hi@face-72; `o_contrast_perp_thin_over_thick` lo@face-11 hi@face-72; `o_counter_aspect_ratio` lo@face-19 hi@face-52; `o_thick_over_lc_stem` lo@face-59 hi@face-20

### Bars and arms

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `A_bar_centre_over_cap_height` | 46 | 0.237 | 0.481 | 0.339 | 0.043 | 0.244 | 0.030 | 0.126 | 0.40 | 0.323 | 0.330 | 0.312 | 0.379 | **FREE** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `A_bar_weight_over_cap_stem` | 46 | 0.373 | 1.000 | 0.755 | 0.165 | 0.627 | 0.100 | 0.219 | 0.83 | 0.843 | 0.841 | 0.876 | 0.531 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `E_bot_arm_reach_over_ink_width` | 46 | 0.917 | 1.000 | 0.992 | 0.018 | 0.083 | 0.030 | 0.018 | 0.39 | 1.000 | 0.999 | 1.000 | 0.975 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `E_mid_arm_reach_over_ink_width` | 46 | 0.690 | 0.955 | 0.858 | 0.078 | 0.265 | 0.030 | 0.091 | 0.56 | 0.886 | 0.895 | 0.908 | 0.771 | **BANDED** | CONTRADICTS-3FONT |
| `E_midarm_centre_over_cap_height` | 46 | 0.500 | 0.543 | 0.513 | 0.009 | 0.043 | 0.030 | 0.017 | 0.09 | 0.509 | 0.514 | 0.514 | 0.515 | **INVARIANT** |  |
| `E_midarm_weight_over_cap_stem` | 46 | 0.369 | 1.000 | 0.769 | 0.169 | 0.631 | 0.100 | 0.219 | 0.81 | 0.860 | 0.851 | 0.892 | 0.543 | **BANDED** | CONTRADICTS-3FONT SERIF-BREAKS-SANS-INVARIANT SERIF-OUTSIDE-SANS-RANGE |
| `E_top_arm_reach_over_ink_width` | 46 | 0.873 | 1.000 | 0.971 | 0.034 | 0.127 | 0.030 | 0.035 | 0.69 | 0.987 | 0.987 | 0.994 | 0.929 | **BANDED** | SERIF-BREAKS-SANS-INVARIANT SERIF-OUTSIDE-SANS-RANGE |
| `H_bar_centre_over_cap_height` | 46 | 0.499 | 0.543 | 0.514 | 0.010 | 0.044 | 0.030 | 0.019 | 0.01 | 0.514 | 0.515 | 0.514 | 0.513 | **INVARIANT** |  |
| `H_bar_weight_over_cap_stem` | 46 | 0.373 | 1.000 | 0.776 | 0.171 | 0.627 | 0.100 | 0.221 | 0.86 | 0.867 | 0.867 | 0.907 | 0.539 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `e_bar_centre_over_x_height` | 46 | 0.500 | 0.673 | 0.541 | 0.040 | 0.173 | 0.030 | 0.074 | 0.54 | 0.517 | 0.536 | 0.514 | 0.583 | **FREE** | SERIF-BREAKS-SANS-INVARIANT SERIF-OUTSIDE-SANS-RANGE |
| `e_bar_weight_over_lc_stem` | 46 | 0.339 | 0.933 | 0.692 | 0.142 | 0.594 | 0.100 | 0.206 | 0.70 | 0.775 | 0.738 | 0.793 | 0.515 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `f_bar_centre_over_x_height` | 46 | 0.892 | 0.968 | 0.931 | 0.014 | 0.075 | 0.030 | 0.015 | 0.05 | 0.933 | 0.928 | 0.927 | 0.934 | **FREE** |  |
| `f_bar_weight_over_lc_stem` | 46 | 0.333 | 1.000 | 0.719 | 0.161 | 0.667 | 0.100 | 0.224 | 0.80 | 0.808 | 0.747 | 0.872 | 0.513 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `t_bar_centre_over_x_height` | 46 | 0.898 | 0.977 | 0.932 | 0.013 | 0.078 | 0.030 | 0.014 | 0.06 | 0.934 | 0.928 | 0.929 | 0.936 | **FREE** |  |
| `t_bar_height_over_x_height` | 46 | 0.550 | 0.900 | 0.864 | 0.070 | 0.350 | 0.030 | 0.082 | 0.05 | 0.877 | 0.881 | 0.860 | 0.843 | **FREE** |  |
| `t_bar_left_over_ink_width` | 46 | 0.000 | 0.301 | 0.016 | 0.061 | 0.301 | 0.030 | 3.840 | 0.16 | 0.000 | 0.000 | 0.000 | 0.052 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `t_bar_right_over_ink_width` | 46 | 0.456 | 1.000 | 0.939 | 0.116 | 0.544 | 0.030 | 0.124 | 0.20 | 0.982 | 0.963 | 0.971 | 0.861 | **FREE** |  |
| `t_bar_weight_over_lc_stem` | 46 | 0.260 | 1.000 | 0.727 | 0.157 | 0.740 | 0.100 | 0.217 | 0.74 | 0.803 | 0.754 | 0.877 | 0.534 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |

Extremes: `A_bar_centre_over_cap_height` lo@face-07 hi@face-11; `A_bar_weight_over_cap_stem` lo@face-40 hi@face-72; `E_bot_arm_reach_over_ink_width` lo@face-15 hi@face-02; `E_mid_arm_reach_over_ink_width` lo@face-39 hi@face-47; `E_midarm_centre_over_cap_height` lo@face-15 hi@face-30; `E_midarm_weight_over_cap_stem` lo@face-40 hi@face-72; `E_top_arm_reach_over_ink_width` lo@face-15 hi@face-07; `H_bar_centre_over_cap_height` lo@face-34 hi@face-30; `H_bar_weight_over_cap_stem` lo@face-40 hi@face-72; `e_bar_centre_over_x_height` lo@face-60 hi@face-20; `e_bar_weight_over_lc_stem` lo@face-40 hi@face-59; `f_bar_centre_over_x_height` lo@face-34 hi@face-40; `f_bar_weight_over_lc_stem` lo@face-40 hi@face-72; `t_bar_centre_over_x_height` lo@face-11 hi@face-40; `t_bar_height_over_x_height` lo@face-19 hi@face-01; `t_bar_left_over_ink_width` lo@face-02 hi@face-19; `t_bar_right_over_ink_width` lo@face-42 hi@face-02; `t_bar_weight_over_lc_stem` lo@face-67 hi@face-72

### S / s spine and symmetry

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `S_base_over_crown` | 46 | 0.972 | 1.061 | 1.002 | 0.016 | 0.089 | 0.100 | 0.016 | 0.09 | 1.002 | 0.996 | 0.998 | 1.008 | **INVARIANT** |  |
| `S_base_thickness_over_body_height` | 46 | 0.043 | 0.139 | 0.097 | 0.022 | 0.097 | 0.030 | 0.228 | 0.73 | 0.109 | 0.110 | 0.108 | 0.069 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `S_crown_over_spine` | 46 | 0.309 | 0.948 | 0.705 | 0.191 | 0.638 | 0.100 | 0.271 | 0.84 | 0.795 | 0.821 | 0.848 | 0.444 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `S_crown_thickness_over_body_height` | 46 | 0.042 | 0.139 | 0.097 | 0.022 | 0.096 | 0.030 | 0.230 | 0.74 | 0.109 | 0.111 | 0.108 | 0.068 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `S_mirror_symmetry_defect` | 46 | 0.376 | 0.727 | 0.559 | 0.100 | 0.351 | 0.030 | 0.178 | 0.48 | 0.465 | 0.629 | 0.520 | 0.617 | **FREE** |  |
| `S_point_over_mirror_defect` | 46 | 0.058 | 0.868 | 0.486 | 0.172 | 0.810 | 0.030 | 0.355 | 0.11 | 0.566 | 0.404 | 0.497 | 0.469 | **FREE** |  |
| `S_point_symmetry_defect` | 46 | 0.028 | 0.464 | 0.265 | 0.088 | 0.436 | 0.030 | 0.330 | 0.04 | 0.256 | 0.249 | 0.257 | 0.291 | **FREE** |  |
| `S_point_symmetry_edge_rms_over_ink_width` | 46 | 0.007 | 0.223 | 0.126 | 0.054 | 0.216 | 0.030 | 0.432 | 0.06 | 0.119 | 0.106 | 0.137 | 0.137 | **FREE** |  |
| `S_spine_angle_deg` | 46 | 142.1 | 160.0 | 152.7 | 4.7 | 17.9 | 3.0 | 0.031 | 0.56 | 155.7 | 152.8 | 156.1 | 147.8 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `S_spine_over_lc_stem` | 46 | 0.970 | 1.357 | 1.094 | 0.087 | 0.387 | 0.100 | 0.079 | 0.11 | 1.088 | 1.062 | 1.076 | 1.136 | **FREE** |  |
| `S_upper_terminal_over_body_height` | 45 | 0.067 | 0.315 | 0.159 | 0.059 | 0.249 | 0.030 | 0.370 | 0.55 | 0.150 | 0.118 | 0.125 | 0.223 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `s_base_over_crown` | 46 | 0.708 | 1.122 | 1.000 | 0.053 | 0.414 | 0.100 | 0.053 | 0.03 | 1.006 | 1.007 | 1.005 | 0.986 | **FREE** |  |
| `s_base_thickness_over_body_height` | 46 | 0.058 | 0.173 | 0.120 | 0.028 | 0.115 | 0.030 | 0.236 | 0.74 | 0.134 | 0.135 | 0.138 | 0.083 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `s_crown_over_spine` | 46 | 0.259 | 0.887 | 0.650 | 0.173 | 0.628 | 0.100 | 0.267 | 0.83 | 0.716 | 0.757 | 0.791 | 0.418 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `s_crown_thickness_over_body_height` | 46 | 0.061 | 0.173 | 0.119 | 0.027 | 0.112 | 0.030 | 0.224 | 0.76 | 0.133 | 0.134 | 0.137 | 0.085 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `s_mirror_symmetry_defect` | 46 | 0.357 | 0.677 | 0.523 | 0.093 | 0.320 | 0.030 | 0.178 | 0.48 | 0.437 | 0.590 | 0.485 | 0.575 | **FREE** |  |
| `s_point_over_mirror_defect` | 46 | 0.192 | 0.731 | 0.445 | 0.129 | 0.539 | 0.030 | 0.289 | 0.13 | 0.502 | 0.380 | 0.472 | 0.424 | **FREE** |  |
| `s_point_symmetry_defect` | 46 | 0.076 | 0.363 | 0.228 | 0.060 | 0.286 | 0.030 | 0.263 | 0.03 | 0.216 | 0.223 | 0.227 | 0.243 | **FREE** |  |
| `s_point_symmetry_edge_rms_over_ink_width` | 46 | 0.023 | 0.209 | 0.125 | 0.048 | 0.186 | 0.030 | 0.385 | 0.08 | 0.145 | 0.116 | 0.107 | 0.127 | **FREE** |  |
| `s_spine_angle_deg` | 46 | 141.4 | 159.5 | 151.5 | 4.8 | 18.1 | 3.0 | 0.031 | 0.52 | 154.4 | 152.0 | 154.5 | 146.6 | **FREE** | CONTRADICTS-3FONT |
| `s_spine_over_lc_stem` | 46 | 0.904 | 1.313 | 1.117 | 0.098 | 0.409 | 0.100 | 0.087 | 0.18 | 1.145 | 1.060 | 1.081 | 1.157 | **FREE** |  |
| `s_upper_terminal_over_body_height` | 44 | 0.074 | 0.350 | 0.166 | 0.052 | 0.276 | 0.030 | 0.314 | 0.56 | 0.148 | 0.132 | 0.147 | 0.228 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |

Extremes: `S_base_over_crown` lo@face-20 hi@face-42; `S_base_thickness_over_body_height` lo@face-11 hi@face-34; `S_crown_over_spine` lo@face-40 hi@face-72; `S_crown_thickness_over_body_height` lo@face-11 hi@face-34; `S_mirror_symmetry_defect` lo@face-77 hi@face-20; `S_point_over_mirror_defect` lo@face-72 hi@face-30; `S_point_symmetry_defect` lo@face-72 hi@face-30; `S_point_symmetry_edge_rms_over_ink_width` lo@face-72 hi@face-32; `S_spine_angle_deg` lo@face-11 hi@face-60; `S_spine_over_lc_stem` lo@face-07 hi@face-39; `S_upper_terminal_over_body_height` lo@face-60 hi@face-19; `s_base_over_crown` lo@face-11 hi@face-10; `s_base_thickness_over_body_height` lo@face-11 hi@face-52; `s_crown_over_spine` lo@face-40 hi@face-72; `s_crown_thickness_over_body_height` lo@face-40 hi@face-52; `s_mirror_symmetry_defect` lo@face-02 hi@face-20; `s_point_over_mirror_defect` lo@face-07 hi@face-30; `s_point_symmetry_defect` lo@face-07 hi@face-60; `s_point_symmetry_edge_rms_over_ink_width` lo@face-57 hi@face-32; `s_spine_angle_deg` lo@face-20 hi@face-44; `s_spine_over_lc_stem` lo@face-32 hi@face-76; `s_upper_terminal_over_body_height` lo@face-05 hi@face-42

### Bowls (B, 3, 8)

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `B_lower_widest_v_over_ink_height` | 46 | 0.257 | 0.305 | 0.281 | 0.011 | 0.048 | 0.030 | 0.040 | 0.14 | 0.278 | 0.286 | 0.275 | 0.284 | **INVARIANT** |  |
| `B_upper_over_lower` | 46 | 0.867 | 0.983 | 0.940 | 0.025 | 0.116 | 0.100 | 0.027 | 0.22 | 0.957 | 0.937 | 0.942 | 0.926 | **INVARIANT** |  |
| `B_upper_widest_v_over_ink_height` | 46 | 0.726 | 0.776 | 0.750 | 0.012 | 0.050 | 0.030 | 0.016 | 0.54 | 0.741 | 0.749 | 0.744 | 0.762 | **INVARIANT** |  |
| `B_waist_over_ink_height` | 46 | 0.505 | 0.575 | 0.528 | 0.015 | 0.070 | 0.030 | 0.028 | 0.23 | 0.520 | 0.527 | 0.526 | 0.538 | **FREE** |  |
| `B_waist_pinch_over_ink_width` | 46 | 0.142 | 0.361 | 0.227 | 0.046 | 0.219 | 0.030 | 0.203 | 0.16 | 0.222 | 0.233 | 0.199 | 0.248 | **FREE** |  |
| `eight_lower_widest_v_over_ink_height` | 46 | 0.244 | 0.305 | 0.276 | 0.013 | 0.061 | 0.030 | 0.045 | 0.20 | 0.280 | 0.274 | 0.283 | 0.269 | **FREE** |  |
| `eight_upper_over_lower` | 46 | 0.926 | 0.981 | 0.950 | 0.013 | 0.055 | 0.100 | 0.013 | 0.05 | 0.951 | 0.949 | 0.954 | 0.946 | **INVARIANT** |  |
| `eight_upper_widest_v_over_ink_height` | 46 | 0.730 | 0.791 | 0.755 | 0.017 | 0.061 | 0.030 | 0.023 | 0.61 | 0.743 | 0.754 | 0.743 | 0.774 | **BANDED** |  |
| `eight_waist_over_ink_height` | 46 | 0.505 | 0.570 | 0.532 | 0.014 | 0.065 | 0.030 | 0.027 | 0.25 | 0.526 | 0.525 | 0.531 | 0.542 | **FREE** |  |
| `eight_waist_pinch_over_ink_width` | 46 | 0.140 | 0.319 | 0.239 | 0.045 | 0.180 | 0.030 | 0.186 | 0.50 | 0.216 | 0.230 | 0.213 | 0.286 | **FREE** |  |
| `three_lower_widest_v_over_ink_height` | 46 | 0.267 | 0.369 | 0.296 | 0.024 | 0.102 | 0.030 | 0.079 | 0.08 | 0.291 | 0.293 | 0.291 | 0.306 | **FREE** |  |
| `three_upper_over_lower` | 46 | 0.847 | 0.990 | 0.944 | 0.031 | 0.143 | 0.100 | 0.033 | 0.33 | 0.958 | 0.946 | 0.960 | 0.918 | **INVARIANT** |  |
| `three_upper_widest_v_over_ink_height` | 46 | 0.723 | 0.940 | 0.787 | 0.065 | 0.217 | 0.030 | 0.083 | 0.06 | 0.760 | 0.791 | 0.801 | 0.797 | **FREE** | CONTRADICTS-3FONT |
| `three_waist_over_ink_height` | 46 | 0.505 | 0.640 | 0.546 | 0.035 | 0.135 | 0.030 | 0.063 | 0.08 | 0.535 | 0.537 | 0.552 | 0.557 | **FREE** |  |
| `three_waist_pinch_over_ink_width` | 46 | 0.176 | 0.465 | 0.293 | 0.070 | 0.289 | 0.030 | 0.238 | 0.13 | 0.253 | 0.307 | 0.292 | 0.317 | **FREE** |  |

Extremes: `B_lower_widest_v_over_ink_height` lo@face-60 hi@face-43; `B_upper_over_lower` lo@face-10 hi@face-07; `B_upper_widest_v_over_ink_height` lo@face-74 hi@face-67; `B_waist_over_ink_height` lo@face-32 hi@face-11; `B_waist_pinch_over_ink_width` lo@face-10 hi@face-66; `eight_lower_widest_v_over_ink_height` lo@face-11 hi@face-77; `eight_upper_over_lower` lo@face-10 hi@face-09; `eight_upper_widest_v_over_ink_height` lo@face-34 hi@face-20; `eight_waist_over_ink_height` lo@face-65 hi@face-40; `eight_waist_pinch_over_ink_width` lo@face-10 hi@face-11; `three_lower_widest_v_over_ink_height` lo@face-57 hi@face-11; `three_upper_over_lower` lo@face-15 hi@face-07; `three_upper_widest_v_over_ink_height` lo@face-61 hi@face-34; `three_waist_over_ink_height` lo@face-74 hi@face-34; `three_waist_pinch_over_ink_width` lo@face-77 hi@face-53

### A, M

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `A_apex_centre_over_ink_width` | 46 | 0.487 | 0.539 | 0.502 | 0.009 | 0.052 | 0.030 | 0.017 | 0.10 | 0.500 | 0.502 | 0.500 | 0.506 | **INVARIANT** |  |
| `A_apex_flat_over_cap_stem` | 46 | 0.146 | 1.430 | 1.006 | 0.362 | 1.284 | 0.100 | 0.360 | 0.43 | 1.267 | 1.116 | 1.052 | 0.671 | **FREE** | CONTRADICTS-3FONT |
| `A_apex_flat_over_ink_width` | 46 | 0.019 | 0.230 | 0.141 | 0.054 | 0.211 | 0.030 | 0.385 | 0.46 | 0.183 | 0.164 | 0.136 | 0.092 | **FREE** | CONTRADICTS-3FONT |
| `A_foot_gap_over_ink_width` | 46 | 0.198 | 0.756 | 0.563 | 0.189 | 0.558 | 0.030 | 0.335 | 0.96 | 0.678 | 0.678 | 0.698 | 0.287 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `M_diagonals_meet_over_cap_height` | 46 | 0.126 | 0.583 | 0.267 | 0.113 | 0.457 | 0.030 | 0.424 | 0.13 | 0.258 | 0.286 | 0.326 | 0.218 | **FREE** | CONTRADICTS-3FONT |
| `M_left_splay_over_ink_width` | 46 | -0.124 | 0.000 | -0.014 | 0.029 | 0.124 | 0.030 | 2.115 | 0.09 | 0.000 | -0.022 | -0.020 | -0.015 | **FREE** |  |
| `M_vertex_over_cap_height` | 46 | -0.016 | 0.446 | 0.090 | 0.118 | 0.462 | 0.030 | 1.320 | 0.21 | 0.091 | 0.119 | 0.161 | 0.017 | **FREE** | CONTRADICTS-3FONT |
| `M_width_over_cap_height` | 46 | 0.754 | 1.320 | 1.054 | 0.145 | 0.566 | 0.030 | 0.137 | 0.82 | 0.948 | 0.961 | 1.002 | 1.249 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |

Extremes: `A_apex_centre_over_ink_width` lo@face-76 hi@face-20; `A_apex_flat_over_cap_stem` lo@face-30 hi@face-02; `A_apex_flat_over_ink_width` lo@face-30 hi@face-23; `A_foot_gap_over_ink_width` lo@face-20 hi@face-44; `M_diagonals_meet_over_cap_height` lo@face-19 hi@face-07; `M_left_splay_over_ink_width` lo@face-72 hi@face-39; `M_vertex_over_cap_height` lo@face-20 hi@face-07; `M_width_over_cap_height` lo@face-07 hi@face-11

### 6 / 9 free terminals

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `nine_ink_height_over_cap_height` | 46 | 0.939 | 1.077 | 1.022 | 0.019 | 0.138 | 0.030 | 0.019 | 0.06 | 1.022 | 1.013 | 1.025 | 1.026 | **FREE** |  |
| `nine_terminal_height_over_ink_height` | 46 | 0.000 | 0.280 | 0.108 | 0.098 | 0.280 | 0.030 | 0.903 | 0.27 | 0.187 | 0.061 | 0.113 | 0.070 | **FREE** | CONTRADICTS-3FONT |
| `nine_terminal_reach_over_ink_width` | 46 | 0.601 | 1.000 | 0.894 | 0.094 | 0.399 | 0.030 | 0.105 | 0.08 | 0.930 | 0.875 | 0.861 | 0.902 | **FREE** | CONTRADICTS-3FONT |
| `six_ink_height_over_cap_height` | 46 | 0.939 | 1.067 | 1.022 | 0.020 | 0.128 | 0.030 | 0.019 | 0.06 | 1.022 | 1.013 | 1.025 | 1.026 | **FREE** |  |
| `six_terminal_height_over_ink_height` | 46 | 0.720 | 0.997 | 0.885 | 0.092 | 0.277 | 0.030 | 0.104 | 0.29 | 0.806 | 0.923 | 0.887 | 0.924 | **FREE** | CONTRADICTS-3FONT |
| `six_terminal_reach_over_ink_width` | 46 | 0.650 | 0.997 | 0.895 | 0.091 | 0.347 | 0.030 | 0.102 | 0.07 | 0.923 | 0.873 | 0.862 | 0.909 | **FREE** | CONTRADICTS-3FONT |

Extremes: `nine_ink_height_over_cap_height` lo@face-01 hi@face-43; `nine_terminal_height_over_ink_height` lo@face-26 hi@face-02; `nine_terminal_reach_over_ink_width` lo@face-34 hi@face-58; `six_ink_height_over_cap_height` lo@face-01 hi@face-43; `six_terminal_height_over_ink_height` lo@face-02 hi@face-26; `six_terminal_reach_over_ink_width` lo@face-72 hi@face-45

### J tail

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `J_depth_over_cap_height` | 46 | -0.454 | -0.009 | -0.124 | 0.139 | 0.445 | 0.030 | 1.120 | 0.54 | -0.016 | -0.145 | -0.043 | -0.260 | **FREE** | CONTRADICTS-3FONT |
| `J_tail_left_reach_over_cap_stem` | 46 | 0.854 | 5.394 | 2.721 | 1.077 | 4.540 | 0.100 | 0.396 | 0.38 | 3.341 | 2.150 | 3.474 | 2.059 | **FREE** |  |
| `J_tail_left_reach_over_ink_width` | 46 | 0.323 | 0.844 | 0.659 | 0.132 | 0.521 | 0.030 | 0.200 | 0.67 | 0.758 | 0.657 | 0.753 | 0.508 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `J_tail_return_over_cap_height` | 46 | -0.318 | 1.000 | 0.127 | 0.305 | 1.318 | 0.030 | 2.397 | 0.13 | 0.253 | 0.170 | 0.148 | -0.027 | **FREE** |  |
| `J_width_over_cap_height` | 46 | 0.279 | 0.774 | 0.512 | 0.124 | 0.496 | 0.030 | 0.241 | 0.22 | 0.545 | 0.404 | 0.543 | 0.539 | **FREE** |  |

Extremes: `J_depth_over_cap_height` lo@face-11 hi@face-05; `J_tail_left_reach_over_cap_stem` lo@face-54 hi@face-07; `J_tail_left_reach_over_ink_width` lo@face-54 hi@face-07; `J_tail_return_over_cap_height` lo@face-11 hi@face-01; `J_width_over_cap_height` lo@face-10 hi@face-34

### e aperture and terminal

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `C_aperture_over_cap_height` | 46 | 0.191 | 0.483 | 0.341 | 0.073 | 0.292 | 0.030 | 0.215 | 0.79 | 0.345 | 0.386 | 0.417 | 0.251 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `G_aperture_over_cap_height` | 46 | 0.130 | 0.262 | 0.196 | 0.033 | 0.131 | 0.030 | 0.170 | 0.40 | 0.180 | 0.232 | 0.200 | 0.180 | **FREE** | CONTRADICTS-3FONT |
| `S_aperture_over_cap_height` | 46 | 0.176 | 0.312 | 0.237 | 0.040 | 0.136 | 0.030 | 0.169 | 0.53 | 0.227 | 0.285 | 0.245 | 0.207 | **FREE** |  |
| `a_aperture_over_x_height` | 46 | 0.127 | 0.393 | 0.236 | 0.069 | 0.266 | 0.030 | 0.290 | 0.26 | 0.211 | 0.257 | 0.291 | 0.205 | **FREE** |  |
| `c_aperture_over_x_height` | 46 | 0.193 | 0.492 | 0.349 | 0.082 | 0.299 | 0.030 | 0.235 | 0.76 | 0.356 | 0.421 | 0.408 | 0.248 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `e_aperture_over_x_height` | 46 | 0.118 | 0.337 | 0.228 | 0.064 | 0.219 | 0.030 | 0.283 | 0.73 | 0.172 | 0.266 | 0.171 | 0.289 | **BANDED** |  |
| `s_aperture_over_x_height` | 46 | 0.129 | 0.305 | 0.223 | 0.049 | 0.176 | 0.030 | 0.220 | 0.52 | 0.205 | 0.283 | 0.229 | 0.190 | **FREE** |  |
| `e_aperture_upper_height_over_x_height` | 46 | 0.191 | 0.892 | 0.423 | 0.172 | 0.701 | 0.030 | 0.407 | 0.15 | 0.351 | 0.420 | 0.381 | 0.515 | **FREE** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `e_terminal_height_over_x_height` | 46 | 0.179 | 0.635 | 0.372 | 0.135 | 0.456 | 0.030 | 0.364 | 0.27 | 0.385 | 0.263 | 0.349 | 0.455 | **FREE** |  |
| `e_terminal_reach_over_ink_width` | 46 | 0.310 | 0.995 | 0.850 | 0.168 | 0.686 | 0.030 | 0.198 | 0.12 | 0.868 | 0.913 | 0.883 | 0.766 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `e_width_over_x_height` | 46 | 0.802 | 0.994 | 0.890 | 0.056 | 0.192 | 0.030 | 0.063 | 0.63 | 0.882 | 0.861 | 0.971 | 0.858 | **BANDED** |  |

Extremes: `C_aperture_over_cap_height` lo@face-40 hi@face-34; `G_aperture_over_cap_height` lo@face-11 hi@face-65; `S_aperture_over_cap_height` lo@face-76 hi@face-10; `a_aperture_over_x_height` lo@face-16 hi@face-30; `c_aperture_over_x_height` lo@face-40 hi@face-10; `e_aperture_over_x_height` lo@face-02 hi@face-42; `s_aperture_over_x_height` lo@face-19 hi@face-47; `e_aperture_upper_height_over_x_height` lo@face-43 hi@face-39; `e_terminal_height_over_x_height` lo@face-50 hi@face-20; `e_terminal_reach_over_ink_width` lo@face-20 hi@face-67; `e_width_over_x_height` lo@face-48 hi@face-60

### U / u symmetry and springing

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `U_counter_widest_over_ink_height` | 46 | 0.308 | 0.942 | 0.404 | 0.091 | 0.634 | 0.030 | 0.226 | 0.08 | 0.370 | 0.393 | 0.411 | 0.438 | **FREE** |  |
| `U_counter_width_over_ink_width` | 46 | 0.488 | 0.770 | 0.636 | 0.077 | 0.282 | 0.030 | 0.121 | 0.63 | 0.666 | 0.666 | 0.694 | 0.546 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `U_mirror_edge_residual_max_over_ink_width` | 46 | 0.000 | 0.041 | 0.006 | 0.009 | 0.041 | 0.030 | 1.426 | 0.39 | 0.003 | 0.005 | 0.001 | 0.015 | **FREE** |  |
| `U_mirror_over_point_defect` | 46 | 0.000 | 0.715 | 0.156 | 0.216 | 0.715 | 0.030 | 1.382 | 0.85 | 0.031 | 0.032 | 0.015 | 0.454 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `U_mirror_symmetry_defect` | 46 | 0.000 | 0.531 | 0.106 | 0.153 | 0.531 | 0.030 | 1.443 | 0.83 | 0.017 | 0.017 | 0.009 | 0.315 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `U_point_symmetry_defect` | 46 | 0.480 | 0.772 | 0.604 | 0.075 | 0.292 | 0.030 | 0.125 | 0.56 | 0.546 | 0.559 | 0.613 | 0.681 | **BANDED** | CONTRADICTS-3FONT |
| `U_springing_over_ink_height` | 46 | 0.243 | 0.936 | 0.323 | 0.098 | 0.693 | 0.030 | 0.302 | 0.04 | 0.296 | 0.314 | 0.332 | 0.347 | **FREE** |  |
| `u_counter_widest_over_ink_height` | 46 | 0.149 | 0.960 | 0.469 | 0.173 | 0.811 | 0.030 | 0.369 | 0.01 | 0.468 | 0.456 | 0.448 | 0.494 | **FREE** |  |
| `u_counter_width_over_ink_width` | 46 | 0.383 | 0.705 | 0.555 | 0.094 | 0.322 | 0.030 | 0.169 | 0.65 | 0.595 | 0.592 | 0.624 | 0.443 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `u_mirror_edge_residual_max_over_ink_width` | 46 | 0.002 | 0.256 | 0.148 | 0.045 | 0.254 | 0.030 | 0.306 | 0.47 | 0.122 | 0.126 | 0.136 | 0.194 | **FREE** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `u_mirror_over_point_defect` | 46 | 0.003 | 1.279 | 0.643 | 0.346 | 1.276 | 0.030 | 0.538 | 0.77 | 0.432 | 0.505 | 0.403 | 1.094 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `u_mirror_symmetry_defect` | 46 | 0.002 | 0.851 | 0.253 | 0.143 | 0.849 | 0.030 | 0.567 | 0.26 | 0.177 | 0.253 | 0.200 | 0.355 | **FREE** | CONTRADICTS-3FONT |
| `u_point_symmetry_defect` | 46 | 0.253 | 0.822 | 0.412 | 0.097 | 0.569 | 0.030 | 0.236 | 0.43 | 0.411 | 0.457 | 0.489 | 0.327 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `u_springing_over_ink_height` | 46 | 0.143 | 0.954 | 0.348 | 0.134 | 0.811 | 0.030 | 0.385 | 0.04 | 0.326 | 0.314 | 0.365 | 0.380 | **FREE** |  |

Extremes: `U_counter_widest_over_ink_height` lo@face-48 hi@face-42; `U_counter_width_over_ink_width` lo@face-48 hi@face-42; `U_mirror_edge_residual_max_over_ink_width` lo@face-10 hi@face-20; `U_mirror_over_point_defect` lo@face-30 hi@face-40; `U_mirror_symmetry_defect` lo@face-30 hi@face-40; `U_point_symmetry_defect` lo@face-23 hi@face-42; `U_springing_over_ink_height` lo@face-48 hi@face-42; `u_counter_widest_over_ink_height` lo@face-01 hi@face-05; `u_counter_width_over_ink_width` lo@face-15 hi@face-42; `u_mirror_edge_residual_max_over_ink_width` lo@face-52 hi@face-14; `u_mirror_over_point_defect` lo@face-52 hi@face-66; `u_mirror_symmetry_defect` lo@face-52 hi@face-01; `u_point_symmetry_defect` lo@face-43 hi@face-01; `u_springing_over_ink_height` lo@face-01 hi@face-11

### t

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `t_ascender_over_x_height` | 46 | 1.173 | 1.419 | 1.270 | 0.052 | 0.246 | 0.030 | 0.041 | 0.27 | 1.279 | 1.276 | 1.305 | 1.234 | **FREE** |  |
| `t_foot_right_over_ink_width` | 46 | 0.572 | 1.000 | 0.929 | 0.115 | 0.428 | 0.030 | 0.123 | 0.38 | 0.990 | 0.987 | 0.808 | 0.924 | **FREE** | CONTRADICTS-3FONT |
| `t_stem_centre_over_ink_width` | 46 | 0.314 | 0.500 | 0.401 | 0.049 | 0.186 | 0.030 | 0.123 | 0.35 | 0.429 | 0.390 | 0.429 | 0.363 | **FREE** |  |
| `t_width_over_x_height` | 46 | 0.465 | 0.760 | 0.616 | 0.069 | 0.295 | 0.030 | 0.113 | 0.29 | 0.560 | 0.631 | 0.613 | 0.656 | **FREE** |  |

Extremes: `t_ascender_over_x_height` lo@face-20 hi@face-52; `t_foot_right_over_ink_width` lo@face-72 hi@face-02; `t_stem_centre_over_ink_width` lo@face-20 hi@face-30; `t_width_over_x_height` lo@face-77 hi@face-14

### K / k knee and limbs

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `K_arm_angle_deg` | 46 | 43.0 | 58.6 | 48.1 | 3.5 | 15.6 | 3.0 | 0.072 | 0.17 | 47.4 | 48.5 | 46.0 | 49.9 | **FREE** |  |
| `K_joint_height_over_body_height` | 46 | 0.499 | 0.622 | 0.560 | 0.033 | 0.123 | 0.030 | 0.059 | 0.17 | 0.579 | 0.544 | 0.548 | 0.563 | **FREE** | CONTRADICTS-3FONT |
| `K_joint_ink_trap_over_ink_width` | 46 | 0.131 | 0.363 | 0.244 | 0.069 | 0.232 | 0.030 | 0.281 | 0.35 | 0.304 | 0.231 | 0.250 | 0.198 | **FREE** | CONTRADICTS-3FONT |
| `K_joint_x_over_ink_width` | 46 | 0.294 | 0.556 | 0.443 | 0.063 | 0.261 | 0.030 | 0.141 | 0.27 | 0.469 | 0.406 | 0.407 | 0.473 | **FREE** | CONTRADICTS-3FONT |
| `K_leg_angle_deg` | 46 | 42.5 | 59.9 | 52.2 | 4.3 | 17.4 | 3.0 | 0.083 | 0.13 | 54.7 | 51.4 | 50.6 | 52.0 | **FREE** | CONTRADICTS-3FONT |
| `k_arm_angle_deg` | 46 | 39.6 | 60.3 | 46.5 | 3.8 | 20.8 | 3.0 | 0.081 | 0.05 | 46.3 | 47.8 | 45.4 | 46.5 | **FREE** | CONTRADICTS-3FONT |
| `k_joint_height_over_body_height` | 46 | 0.502 | 0.689 | 0.582 | 0.039 | 0.187 | 0.030 | 0.067 | 0.35 | 0.610 | 0.553 | 0.561 | 0.594 | **FREE** |  |
| `k_joint_ink_trap_over_ink_width` | 46 | 0.146 | 0.426 | 0.261 | 0.074 | 0.280 | 0.030 | 0.285 | 0.38 | 0.323 | 0.254 | 0.273 | 0.203 | **FREE** |  |
| `k_joint_x_over_ink_width` | 46 | 0.376 | 0.615 | 0.492 | 0.059 | 0.238 | 0.030 | 0.121 | 0.21 | 0.518 | 0.460 | 0.462 | 0.513 | **FREE** |  |
| `k_leg_angle_deg` | 46 | 42.9 | 65.8 | 52.7 | 4.9 | 22.9 | 3.0 | 0.094 | 0.21 | 56.4 | 51.4 | 50.7 | 51.8 | **FREE** |  |

Extremes: `K_arm_angle_deg` lo@face-49 hi@face-09; `K_joint_height_over_body_height` lo@face-57 hi@face-41; `K_joint_ink_trap_over_ink_width` lo@face-20 hi@face-02; `K_joint_x_over_ink_width` lo@face-45 hi@face-66; `K_leg_angle_deg` lo@face-45 hi@face-65; `k_arm_angle_deg` lo@face-32 hi@face-09; `k_joint_height_over_body_height` lo@face-57 hi@face-07; `k_joint_ink_trap_over_ink_width` lo@face-11 hi@face-07; `k_joint_x_over_ink_width` lo@face-45 hi@face-09; `k_leg_angle_deg` lo@face-45 hi@face-07

### 7 and 4 diagonals

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `four_diagonal_angle_deg` | 42 | 50.7 | 68.2 | 55.4 | 2.8 | 17.5 | 3.0 | 0.050 | 0.05 | 56.4 | 55.0 | 55.3 | 55.0 | **FREE** |  |
| `four_diagonal_over_lc_stem` | 42 | 0.327 | 1.078 | 0.746 | 0.195 | 0.751 | 0.100 | 0.261 | 0.77 | 0.846 | 0.851 | 0.881 | 0.494 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `four_stem_over_lc_stem` | 42 | 0.874 | 1.179 | 1.000 | 0.059 | 0.305 | 0.100 | 0.059 | 0.14 | 1.000 | 0.969 | 0.992 | 1.028 | **FREE** |  |
| `seven_bow_over_chord` | 46 | -0.002 | 0.080 | 0.012 | 0.024 | 0.082 | 0.030 | 1.919 | 0.20 | 0.029 | 0.008 | 0.000 | 0.011 | **FREE** |  |
| `seven_diagonal_angle_deg` | 46 | 60.0 | 73.4 | 66.4 | 2.9 | 13.4 | 3.0 | 0.044 | 0.10 | 66.6 | 66.4 | 64.7 | 67.3 | **FREE** |  |

Extremes: `four_diagonal_angle_deg` lo@face-34 hi@face-02; `four_diagonal_over_lc_stem` lo@face-11 hi@face-02; `four_stem_over_lc_stem` lo@face-33 hi@face-41; `seven_bow_over_chord` lo@face-43 hi@face-74; `seven_diagonal_angle_deg` lo@face-72 hi@face-65

### G chin and bar

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `G_bar_bottom_over_cap_height` | 45 | 0.000 | 0.445 | 0.095 | 0.099 | 0.445 | 0.030 | 1.045 | 0.19 | 0.078 | 0.029 | 0.118 | 0.142 | **FREE** |  |
| `G_bar_left_over_ink_width` | 45 | 0.601 | 0.879 | 0.807 | 0.067 | 0.279 | 0.030 | 0.083 | 0.67 | 0.844 | 0.847 | 0.839 | 0.726 | **BANDED** | CONTRADICTS-3FONT SERIF-BREAKS-SANS-INVARIANT SERIF-OUTSIDE-SANS-RANGE |
| `G_bar_top_over_cap_height` | 45 | 0.225 | 0.554 | 0.486 | 0.060 | 0.329 | 0.030 | 0.123 | 0.17 | 0.514 | 0.507 | 0.455 | 0.467 | **FREE** |  |
| `G_spur_depth_over_cap_height` | 45 | 0.056 | 0.526 | 0.391 | 0.121 | 0.470 | 0.030 | 0.311 | 0.29 | 0.436 | 0.478 | 0.337 | 0.325 | **FREE** |  |
| `G_spur_depth_over_cap_stem` | 45 | 0.381 | 4.410 | 3.050 | 0.978 | 4.029 | 0.100 | 0.321 | 0.35 | 3.460 | 3.780 | 2.744 | 2.374 | **FREE** |  |
| `G_width_over_cap_height` | 46 | 0.670 | 1.033 | 0.888 | 0.089 | 0.363 | 0.030 | 0.100 | 0.59 | 0.833 | 0.801 | 0.939 | 0.960 | **BANDED** |  |

Extremes: `G_bar_bottom_over_cap_height` lo@face-26 hi@face-40; `G_bar_left_over_ink_width` lo@face-40 hi@face-45; `G_bar_top_over_cap_height` lo@face-60 hi@face-23; `G_spur_depth_over_cap_height` lo@face-40 hi@face-23; `G_spur_depth_over_cap_stem` lo@face-40 hi@face-50; `G_width_over_cap_height` lo@face-07 hi@face-11

### Spurs and feet

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `a_spur_over_lc_stem` | 46 | 0.000 | 1.255 | 0.418 | 0.440 | 1.255 | 0.100 | 1.053 | 0.65 | 0.311 | 0.215 | 0.037 | 0.926 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `a_spur_over_ink_width` | 46 | 0.000 | 0.243 | 0.079 | 0.084 | 0.243 | 0.030 | 1.055 | 0.69 | 0.055 | 0.041 | 0.005 | 0.180 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `b_foot_spur_over_lc_stem` | 46 | 0.000 | 0.957 | 0.048 | 0.192 | 0.957 | 0.100 | 3.969 | 0.13 | 0.000 | 0.008 | 0.000 | 0.153 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `l_foot_asymmetry_over_lc_stem` | 46 | -0.052 | 2.348 | 0.355 | 0.714 | 2.400 | 0.100 | 2.014 | 0.11 | 0.535 | 0.522 | 0.468 | -0.000 | **FREE** |  |
| `l_foot_left_over_lc_stem` | 46 | -0.743 | 1.011 | 0.166 | 0.506 | 1.754 | 0.100 | 3.046 | 0.85 | -0.153 | -0.138 | -0.124 | 0.863 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `l_foot_right_over_lc_stem` | 46 | -0.010 | 1.856 | 0.521 | 0.547 | 1.866 | 0.100 | 1.051 | 0.18 | 0.382 | 0.384 | 0.344 | 0.863 | **FREE** | CONTRADICTS-3FONT |
| `q_foot_spur_over_lc_stem` | 46 | 0.000 | 0.035 | 0.002 | 0.007 | 0.035 | 0.100 | 4.460 | 0.05 | 0.000 | 0.003 | 0.000 | 0.003 | **FREE** |  |

Extremes: `a_spur_over_lc_stem` lo@face-07 hi@face-20; `a_spur_over_ink_width` lo@face-07 hi@face-20; `b_foot_spur_over_lc_stem` lo@face-02 hi@face-48; `l_foot_asymmetry_over_lc_stem` lo@face-39 hi@face-60; `l_foot_left_over_lc_stem` lo@face-49 hi@face-48; `l_foot_right_over_lc_stem` lo@face-63 hi@face-60; `q_foot_spur_over_lc_stem` lo@face-02 hi@face-14

### l / y tails

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `l_width_over_lc_stem` | 46 | 0.979 | 3.021 | 1.807 | 0.826 | 2.042 | 0.100 | 0.457 | 0.60 | 1.400 | 1.411 | 1.347 | 2.766 | **BANDED** | CONTRADICTS-3FONT |
| `y_depth_over_x_height` | 46 | 0.311 | 0.711 | 0.443 | 0.080 | 0.400 | 0.030 | 0.182 | 0.35 | 0.392 | 0.421 | 0.432 | 0.511 | **FREE** | CONTRADICTS-3FONT |
| `y_tail_left_travel_over_x_height` | 46 | 0.241 | 0.592 | 0.395 | 0.091 | 0.352 | 0.030 | 0.232 | 0.29 | 0.395 | 0.386 | 0.319 | 0.455 | **FREE** | CONTRADICTS-3FONT |
| `y_width_over_x_height` | 46 | 0.812 | 1.202 | 0.992 | 0.093 | 0.391 | 0.030 | 0.093 | 0.67 | 0.906 | 0.947 | 0.998 | 1.095 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |

Extremes: `l_width_over_lc_stem` lo@face-63 hi@face-48; `y_depth_over_x_height` lo@face-41 hi@face-11; `y_tail_left_travel_over_x_height` lo@face-05 hi@face-66; `y_width_over_x_height` lo@face-07 hi@face-11

### Junction and counters

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `font_junction_mean_ratio` | 46 | 0.876 | 1.172 | 1.068 | 0.082 | 0.296 | 0.100 | 0.076 | 0.58 | 1.113 | 1.105 | 1.106 | 0.975 | **BANDED** |  |
| `n_junction_ratio` | 46 | 0.781 | 1.226 | 1.049 | 0.115 | 0.444 | 0.100 | 0.110 | 0.61 | 1.111 | 1.088 | 1.125 | 0.915 | **BANDED** | CONTRADICTS-3FONT |
| `font_junction_over_naive_ratio` | 46 | 0.667 | 0.895 | 0.806 | 0.059 | 0.228 | 0.100 | 0.073 | 0.56 | 0.835 | 0.830 | 0.839 | 0.740 | **FREE** |  |
| `n_counter_over_lc_stem` | 46 | 2.172 | 4.817 | 2.998 | 0.537 | 2.645 | 0.100 | 0.179 | 0.31 | 2.987 | 2.957 | 3.506 | 2.673 | **FREE** |  |
| `n_counter_top_over_x_height` | 46 | 0.842 | 0.929 | 0.881 | 0.017 | 0.087 | 0.030 | 0.020 | 0.21 | 0.877 | 0.876 | 0.873 | 0.892 | **FREE** |  |

Extremes: `font_junction_mean_ratio` lo@face-40 hi@face-52; `n_junction_ratio` lo@face-40 hi@face-72; `font_junction_over_naive_ratio` lo@face-39 hi@face-52; `n_counter_over_lc_stem` lo@face-40 hi@face-44; `n_counter_top_over_x_height` lo@face-34 hi@face-42

### Digits (figure style)

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `digits_height_over_cap_height_median` | 46 | 0.935 | 1.049 | 1.015 | 0.018 | 0.114 | 0.030 | 0.017 | 0.08 | 1.016 | 1.005 | 1.019 | 1.017 | **FREE** |  |
| `digits_height_over_cap_height_spread` | 46 | 0.014 | 0.217 | 0.044 | 0.036 | 0.203 | 0.030 | 0.824 | 0.05 | 0.031 | 0.045 | 0.050 | 0.049 | **FREE** |  |
| `digits_max_top_over_cap_height` | 46 | 0.927 | 1.093 | 1.015 | 0.028 | 0.166 | 0.030 | 0.027 | 0.12 | 1.011 | 1.001 | 1.018 | 1.027 | **FREE** |  |
| `digits_min_bottom_over_cap_height` | 46 | -0.217 | -0.009 | -0.026 | 0.037 | 0.208 | 0.030 | 1.398 | 0.04 | -0.016 | -0.031 | -0.036 | -0.025 | **FREE** |  |
| `digits_top_spread_over_cap_height` | 46 | 0.009 | 0.203 | 0.029 | 0.036 | 0.194 | 0.030 | 1.242 | 0.06 | 0.015 | 0.029 | 0.035 | 0.037 | **FREE** |  |
| `one_width_over_cap_height` | 46 | 0.207 | 0.711 | 0.440 | 0.114 | 0.503 | 0.030 | 0.258 | 0.13 | 0.440 | 0.454 | 0.369 | 0.480 | **FREE** | CONTRADICTS-3FONT |

Extremes: `digits_height_over_cap_height_median` lo@face-01 hi@face-57; `digits_height_over_cap_height_spread` lo@face-05 hi@face-60; `digits_max_top_over_cap_height` lo@face-01 hi@face-42; `digits_min_bottom_over_cap_height` lo@face-60 hi@face-05; `digits_top_spread_over_cap_height` lo@face-05 hi@face-60; `one_width_over_cap_height` lo@face-72 hi@face-26

## Per-font probe failures

A probe that could not find its feature logs a line and yields no
value; the property is still measured on every other face.

* **face-07** (grotesque)
  * four: could not separate diagonal from stem
* **face-23** (humanist)
  * four: could not separate diagonal from stem
* **face-43** (serif)
  * four: could not separate diagonal from stem
* **face-44** (geometric)
  * four: could not separate diagonal from stem
  * G: no bar/chin ink on the right-hand cut

## Measurement method

Reproduced from `tools/measure_wide.py`; every probe states how it
avoids the serif-specific failure mode it is exposed to.

* **A_apex_flat_over_ink_width** — total horizontal ink 2% of cap below the apex, over ink width; also given over the cap stem, which separates a true flat from a blunted point.
* **B/three/eight bowls** — the waist is located as the minimum right-reach in the middle 30% of the ink box; upper_over_lower is the two bowls' right-reach from the ink left edge.
* **G chin** — vertical ink run on a cut at 88% of the ink width whose centre lies in 0.15-0.72 cap; its length is the chin depth.
* **H_bar_centre_over_cap_height** — vertical cut at the ink-box centre; the thinnest run whose centre lies in 0.20-0.85 cap.
* **J_tail_return_over_cap_height** — top of the tallest vertical ink run 8% of the ink width right of the leftmost ink, i.e. inside the hook and clear of its rounded end.
* **K/k joint** — considering only INTERIOR vertical runs (touching neither the baseline nor the reference line, which removes the stem, its serif slabs and k's ascender in one filter), the joint is the first cut on which the arm-and-leg wedge shows as two runs; the joint height is the centre of the ink trap between them, and joint_ink_trap_over_ink_width says how far right of the stem that happens (~0 for the serif construction where the trap is cut back to the stem, positive for the grotesque one).
* **M_vertex_over_cap_height** — lowest point of the tallest vertical ink run over the middle fifth of the ink box. Using the *tallest* run ignores a serif M's inward foot serifs. 0.0 = the vertex reaches the baseline.
* **S_point_symmetry_defect** — 1 - IoU between the glyph and its own 180-degree rotation about the ink-box centre, evaluated scanline by scanline as an area ratio. 0 = exact point symmetry. An area comparison is used instead of pairing left and right edges because an edge function jumps at every terminal and a pair straddling the jump fabricates a huge residual.
* **U springing** — walking DOWN FROM THE WIDEST counter scanline, the first height at which the counter has narrowed 2%. Starting from the widest point rather than from the ink top is what keeps a serif U's top serifs from being reported as the springing.
* **angles** — every *_angle_deg is the direction of the stroke centreline measured counter-clockwise from the positive x-axis, travelling upwards. A back-leaning stroke such as an S spine therefore reads 90-180 (153 deg = 27 deg of backward lean), not 0-90.
* **cap_stem** — median leftmost-run width of H/I at 0.30 and 0.70 cap-height; both clear of serifs and straddling H's crossbar.
* **e_terminal_reach_over_ink_width** — x of the rightmost of the two aperture-throat points, from the ink left edge, over ink width.
* **figure style** — reported continuously, never thresholded: digits_top_spread_over_cap_height (near zero for lining, large for oldstyle) and digits_min_bottom_over_cap_height. A count of 'digits below the baseline' cannot work — a lining face's round digits already overshoot the baseline by up to 3% of cap-height.
* **four_diagonal_over_lc_stem** — median horizontal run of the diagonal times sin(theta) of its own fitted slope, over the median run of 4's vertical stem, both in the band between crossbar and apex.
* **junction** — unchanged from tools/measure_refs.py: rasterised window coverage at the closed end of the n/m/h/u counter over the same window on the plain stem.
* **lc_stem** — median leftmost-run width of n/h/l/i on the scanline at 0.50 x-height; mid-stroke, clear of serif brackets.
* **normalisation** — Every measure is a within-font ratio or per-mille of the em. Lengths along a glyph are given over that glyph's own ink box, never over its advance width.
* **overlap removal** — glyphs whose contour count changes under skia-pathops' simplify are replaced by the simplified outline, because some faces draw a counter as a hairline slit in one self-intersecting contour. Glyphs whose count is unchanged are left alone, so the three known faces still reproduce refdata/metrics exactly.
* **seven_bow_over_chord** — largest signed perpendicular deviation of the tracked diagonal centreline from its own end-to-end chord, over the chord length; positive = bowed left.
* **six/nine terminal** — extremum of the outer edge inside the top 28% (6) or bottom 28% (9) of the ink box, which contains only the free stroke.
* **spine** — vertical cut at the ink centre gives base and crown arc thickness; a horizontal cut at mid-height times sin(theta) of the tracked slope gives the spine's perpendicular thickness.
* **spurs** — (extreme x in the 0-8% x-height band) minus (stem edge at 0.50 x-height), over the lowercase stem. On a serif face this reports the serif, which is the intended reading: it is the same ink.

<!-- BEGIN settling addendum (tools/measure_settling.py) -->

## Settling round (batch 0b)

`tools/measure_settling.py` adds **187 rows** (12 INVARIANT, 52 BANDED, 123 FREE) over the same 46 faces and the same two-sided verdict bar as the 168 above — the rows are produced by `analyze_wide.analyse` itself, not by a second statistic. Rows whose subject population is a subset of the corpus carry `SUBSET-POPULATION` and name their population.

This section is regenerated between its marker comments; running `tools/analyze_wide.py` alone rewrites the file above and drops it, so re-run `tools/measure_settling.py` after any re-analysis.

### Sub-population census

| population | n | faces |
| --- | --: | --- |
| a is single-storey | 6 | face-34, face-45, face-52, face-57, face-59, face-72 |
| g is binocular | 28 | face-01, face-02, face-05, face-09, face-10, face-11, face-14, face-15, face-16, face-19, face-20, face-23, face-26, face-32, face-33, face-39, face-40, face-41, face-42, face-43, face-48, face-50, face-54, face-58, face-65, face-66, face-67, face-74 |
| l is tailed | 10 | face-05, face-10, face-23, face-26, face-49, face-53, face-58, face-60, face-65, face-74 |

### The provisional register, settled

Each `provisional` mark in LANGUAGE-V2 with the measurement it named, and what that measurement says.

| provisional (V2 §) | settling measurement | verdict | value |
| --- | --- | --- | --- |
| §2.6 | `j_tail_terminal_over_descender` | **FREE** | mean -0.593, range 0.600, n 37, tol 0.030 |
| §2.7 / MAJ-6 | `b_crown_offset_over_ink_width` | **BANDED** | mean 0.056, range 0.170, n 46, tol 0.030 |
| §4.5 / §8.5 | `B_vs_H_waist_bar_delta` | **FREE** | mean 0.015, range 0.087, n 46, tol 0.030 |
| §5.1 | `b_vs_d_skeleton_rms_over_lc_stem` | **FREE** | mean 0.061, range 0.335, n 46, tol 0.100 |
| §5.1 | `b_vs_p_skeleton_rms_over_lc_stem` | **FREE** | mean 0.068, range 0.282, n 46, tol 0.100 |
| §5.1 | `b_vs_q_skeleton_rms_over_lc_stem` | **FREE** | mean 0.026, range 0.082, n 46, tol 0.100 |
| §8.4 | `b_attach_hi_over_x_height` | **BANDED** | mean 0.702, range 0.223, n 46, tol 0.030 |
| §8.5 / §9.2 | `P_bowl_widest_v_over_ink_height` | **FREE** | mean 0.702, range 0.093, n 44, tol 0.030 |
| §8.8 | `g_counter_right_over_ink_width` | **FREE** | mean 0.763, range 0.157, n 28, tol 0.030 |
| §8.8 | `g_counter_bottom_over_x_height` | **FREE** | mean 0.385, range 0.181, n 28, tol 0.030 |
| §5.2 / §8.7 | `l_vs_t_tail_reach_delta` | **FREE** | mean -0.572, range 1.141, n 10, tol 0.030 |
| §9.2 | `a_stem_inset_over_ink_width` | **BANDED** | mean 0.083, range 0.252, n 46, tol 0.030 |
| §9.2 | `y_tail_terminal_over_descender` | **FREE** | mean -0.583, range 0.540, n 25, tol 0.030 |
| §6.1 | `three_lower_terminal_shear_h_over_ink_width` | **FREE** | mean 0.102, range 0.191, n 45, tol 0.030 |
| §8.3 | `s_skeleton_point_rms_over_ink_width` | **FREE** | mean 0.037, range 0.059, n 46, tol 0.030 |

* **provisional j `tail.end.v -0.30` as `times: 0.25 of descender`** → settles to **FREE, -0.593** (range 0.600 over 37 faces)  
  `j_tail_terminal_over_descender` — the height j's hook climbs back to, over the face's own descender — the reference the `times:` form is stated in. The authored -0.30 is in frame units (fractions of x-height), so it is converted here by the corpus mean of `font_descender_over_x_height` before being compared; the seed -0.663 sits 0.070 from the mean — OUTSIDE the row's own tolerance (0.030).
* **provisional the crown step: is `beside()`'s 0.05 a class value?** → settles to **BANDED, 0.056** (range 0.170 over 46 faces)  
  `b_crown_offset_over_ink_width` — b's bowl crown as a signed offset from the ink centre, away from the stem. INVARIANT keeps the step frozen; BANDED sends it through §6.4's class gate; the seed 0.050 sits 0.006 from the mean — INSIDE the row's own tolerance (0.030).
* **provisional B's `waist: centre` landmark (optical-centre unification)** → settles to **FREE, 0.015** (range 0.087 over 46 faces)  
  `B_vs_H_waist_bar_delta` — B's waist minus H's bar centre, per face, both over cap-height; the seed 0.000 sits 0.015 from the mean — INSIDE the row's own tolerance (0.030). Per-face correlation `B_waist_over_cap_height` vs `H_bar_centre_over_cap_height`: r = 0.229 over 46 faces — agreeing on average and moving together are different claims, and this is the second one.
* **provisional d `construction: from: b/plain, mirror-h, strength: like`** → settles to **FREE, 0.061** (range 0.335 over 46 faces)  
  `b_vs_d_skeleton_rms_over_lc_stem` — the centreline residual between b mirrored and the real d, over the lowercase stem; the ink-area residual is reported beside it; the seed 0.000 sits 0.061 from the mean — INSIDE the row's own tolerance (0.100).
* **provisional p `construction: from: b/plain, mirror-v, strength: like`** → settles to **FREE, 0.068** (range 0.282 over 46 faces)  
  `b_vs_p_skeleton_rms_over_lc_stem` — as for d, under mirror-v; the seed 0.000 sits 0.068 from the mean — INSIDE the row's own tolerance (0.100).
* **provisional q `construction: from: b/plain, rotate180, strength: like`** → settles to **FREE, 0.026** (range 0.082 over 46 faces)  
  `b_vs_q_skeleton_rms_over_lc_stem` — as for d, under rotate180; the seed 0.000 sits 0.026 from the mean — INSIDE the row's own tolerance (0.100).
* **provisional b's `attach: {band: $bowl.attach_inset}` (a `default` seed, 0.08)** → settles to **BANDED, 0.702** (range 0.223 over 46 faces)  
  `b_attach_hi_over_x_height` — the top of the ink-domain span over which b's counter is bounded by the straight stem edge. The authored 0.92 is a branch node on the stem CENTRELINE and this row is an ink span, so the two are not the same quantity and the numeric gap between them is not a disagreement; what the row settles is whether the band is the same on every face; the authored value and this row are in different domains, so no numeric agreement test is meaningful.
* **provisional P `bowl#1.v 0.74` — `provisional("P/R bowl-widest probes")`** → settles to **FREE, 0.702** (range 0.093 over 44 faces)  
  `P_bowl_widest_v_over_ink_height` — P's bowl-widest height over P's own ink height — the row that did not exist, and whose absence made every P citation of B's row a validation error under §6.2 rule 1; the seed 0.740 sits 0.038 from the mean — OUTSIDE the row's own tolerance (0.030).
* **provisional g/binocular `eye.right 0.85`** → settles to **FREE, 0.763** (range 0.157 over 28 faces)  
  `g_counter_right_over_ink_width` — the eye ring's centreline right, over the ink width, on the faces whose g is two-storey; the seed 0.850 sits 0.087 from the mean — OUTSIDE the row's own tolerance (0.030). Subject population: faces whose g is binocular.
* **provisional g/binocular `eye.bottom 0.40`** → settles to **FREE, 0.385** (range 0.181 over 28 faces)  
  `g_counter_bottom_over_x_height` — the eye ring's centreline floor, over x-height; the seed 0.400 sits 0.015 from the mean — INSIDE the row's own tolerance (0.030). Subject population: faces whose g is binocular.
* **provisional l/tailed `use: {device: t/tail-out, strength: like}`** → settles to **FREE, -0.572** (range 1.141 over 10 faces)  
  `l_vs_t_tail_reach_delta` — l's tail reach minus t's, over the lowercase stem, on the faces whose l is tailed; the seed 0.000 sits 0.572 from the mean — OUTSIDE the row's own tolerance (0.030). Subject population: faces whose l is tailed.
* **provisional a/double `stem.top.h 0.85` (the unbuilt `classtables.spur_reach`)** → settles to **BANDED, 0.083** (range 0.252 over 46 faces)  
  `a_stem_inset_over_ink_width` — a's rightmost ink minus its stem's right edge, over the ink width; the seed 0.150 sits 0.067 from the mean — OUTSIDE the row's own tolerance (0.030). Per-face correlation `a_stem_inset_over_ink_width` vs `a_spur_over_ink_width`: r = 0.997 over 46 faces — agreeing on average and moving together are different claims, and this is the second one.
* **provisional y/straight_tail `tail.end.v -0.35`** → settles to **FREE, -0.583** (range 0.540 over 25 faces)  
  `y_tail_terminal_over_descender` — y's tail terminal over the face's own descender; the authored -0.35 is converted by the corpus mean of `font_descender_over_x_height`, as for j; the seed -0.773 sits 0.191 from the mean — OUTSIDE the row's own tolerance (0.030).
* **provisional `digit_terminal_reach h: 0.10` (a `fact3`, 0b-probed)** → settles to **FREE, 0.102** (range 0.191 over 45 faces)  
  `three_lower_terminal_shear_h_over_ink_width` — three's lower terminal cut centre; five's and nine's rows and the three pairwise deltas say whether one position can serve all three; the seed 0.100 sits 0.002 from the mean — INSIDE the row's own tolerance (0.030). Per-face correlation `three_lower_terminal_shear_h_over_ink_width` vs `five_lower_terminal_shear_h_over_ink_width`: r = 0.146 over 45 faces — agreeing on average and moving together are different claims, and this is the second one.
* **provisional s's point-symmetric skeleton** → settles to **FREE, 0.037** (range 0.059 over 46 faces)  
  `s_skeleton_point_rms_over_ink_width` — the centreline residual under a 180-degree rotation, over x-height; the published `s_point_symmetry_defect` is an ink-area residual and is a different claim; the seed 0.000 sits 0.037 from the mean — OUTSIDE the row's own tolerance (0.030).

### Per-face correlations

The register asks for two of these by name (V2 §4.5's waist correlation) and the rest fell out of the round. `r` is Pearson over the faces that have both measures.

| pair | n | r | what it means |
| --- | --: | --: | --- |
| B's waist vs H's bar, per face (`B_waist_over_cap_height` vs `H_bar_centre_over_cap_height`) | 46 | 0.229 | V2 §4.5's provisional asks for exactly this correlation. A high r means the two divisions move together and one `optical_centre` position can carry both; a low one means they are two facts |
| eight's waist vs H's bar, per face (`eight_waist_over_cap_height` vs `H_bar_centre_over_cap_height`) | 46 | 0.106 | the same question for eight |
| stroke modulation vs the b->d mirror defect (`o_contrast_perp_thin_over_thick` vs `b_vs_d_mirror_ink_defect`) | 46 | -0.784 | a strong NEGATIVE r says the more modulated the face, the worse b mirrors onto d — i.e. the defect is the stress axis, which a horizontal mirror reverses |
| stroke modulation vs the b->p mirror defect (`o_contrast_perp_thin_over_thick` vs `b_vs_p_mirror_ink_defect`) | 46 | -0.826 | — |
| stroke modulation vs the b->q mirror defect (`o_contrast_perp_thin_over_thick` vs `b_vs_q_mirror_ink_defect`) | 46 | -0.561 | rotate180 maps a diagonal stress axis onto itself, so if the stress explanation is right this r should be weaker and this defect smaller |
| three's terminal cut vs five's (`three_lower_terminal_shear_h_over_ink_width` vs `five_lower_terminal_shear_h_over_ink_width`) | 45 | 0.146 | whether one registry position can serve both |
| three's terminal cut vs nine's (`three_lower_terminal_shear_h_over_ink_width` vs `nine_lower_terminal_shear_h_over_ink_width`) | 38 | 0.182 | — |
| a's stem inset vs a's spur reach (`a_stem_inset_over_ink_width` vs `a_spur_over_ink_width`) | 46 | 0.997 | whether the stem inset V2 §9.2 wants to build `spur_reach` from IS the spur |

### The two sharing questions

**Is a/single's bowl congruent with b's?**

MEASURED ANSWER: **YES — largest counter-box residual 0.016 of the ink width across all 6 faces that draw one (mean 0.005), against a 0.030 bar**

**Metric**: a's bowl counter box, mirrored horizontally into b's orientation, differenced against b's bowl counter box coordinate by coordinate in each glyph's own ink frame (`cross_a_single_b_bowl_{left,right,floor,ceiling}_delta`); the reported number is the largest of the four.

**Threshold**: 0.030 — the corpus's own `frac` tolerance, the bar `analyze_wide` uses for "this is the same letter drawn twice". Nothing weaker would be a claim; nothing stronger is measurable through outline rounding.

**Result** over the 6 faces that draw a single-storey a (face-34, face-45, face-52, face-57, face-59, face-72): per-coordinate means left 0.003, right -0.001, floor 0.000, ceiling -0.000; largest single residual anywhere in the population 0.016. The two bowls are the same drawing to within outline rounding on every face that draws both. For contrast, the same comparison against a *double*-storey a reads 0.402 mean / 0.501 max — an order of magnitude larger, which is what a real shape difference looks like in this metric.

**Reading**: V2 §12 Q4 held a/single-as-b-device open until measurement. The measurement supports the sharing: a/single's bowl may be authored as b's bowl under `mirror-h`, and the 0.90/0.10 vs 0.92/0.08 attachment drift the audit found is drift, not a distinction.

**Is P's upper congruent with B's?**

MEASURED ANSWER: **NO — P's bowl is widest 0.048 of its ink height below B's upper bowl on average (range 0.077, FREE), against a 0.030 bar**

**Metric**: `P_vs_B_upper_widest_delta` — P's bowl-widest height minus B's upper-bowl-widest height, both over their own glyph's ink height, both located by the same recipe (the furthest right reach inside [the bowl counter's floor, the ink top]). Method-matched: applying that recipe to B reproduces the published waist-band `B_upper_widest_v_over_ink_height` to 0.0013 on all three narrow references, so what is left is a letter difference, not a method difference.



**Threshold**: 0.030 — the `frac` tolerance §6.2 rule 3 checks a cited value against. A shared row may not be more wrong than the tolerance it is checked with.



**Result**: P is widest at 0.702 of its own ink height and B's upper bowl at 0.750; the per-face difference has mean -0.048, range 0.077, verdict FREE.

The two bowls' FEET — where each rejoins the stem — differ by -0.074 of the ink height (range 0.114, FREE), which is the larger of the two differences and the reason the widest heights differ at all.

Their widest right-reach differs by +0.059 of the ink width (FREE).

R against the same B row reads -0.032 (FREE).

### Bowl counters, attachment bands and crowns

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `B_belly_attach_hi_over_cap_height` | 46 | 0.436 | 0.545 | 0.468 | 0.019 | 0.109 | 0.030 | 0.040 | 0.39 | 0.457 | 0.463 | 0.464 | 0.485 | **FREE** |  |
| `B_belly_attach_lo_over_cap_height` | 46 | 0.058 | 0.149 | 0.102 | 0.016 | 0.091 | 0.030 | 0.162 | 0.26 | 0.109 | 0.107 | 0.105 | 0.089 | **FREE** |  |
| `B_belly_attach_span_over_cap_height` | 46 | 0.287 | 0.436 | 0.367 | 0.029 | 0.148 | 0.030 | 0.078 | 0.48 | 0.348 | 0.356 | 0.360 | 0.396 | **FREE** | CONTRADICTS-3FONT |
| `B_belly_counter_bottom_over_cap_height` | 46 | 0.045 | 0.149 | 0.094 | 0.022 | 0.103 | 0.030 | 0.233 | 0.67 | 0.108 | 0.105 | 0.104 | 0.068 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `B_belly_counter_left_over_ink_width` | 46 | 0.126 | 0.392 | 0.222 | 0.076 | 0.266 | 0.030 | 0.341 | 0.93 | 0.176 | 0.184 | 0.165 | 0.331 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `B_belly_counter_right_over_ink_width` | 46 | 0.784 | 0.874 | 0.819 | 0.020 | 0.089 | 0.030 | 0.025 | 0.20 | 0.820 | 0.809 | 0.835 | 0.815 | **FREE** |  |
| `B_belly_counter_top_over_cap_height` | 46 | 0.437 | 0.553 | 0.472 | 0.021 | 0.116 | 0.030 | 0.045 | 0.43 | 0.458 | 0.465 | 0.466 | 0.492 | **FREE** |  |
| `B_belly_stem_edge_over_ink_width` | 46 | 0.126 | 0.392 | 0.222 | 0.076 | 0.266 | 0.030 | 0.341 | 0.93 | 0.176 | 0.184 | 0.165 | 0.331 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `B_counter_attach_hi_over_cap_height` | 46 | 0.850 | 0.965 | 0.903 | 0.021 | 0.115 | 0.030 | 0.023 | 0.60 | 0.890 | 0.893 | 0.894 | 0.927 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `B_counter_attach_lo_over_cap_height` | 46 | 0.545 | 0.599 | 0.567 | 0.013 | 0.054 | 0.030 | 0.023 | 0.03 | 0.565 | 0.570 | 0.569 | 0.565 | **INVARIANT** |  |
| `B_counter_attach_span_over_cap_height` | 46 | 0.265 | 0.382 | 0.336 | 0.026 | 0.117 | 0.030 | 0.077 | 0.44 | 0.325 | 0.323 | 0.325 | 0.361 | **FREE** |  |
| `B_counter_counter_bottom_over_cap_height` | 46 | 0.545 | 0.597 | 0.565 | 0.013 | 0.052 | 0.030 | 0.023 | 0.08 | 0.565 | 0.568 | 0.569 | 0.560 | **INVARIANT** |  |
| `B_counter_counter_left_over_ink_width` | 46 | 0.126 | 0.391 | 0.223 | 0.076 | 0.264 | 0.030 | 0.340 | 0.93 | 0.176 | 0.184 | 0.165 | 0.331 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `B_counter_counter_right_over_ink_width` | 46 | 0.665 | 0.831 | 0.763 | 0.034 | 0.166 | 0.030 | 0.045 | 0.19 | 0.780 | 0.748 | 0.775 | 0.748 | **FREE** | CONTRADICTS-3FONT |
| `B_counter_counter_top_over_cap_height` | 46 | 0.851 | 0.972 | 0.907 | 0.024 | 0.120 | 0.030 | 0.026 | 0.66 | 0.892 | 0.895 | 0.896 | 0.936 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `B_counter_stem_edge_over_ink_width` | 46 | 0.126 | 0.391 | 0.223 | 0.076 | 0.264 | 0.030 | 0.340 | 0.93 | 0.176 | 0.184 | 0.165 | 0.331 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `P_attach_hi_over_cap_height` | 44 | 0.850 | 0.965 | 0.900 | 0.021 | 0.115 | 0.030 | 0.023 | 0.58 | 0.890 | 0.891 | 0.892 | 0.925 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `P_attach_lo_over_cap_height` | 44 | 0.411 | 0.537 | 0.495 | 0.028 | 0.126 | 0.030 | 0.057 | 0.16 | 0.511 | 0.492 | 0.494 | 0.482 | **FREE** |  |
| `P_attach_span_over_cap_height` | 44 | 0.319 | 0.496 | 0.405 | 0.040 | 0.177 | 0.030 | 0.099 | 0.40 | 0.379 | 0.399 | 0.398 | 0.444 | **FREE** |  |
| `P_counter_bottom_over_cap_height` | 44 | 0.409 | 0.537 | 0.491 | 0.030 | 0.129 | 0.030 | 0.061 | 0.22 | 0.511 | 0.489 | 0.493 | 0.473 | **FREE** |  |
| `P_counter_left_over_ink_width` | 44 | 0.135 | 0.380 | 0.226 | 0.075 | 0.245 | 0.030 | 0.334 | 0.93 | 0.179 | 0.194 | 0.173 | 0.343 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `P_counter_right_over_ink_width` | 44 | 0.775 | 0.865 | 0.812 | 0.021 | 0.090 | 0.030 | 0.026 | 0.22 | 0.818 | 0.802 | 0.826 | 0.804 | **FREE** |  |
| `P_counter_top_over_cap_height` | 44 | 0.851 | 0.976 | 0.904 | 0.023 | 0.124 | 0.030 | 0.025 | 0.64 | 0.891 | 0.895 | 0.894 | 0.934 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `P_stem_edge_over_ink_width` | 44 | 0.135 | 0.380 | 0.226 | 0.075 | 0.245 | 0.030 | 0.334 | 0.93 | 0.179 | 0.194 | 0.173 | 0.343 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `R_attach_hi_over_cap_height` | 46 | 0.850 | 0.964 | 0.902 | 0.020 | 0.114 | 0.030 | 0.022 | 0.59 | 0.891 | 0.891 | 0.893 | 0.925 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `R_attach_lo_over_cap_height` | 46 | 0.409 | 0.559 | 0.520 | 0.026 | 0.149 | 0.030 | 0.050 | 0.20 | 0.531 | 0.519 | 0.499 | 0.526 | **FREE** |  |
| `R_attach_span_over_cap_height` | 46 | 0.326 | 0.497 | 0.382 | 0.034 | 0.171 | 0.030 | 0.090 | 0.23 | 0.360 | 0.372 | 0.393 | 0.399 | **FREE** |  |
| `R_counter_bottom_over_cap_height` | 46 | 0.407 | 0.559 | 0.517 | 0.026 | 0.152 | 0.030 | 0.050 | 0.18 | 0.530 | 0.517 | 0.499 | 0.518 | **FREE** |  |
| `R_counter_left_over_ink_width` | 46 | 0.132 | 0.317 | 0.205 | 0.057 | 0.184 | 0.030 | 0.275 | 0.91 | 0.168 | 0.180 | 0.163 | 0.286 | **BANDED** | CONTRADICTS-3FONT SERIF-BREAKS-SANS-INVARIANT SERIF-OUTSIDE-SANS-RANGE |
| `R_counter_right_over_ink_width` | 46 | 0.561 | 0.848 | 0.736 | 0.068 | 0.287 | 0.030 | 0.093 | 0.68 | 0.782 | 0.733 | 0.791 | 0.658 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `R_counter_top_over_cap_height` | 46 | 0.851 | 0.974 | 0.906 | 0.024 | 0.123 | 0.030 | 0.026 | 0.67 | 0.892 | 0.894 | 0.895 | 0.936 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `R_stem_edge_over_ink_width` | 46 | 0.132 | 0.317 | 0.205 | 0.057 | 0.184 | 0.030 | 0.275 | 0.91 | 0.168 | 0.180 | 0.163 | 0.286 | **BANDED** | CONTRADICTS-3FONT SERIF-BREAKS-SANS-INVARIANT SERIF-OUTSIDE-SANS-RANGE |
| `a_attach_hi_over_x_height` | 46 | 0.371 | 0.640 | 0.476 | 0.063 | 0.268 | 0.030 | 0.133 | 0.31 | 0.458 | 0.478 | 0.538 | 0.445 | **FREE** | CONTRADICTS-3FONT |
| `a_attach_lo_over_x_height` | 46 | 0.161 | 0.391 | 0.273 | 0.059 | 0.229 | 0.030 | 0.218 | 0.58 | 0.274 | 0.277 | 0.343 | 0.218 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `a_attach_span_over_x_height` | 46 | 0.107 | 0.297 | 0.203 | 0.046 | 0.190 | 0.030 | 0.224 | 0.14 | 0.184 | 0.200 | 0.195 | 0.227 | **FREE** |  |
| `a_bowl_counter_top_over_x_height` | 46 | 0.417 | 0.888 | 0.535 | 0.133 | 0.471 | 0.030 | 0.248 | 0.31 | 0.486 | 0.524 | 0.672 | 0.489 | **FREE** | CONTRADICTS-3FONT |
| `a_counter_bottom_over_x_height` | 46 | 0.081 | 0.162 | 0.111 | 0.017 | 0.081 | 0.030 | 0.150 | 0.25 | 0.113 | 0.117 | 0.121 | 0.100 | **FREE** |  |
| `a_counter_left_over_ink_width` | 46 | 0.140 | 0.229 | 0.195 | 0.021 | 0.089 | 0.030 | 0.109 | 0.27 | 0.193 | 0.203 | 0.177 | 0.205 | **FREE** |  |
| `a_counter_right_over_ink_width` | 46 | 0.558 | 0.857 | 0.729 | 0.090 | 0.299 | 0.030 | 0.123 | 0.74 | 0.757 | 0.756 | 0.822 | 0.620 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `a_counter_top_over_x_height` | 46 | 0.417 | 0.888 | 0.535 | 0.133 | 0.471 | 0.030 | 0.248 | 0.31 | 0.486 | 0.524 | 0.672 | 0.489 | **FREE** | CONTRADICTS-3FONT |
| `a_crown_h_over_ink_width` | 46 | 0.424 | 0.557 | 0.495 | 0.038 | 0.134 | 0.030 | 0.077 | 0.29 | 0.503 | 0.518 | 0.502 | 0.466 | **FREE** |  |
| `a_crown_offset_over_ink_width` | 46 | -0.058 | 0.076 | 0.005 | 0.038 | 0.134 | 0.030 | 7.555 | 0.29 | -0.003 | -0.018 | -0.003 | 0.034 | **FREE** |  |
| `a_stem_edge_over_ink_width` | 46 | 0.557 | 0.857 | 0.729 | 0.090 | 0.300 | 0.030 | 0.123 | 0.74 | 0.757 | 0.756 | 0.822 | 0.620 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `b_attach_hi_over_x_height` | 46 | 0.612 | 0.835 | 0.702 | 0.073 | 0.223 | 0.030 | 0.104 | 0.57 | 0.687 | 0.692 | 0.626 | 0.776 | **BANDED** | CONTRADICTS-3FONT |
| `b_attach_lo_over_x_height` | 46 | 0.105 | 0.393 | 0.285 | 0.089 | 0.288 | 0.030 | 0.311 | 0.54 | 0.319 | 0.279 | 0.372 | 0.199 | **FREE** | CONTRADICTS-3FONT |
| `b_attach_span_over_x_height` | 46 | 0.219 | 0.694 | 0.417 | 0.156 | 0.475 | 0.030 | 0.375 | 0.59 | 0.369 | 0.413 | 0.254 | 0.577 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `b_counter_bottom_over_x_height` | 46 | 0.042 | 0.160 | 0.107 | 0.027 | 0.118 | 0.030 | 0.248 | 0.65 | 0.118 | 0.120 | 0.126 | 0.076 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `b_counter_left_over_ink_width` | 46 | 0.131 | 0.340 | 0.220 | 0.066 | 0.209 | 0.030 | 0.300 | 0.95 | 0.184 | 0.190 | 0.160 | 0.315 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `b_counter_right_over_ink_width` | 46 | 0.773 | 0.867 | 0.817 | 0.020 | 0.093 | 0.030 | 0.025 | 0.37 | 0.809 | 0.803 | 0.837 | 0.819 | **FREE** |  |
| `b_counter_top_over_x_height` | 46 | 0.842 | 0.934 | 0.885 | 0.020 | 0.092 | 0.030 | 0.022 | 0.35 | 0.881 | 0.877 | 0.874 | 0.902 | **FREE** |  |
| `b_crown_h_over_ink_width` | 46 | 0.490 | 0.660 | 0.556 | 0.042 | 0.170 | 0.030 | 0.076 | 0.81 | 0.531 | 0.546 | 0.521 | 0.612 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `b_crown_offset_over_ink_width` | 46 | -0.010 | 0.160 | 0.056 | 0.042 | 0.170 | 0.030 | 0.748 | 0.81 | 0.031 | 0.046 | 0.020 | 0.112 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `b_stem_edge_over_ink_width` | 46 | 0.131 | 0.340 | 0.220 | 0.066 | 0.209 | 0.030 | 0.300 | 0.95 | 0.184 | 0.190 | 0.160 | 0.315 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `d_attach_hi_over_x_height` | 46 | 0.614 | 0.899 | 0.718 | 0.092 | 0.285 | 0.030 | 0.128 | 0.52 | 0.689 | 0.722 | 0.628 | 0.804 | **FREE** | CONTRADICTS-3FONT |
| `d_attach_lo_over_x_height` | 46 | 0.160 | 0.387 | 0.298 | 0.070 | 0.227 | 0.030 | 0.236 | 0.59 | 0.318 | 0.304 | 0.371 | 0.225 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `d_attach_span_over_x_height` | 46 | 0.228 | 0.714 | 0.420 | 0.158 | 0.486 | 0.030 | 0.376 | 0.58 | 0.371 | 0.418 | 0.257 | 0.579 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `d_counter_bottom_over_x_height` | 46 | 0.066 | 0.158 | 0.115 | 0.019 | 0.092 | 0.030 | 0.165 | 0.33 | 0.117 | 0.123 | 0.125 | 0.099 | **FREE** |  |
| `d_counter_left_over_ink_width` | 46 | 0.133 | 0.224 | 0.183 | 0.021 | 0.092 | 0.030 | 0.113 | 0.29 | 0.191 | 0.194 | 0.164 | 0.182 | **FREE** |  |
| `d_counter_right_over_ink_width` | 46 | 0.660 | 0.869 | 0.776 | 0.066 | 0.209 | 0.030 | 0.085 | 0.88 | 0.814 | 0.798 | 0.836 | 0.686 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `d_counter_top_over_x_height` | 46 | 0.842 | 0.956 | 0.892 | 0.025 | 0.114 | 0.030 | 0.028 | 0.66 | 0.880 | 0.880 | 0.875 | 0.923 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `d_crown_h_over_ink_width` | 46 | 0.374 | 0.549 | 0.477 | 0.032 | 0.175 | 0.030 | 0.068 | 0.02 | 0.474 | 0.484 | 0.478 | 0.472 | **FREE** |  |
| `d_crown_offset_over_ink_width` | 46 | -0.049 | 0.126 | 0.023 | 0.032 | 0.175 | 0.030 | 1.388 | 0.02 | 0.026 | 0.016 | 0.022 | 0.028 | **FREE** |  |
| `d_stem_edge_over_ink_width` | 46 | 0.660 | 0.869 | 0.776 | 0.066 | 0.209 | 0.030 | 0.085 | 0.88 | 0.814 | 0.798 | 0.836 | 0.686 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `p_attach_hi_over_x_height` | 46 | 0.609 | 0.838 | 0.701 | 0.072 | 0.229 | 0.030 | 0.103 | 0.58 | 0.682 | 0.692 | 0.628 | 0.776 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `p_attach_lo_over_x_height` | 46 | 0.102 | 0.391 | 0.281 | 0.094 | 0.288 | 0.030 | 0.337 | 0.53 | 0.311 | 0.276 | 0.374 | 0.191 | **FREE** |  |
| `p_attach_span_over_x_height` | 46 | 0.219 | 0.720 | 0.420 | 0.162 | 0.501 | 0.030 | 0.386 | 0.58 | 0.370 | 0.416 | 0.254 | 0.585 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `p_counter_bottom_over_x_height` | 46 | 0.042 | 0.164 | 0.107 | 0.027 | 0.122 | 0.030 | 0.254 | 0.63 | 0.117 | 0.120 | 0.126 | 0.075 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `p_counter_left_over_ink_width` | 46 | 0.131 | 0.346 | 0.221 | 0.066 | 0.215 | 0.030 | 0.299 | 0.95 | 0.186 | 0.191 | 0.160 | 0.316 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `p_counter_right_over_ink_width` | 46 | 0.773 | 0.867 | 0.816 | 0.019 | 0.093 | 0.030 | 0.024 | 0.39 | 0.810 | 0.803 | 0.837 | 0.817 | **FREE** |  |
| `p_counter_top_over_x_height` | 46 | 0.836 | 0.934 | 0.885 | 0.020 | 0.098 | 0.030 | 0.022 | 0.33 | 0.881 | 0.877 | 0.873 | 0.901 | **FREE** |  |
| `p_crown_h_over_ink_width` | 46 | 0.297 | 0.650 | 0.545 | 0.059 | 0.353 | 0.030 | 0.108 | 0.20 | 0.532 | 0.533 | 0.518 | 0.583 | **FREE** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `p_crown_offset_over_ink_width` | 46 | -0.203 | 0.150 | 0.045 | 0.059 | 0.353 | 0.030 | 1.323 | 0.20 | 0.032 | 0.033 | 0.018 | 0.083 | **FREE** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `p_stem_edge_over_ink_width` | 46 | 0.131 | 0.346 | 0.221 | 0.066 | 0.215 | 0.030 | 0.299 | 0.95 | 0.186 | 0.191 | 0.160 | 0.316 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `q_attach_hi_over_x_height` | 46 | 0.612 | 0.906 | 0.716 | 0.090 | 0.293 | 0.030 | 0.126 | 0.53 | 0.685 | 0.722 | 0.628 | 0.802 | **FREE** | CONTRADICTS-3FONT |
| `q_attach_lo_over_x_height` | 46 | 0.170 | 0.389 | 0.296 | 0.073 | 0.219 | 0.030 | 0.247 | 0.56 | 0.312 | 0.303 | 0.372 | 0.224 | **BANDED** | CONTRADICTS-3FONT |
| `q_attach_span_over_x_height` | 46 | 0.224 | 0.708 | 0.420 | 0.159 | 0.485 | 0.030 | 0.377 | 0.57 | 0.373 | 0.420 | 0.256 | 0.578 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `q_counter_bottom_over_x_height` | 46 | 0.066 | 0.162 | 0.115 | 0.019 | 0.096 | 0.030 | 0.166 | 0.34 | 0.117 | 0.123 | 0.126 | 0.099 | **FREE** |  |
| `q_counter_left_over_ink_width` | 46 | 0.135 | 0.224 | 0.183 | 0.020 | 0.089 | 0.030 | 0.110 | 0.33 | 0.189 | 0.197 | 0.164 | 0.183 | **FREE** |  |
| `q_counter_right_over_ink_width` | 46 | 0.660 | 0.869 | 0.777 | 0.066 | 0.209 | 0.030 | 0.085 | 0.89 | 0.805 | 0.809 | 0.839 | 0.686 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |
| `q_counter_top_over_x_height` | 46 | 0.842 | 0.966 | 0.893 | 0.028 | 0.124 | 0.030 | 0.031 | 0.65 | 0.881 | 0.880 | 0.874 | 0.927 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `q_crown_h_over_ink_width` | 46 | 0.374 | 0.604 | 0.480 | 0.041 | 0.230 | 0.030 | 0.085 | 0.06 | 0.468 | 0.497 | 0.483 | 0.476 | **FREE** | CONTRADICTS-3FONT |
| `q_crown_offset_over_ink_width` | 46 | -0.104 | 0.126 | 0.020 | 0.041 | 0.230 | 0.030 | 2.042 | 0.06 | 0.032 | 0.003 | 0.017 | 0.024 | **FREE** | CONTRADICTS-3FONT |
| `q_stem_edge_over_ink_width` | 46 | 0.660 | 0.869 | 0.777 | 0.066 | 0.209 | 0.030 | 0.085 | 0.89 | 0.805 | 0.809 | 0.839 | 0.686 | **BANDED** | CONTRADICTS-3FONT SERIF-OUTSIDE-SANS-RANGE |

Extremes: `B_belly_attach_hi_over_cap_height` lo@face-34 hi@face-11; `B_belly_attach_lo_over_cap_height` lo@face-42 hi@face-34; `B_belly_attach_span_over_cap_height` lo@face-34 hi@face-11; `B_belly_counter_bottom_over_cap_height` lo@face-11 hi@face-34; `B_belly_counter_left_over_ink_width` lo@face-44 hi@face-11; `B_belly_counter_right_over_ink_width` lo@face-23 hi@face-44; `B_belly_counter_top_over_cap_height` lo@face-34 hi@face-11; `B_belly_stem_edge_over_ink_width` lo@face-44 hi@face-11; `B_counter_attach_hi_over_cap_height` lo@face-34 hi@face-11; `B_counter_attach_lo_over_cap_height` lo@face-60 hi@face-11; `B_counter_attach_span_over_cap_height` lo@face-34 hi@face-40; `B_counter_counter_bottom_over_cap_height` lo@face-60 hi@face-11; `B_counter_counter_left_over_ink_width` lo@face-44 hi@face-11; `B_counter_counter_right_over_ink_width` lo@face-10 hi@face-07; `B_counter_counter_top_over_cap_height` lo@face-34 hi@face-11; `B_counter_stem_edge_over_ink_width` lo@face-44 hi@face-11; `P_attach_hi_over_cap_height` lo@face-34 hi@face-11; `P_attach_lo_over_cap_height` lo@face-44 hi@face-77; `P_attach_span_over_cap_height` lo@face-34 hi@face-44; `P_counter_bottom_over_cap_height` lo@face-44 hi@face-77; `P_counter_left_over_ink_width` lo@face-44 hi@face-11; `P_counter_right_over_ink_width` lo@face-23 hi@face-44; `P_counter_top_over_cap_height` lo@face-34 hi@face-11; `P_stem_edge_over_ink_width` lo@face-44 hi@face-11; `R_attach_hi_over_cap_height` lo@face-34 hi@face-11; `R_attach_lo_over_cap_height` lo@face-44 hi@face-76; `R_attach_span_over_cap_height` lo@face-34 hi@face-44; `R_counter_bottom_over_cap_height` lo@face-44 hi@face-76; `R_counter_left_over_ink_width` lo@face-44 hi@face-66; `R_counter_right_over_ink_width` lo@face-20 hi@face-44; `R_counter_top_over_cap_height` lo@face-34 hi@face-11; `R_stem_edge_over_ink_width` lo@face-44 hi@face-66; `a_attach_hi_over_x_height` lo@face-20 hi@face-45; `a_attach_lo_over_x_height` lo@face-67 hi@face-34; `a_attach_span_over_x_height` lo@face-16 hi@face-43; `a_bowl_counter_top_over_x_height` lo@face-20 hi@face-45; `a_counter_bottom_over_x_height` lo@face-60 hi@face-34; `a_counter_left_over_ink_width` lo@face-60 hi@face-43; `a_counter_right_over_ink_width` lo@face-20 hi@face-59; `a_counter_top_over_x_height` lo@face-20 hi@face-45; `a_crown_h_over_ink_width` lo@face-39 hi@face-50; `a_crown_offset_over_ink_width` lo@face-50 hi@face-39; `a_stem_edge_over_ink_width` lo@face-20 hi@face-59; `b_attach_hi_over_x_height` lo@face-34 hi@face-42; `b_attach_lo_over_x_height` lo@face-54 hi@face-34; `b_attach_span_over_x_height` lo@face-34 hi@face-43; `b_counter_bottom_over_x_height` lo@face-20 hi@face-34; `b_counter_left_over_ink_width` lo@face-44 hi@face-48; `b_counter_right_over_ink_width` lo@face-23 hi@face-44; `b_counter_top_over_x_height` lo@face-34 hi@face-42; `b_crown_h_over_ink_width` lo@face-72 hi@face-11; `b_crown_offset_over_ink_width` lo@face-72 hi@face-11; `b_stem_edge_over_ink_width` lo@face-44 hi@face-48; `d_attach_hi_over_x_height` lo@face-52 hi@face-54; `d_attach_lo_over_x_height` lo@face-11 hi@face-34; `d_attach_span_over_x_height` lo@face-34 hi@face-42; `d_counter_bottom_over_x_height` lo@face-42 hi@face-52; `d_counter_left_over_ink_width` lo@face-60 hi@face-23; `d_counter_right_over_ink_width` lo@face-48 hi@face-44; `d_counter_top_over_x_height` lo@face-52 hi@face-40; `d_crown_h_over_ink_width` lo@face-48 hi@face-53; `d_crown_offset_over_ink_width` lo@face-53 hi@face-48; `d_stem_edge_over_ink_width` lo@face-48 hi@face-44; `p_attach_hi_over_x_height` lo@face-34 hi@face-11; `p_attach_lo_over_x_height` lo@face-54 hi@face-34; `p_attach_span_over_x_height` lo@face-34 hi@face-42; `p_counter_bottom_over_x_height` lo@face-20 hi@face-34; `p_counter_left_over_ink_width` lo@face-44 hi@face-48; `p_counter_right_over_ink_width` lo@face-23 hi@face-44; `p_counter_top_over_x_height` lo@face-34 hi@face-42; `p_crown_h_over_ink_width` lo@face-20 hi@face-11; `p_crown_offset_over_ink_width` lo@face-20 hi@face-11; `p_stem_edge_over_ink_width` lo@face-44 hi@face-48; `q_attach_hi_over_x_height` lo@face-34 hi@face-54; `q_attach_lo_over_x_height` lo@face-40 hi@face-34; `q_attach_span_over_x_height` lo@face-34 hi@face-43; `q_counter_bottom_over_x_height` lo@face-42 hi@face-34; `q_counter_left_over_ink_width` lo@face-44 hi@face-23; `q_counter_right_over_ink_width` lo@face-48 hi@face-44; `q_counter_top_over_x_height` lo@face-34 hi@face-11; `q_crown_h_over_ink_width` lo@face-48 hi@face-53; `q_crown_offset_over_ink_width` lo@face-53 hi@face-48; `q_stem_edge_over_ink_width` lo@face-48 hi@face-44

### P and R bowl-widest (REVIEW-V2 B3b)

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `B_upper_foot_over_ink_height` | 46 | 0.545 | 0.596 | 0.565 | 0.013 | 0.051 | 0.030 | 0.023 | 0.09 | 0.565 | 0.568 | 0.569 | 0.560 | **INVARIANT** |  |
| `B_upper_widest_counterband_v_over_ink_height` | 46 | 0.723 | 0.778 | 0.750 | 0.012 | 0.055 | 0.030 | 0.016 | 0.52 | 0.741 | 0.750 | 0.744 | 0.762 | **INVARIANT** |  |
| `B_upper_widest_reach_over_ink_width` | 46 | 0.867 | 0.983 | 0.940 | 0.025 | 0.116 | 0.030 | 0.027 | 0.22 | 0.957 | 0.937 | 0.942 | 0.926 | **FREE** |  |
| `P_bowl_foot_over_ink_height` | 44 | 0.409 | 0.537 | 0.491 | 0.031 | 0.129 | 0.030 | 0.063 | 0.23 | 0.511 | 0.488 | 0.493 | 0.472 | **FREE** |  |
| `P_bowl_widest_v_over_ink_height` | 44 | 0.657 | 0.750 | 0.702 | 0.015 | 0.093 | 0.030 | 0.022 | 0.22 | 0.702 | 0.698 | 0.693 | 0.712 | **FREE** |  |
| `P_bowl_widest_reach_over_ink_width` | 44 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.030 | 0.000 | 0.07 | 1.000 | 1.000 | 1.000 | 1.000 | **INVARIANT** |  |
| `R_bowl_foot_over_ink_height` | 46 | 0.407 | 0.559 | 0.517 | 0.026 | 0.152 | 0.030 | 0.051 | 0.18 | 0.530 | 0.517 | 0.499 | 0.520 | **FREE** |  |
| `R_bowl_widest_v_over_ink_height` | 46 | 0.656 | 0.759 | 0.718 | 0.021 | 0.103 | 0.030 | 0.029 | 0.53 | 0.716 | 0.716 | 0.696 | 0.737 | **FREE** |  |
| `R_bowl_widest_reach_over_ink_width` | 46 | 0.690 | 1.000 | 0.905 | 0.071 | 0.310 | 0.030 | 0.079 | 0.71 | 0.954 | 0.917 | 0.956 | 0.818 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |

Extremes: `B_upper_foot_over_ink_height` lo@face-54 hi@face-30; `B_upper_widest_counterband_v_over_ink_height` lo@face-74 hi@face-43; `B_upper_widest_reach_over_ink_width` lo@face-10 hi@face-07; `P_bowl_foot_over_ink_height` lo@face-44 hi@face-77; `P_bowl_widest_v_over_ink_height` lo@face-44 hi@face-39; `P_bowl_widest_reach_over_ink_width` lo@face-30 hi@face-23; `R_bowl_foot_over_ink_height` lo@face-44 hi@face-76; `R_bowl_widest_v_over_ink_height` lo@face-44 hi@face-14; `R_bowl_widest_reach_over_ink_width` lo@face-20 hi@face-41

### b -> d / p / q mirror defects

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `b_vs_d_bowl_reach_delta` | 46 | -0.257 | 0.058 | -0.007 | 0.042 | 0.315 | 0.030 | 5.692 | 0.12 | -0.003 | 0.001 | 0.008 | -0.029 | **FREE** |  |
| `b_vs_d_mirror_ink_defect` | 46 | 0.001 | 0.289 | 0.070 | 0.084 | 0.288 | 0.030 | 1.205 | 0.58 | 0.019 | 0.064 | 0.009 | 0.160 | **BANDED** |  |
| `b_vs_d_mirror_ink_defect_full` | 46 | 0.001 | 0.293 | 0.081 | 0.095 | 0.292 | 0.030 | 1.175 | 0.74 | 0.018 | 0.063 | 0.009 | 0.200 | **BANDED** |  |
| `b_vs_d_skeleton_rms_over_lc_stem` | 46 | 0.001 | 0.335 | 0.061 | 0.078 | 0.335 | 0.100 | 1.278 | 0.42 | 0.020 | 0.062 | 0.011 | 0.132 | **FREE** |  |
| `b_vs_d_skeleton_runcount_mismatch` | 46 | 0.000 | 0.313 | 0.057 | 0.075 | 0.313 | 0.030 | 1.318 | 0.50 | 0.010 | 0.062 | 0.006 | 0.128 | **FREE** | CONTRADICTS-3FONT |
| `b_vs_p_bowl_reach_delta` | 46 | -0.115 | 0.047 | -0.007 | 0.027 | 0.162 | 0.030 | 3.976 | 0.20 | 0.001 | 0.002 | 0.000 | -0.024 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `b_vs_p_mirror_ink_defect` | 46 | 0.001 | 0.280 | 0.077 | 0.085 | 0.279 | 0.030 | 1.099 | 0.64 | 0.029 | 0.066 | 0.009 | 0.174 | **BANDED** | CONTRADICTS-3FONT |
| `b_vs_p_skeleton_rms_over_lc_stem` | 46 | 0.001 | 0.283 | 0.068 | 0.076 | 0.282 | 0.100 | 1.120 | 0.52 | 0.029 | 0.067 | 0.008 | 0.144 | **FREE** |  |
| `b_vs_p_skeleton_runcount_mismatch` | 46 | 0.000 | 0.307 | 0.059 | 0.071 | 0.307 | 0.030 | 1.208 | 0.45 | 0.023 | 0.064 | 0.006 | 0.124 | **FREE** | CONTRADICTS-3FONT |
| `b_vs_q_bowl_reach_delta` | 46 | -0.067 | 0.100 | -0.002 | 0.024 | 0.167 | 0.030 | 12.546 | 0.01 | -0.006 | 0.000 | 0.000 | -0.001 | **FREE** |  |
| `b_vs_q_mirror_ink_defect` | 46 | 0.002 | 0.093 | 0.028 | 0.022 | 0.092 | 0.030 | 0.765 | 0.32 | 0.030 | 0.023 | 0.010 | 0.043 | **FREE** |  |
| `b_vs_q_skeleton_rms_over_lc_stem` | 46 | 0.002 | 0.084 | 0.026 | 0.020 | 0.082 | 0.100 | 0.782 | 0.23 | 0.030 | 0.024 | 0.010 | 0.036 | **FREE** |  |
| `b_vs_q_skeleton_runcount_mismatch` | 46 | 0.000 | 0.073 | 0.021 | 0.019 | 0.073 | 0.030 | 0.940 | 0.29 | 0.027 | 0.014 | 0.005 | 0.031 | **FREE** |  |

Extremes: `b_vs_d_bowl_reach_delta` lo@face-20 hi@face-34; `b_vs_d_mirror_ink_defect` lo@face-29 hi@face-20; `b_vs_d_mirror_ink_defect_full` lo@face-29 hi@face-20; `b_vs_d_skeleton_rms_over_lc_stem` lo@face-29 hi@face-20; `b_vs_d_skeleton_runcount_mismatch` lo@face-02 hi@face-54; `b_vs_p_bowl_reach_delta` lo@face-11 hi@face-05; `b_vs_p_mirror_ink_defect` lo@face-30 hi@face-11; `b_vs_p_skeleton_rms_over_lc_stem` lo@face-30 hi@face-20; `b_vs_p_skeleton_runcount_mismatch` lo@face-02 hi@face-54; `b_vs_q_bowl_reach_delta` lo@face-42 hi@face-20; `b_vs_q_mirror_ink_defect` lo@face-30 hi@face-20; `b_vs_q_skeleton_rms_over_lc_stem` lo@face-48 hi@face-42; `b_vs_q_skeleton_runcount_mismatch` lo@face-02 hi@face-42

### s / S skeleton symmetry

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `S_skeleton_mirror_mismatch` | 46 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.030 | — | 1.00 | 0.000 | 0.000 | 0.000 | 0.000 | **INVARIANT** |  |
| `S_skeleton_mirror_rms_over_ink_width` | 46 | 0.161 | 0.375 | 0.257 | 0.059 | 0.214 | 0.030 | 0.230 | 0.58 | 0.258 | 0.311 | 0.288 | 0.196 | **BANDED** |  |
| `S_skeleton_point_mismatch` | 46 | 0.000 | 0.133 | 0.051 | 0.034 | 0.133 | 0.030 | 0.674 | 0.17 | 0.048 | 0.028 | 0.056 | 0.066 | **FREE** |  |
| `S_skeleton_point_rms_over_ink_width` | 46 | 0.004 | 0.069 | 0.036 | 0.014 | 0.065 | 0.030 | 0.390 | 0.02 | 0.038 | 0.037 | 0.035 | 0.033 | **FREE** |  |
| `s_skeleton_mirror_mismatch` | 46 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.030 | — | 1.00 | 0.000 | 0.000 | 0.000 | 0.000 | **INVARIANT** |  |
| `s_skeleton_mirror_rms_over_ink_width` | 46 | 0.139 | 0.381 | 0.249 | 0.058 | 0.242 | 0.030 | 0.234 | 0.66 | 0.255 | 0.306 | 0.277 | 0.183 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `s_skeleton_point_mismatch` | 46 | 0.000 | 0.160 | 0.057 | 0.035 | 0.160 | 0.030 | 0.610 | 0.13 | 0.065 | 0.043 | 0.043 | 0.070 | **FREE** |  |
| `s_skeleton_point_rms_over_ink_width` | 46 | 0.010 | 0.069 | 0.037 | 0.012 | 0.059 | 0.030 | 0.326 | 0.02 | 0.038 | 0.039 | 0.038 | 0.035 | **FREE** |  |

Extremes: `S_skeleton_mirror_mismatch` lo@face-01 hi@face-01; `S_skeleton_mirror_rms_over_ink_width` lo@face-40 hi@face-44; `S_skeleton_point_mismatch` lo@face-45 hi@face-40; `S_skeleton_point_rms_over_ink_width` lo@face-72 hi@face-30; `s_skeleton_mirror_mismatch` lo@face-01 hi@face-01; `s_skeleton_mirror_rms_over_ink_width` lo@face-19 hi@face-44; `s_skeleton_point_mismatch` lo@face-49 hi@face-39; `s_skeleton_point_rms_over_ink_width` lo@face-07 hi@face-30

### Double-storey g

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `g_depth_over_descender` | 46 | 0.957 | 1.000 | 0.995 | 0.010 | 0.043 | 0.030 | 0.010 | 0.05 | 0.994 | 0.998 | 0.998 | 0.992 | **INVARIANT** |  |
| `g_ear_end_h_over_ink_width` | 26 | 0.447 | 1.000 | 0.784 | 0.257 | 0.553 | 0.030 | 0.328 | 0.16 | 0.911 | 0.675 | 0.469 | 0.783 | **FREE** |  |
| `g_ear_end_v_over_x_height` | 26 | 0.995 | 1.186 | 1.035 | 0.043 | 0.190 | 0.030 | 0.042 | 0.22 | 1.067 | 1.017 | 1.024 | 1.025 | **FREE** |  |
| `g_counter_bottom_over_x_height` | 28 | 0.270 | 0.451 | 0.385 | 0.047 | 0.181 | 0.030 | 0.121 | 0.20 | 0.418 | 0.383 | 0.382 | 0.369 | **FREE** |  |
| `g_counter_counter_bottom_over_x_height` | 28 | 0.296 | 0.518 | 0.436 | 0.052 | 0.223 | 0.030 | 0.119 | 0.31 | 0.479 | 0.443 | 0.450 | 0.411 | **FREE** |  |
| `g_counter_counter_left_over_ink_width` | 28 | 0.186 | 0.308 | 0.230 | 0.027 | 0.122 | 0.030 | 0.116 | 0.04 | 0.232 | 0.220 | 0.227 | 0.233 | **FREE** |  |
| `g_counter_counter_right_over_ink_width` | 28 | 0.574 | 0.742 | 0.677 | 0.036 | 0.168 | 0.030 | 0.053 | 0.46 | 0.709 | 0.689 | 0.702 | 0.654 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `g_counter_counter_top_over_x_height` | 28 | 0.873 | 0.981 | 0.917 | 0.027 | 0.108 | 0.030 | 0.030 | 0.66 | 0.898 | 0.893 | 0.885 | 0.938 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `g_counter_height_over_loop_height` | 28 | 1.068 | 1.912 | 1.519 | 0.218 | 0.844 | 0.030 | 0.144 | 0.40 | 1.697 | 1.613 | 1.543 | 1.388 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `g_counter_ink_bottom_over_x_height` | 28 | 0.231 | 0.396 | 0.333 | 0.044 | 0.166 | 0.030 | 0.131 | 0.12 | 0.358 | 0.323 | 0.313 | 0.327 | **FREE** |  |
| `g_counter_ink_left_over_ink_width` | 28 | 0.007 | 0.115 | 0.056 | 0.025 | 0.108 | 0.030 | 0.443 | 0.14 | 0.070 | 0.044 | 0.065 | 0.053 | **FREE** |  |
| `g_counter_ink_right_over_ink_width` | 28 | 0.757 | 0.903 | 0.850 | 0.032 | 0.146 | 0.030 | 0.037 | 0.31 | 0.871 | 0.862 | 0.866 | 0.832 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `g_counter_ink_top_over_x_height` | 28 | 0.995 | 1.032 | 1.019 | 0.008 | 0.037 | 0.030 | 0.008 | 0.03 | 1.018 | 1.018 | 1.024 | 1.020 | **INVARIANT** |  |
| `g_counter_left_over_ink_width` | 28 | 0.101 | 0.206 | 0.143 | 0.025 | 0.104 | 0.030 | 0.173 | 0.07 | 0.151 | 0.132 | 0.146 | 0.144 | **FREE** |  |
| `g_counter_right_over_ink_width` | 28 | 0.665 | 0.823 | 0.763 | 0.033 | 0.157 | 0.030 | 0.043 | 0.41 | 0.790 | 0.775 | 0.784 | 0.743 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `g_counter_top_over_x_height` | 28 | 0.941 | 1.006 | 0.968 | 0.016 | 0.066 | 0.030 | 0.016 | 0.53 | 0.958 | 0.956 | 0.954 | 0.979 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `g_link_waist_h_over_ink_width` | 28 | 0.116 | 0.334 | 0.192 | 0.046 | 0.218 | 0.030 | 0.242 | 0.35 | 0.159 | 0.191 | 0.116 | 0.215 | **FREE** |  |
| `g_link_waist_over_lc_stem` | 28 | 0.388 | 1.105 | 0.735 | 0.169 | 0.717 | 0.100 | 0.230 | 0.83 | 0.879 | 0.841 | 1.105 | 0.591 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `g_link_waist_v_over_x_height` | 28 | 0.223 | 0.378 | 0.299 | 0.040 | 0.155 | 0.030 | 0.135 | 0.08 | 0.297 | 0.298 | 0.246 | 0.305 | **FREE** |  |
| `g_loop_depth_over_x_height` | 28 | -0.716 | -0.330 | -0.464 | 0.094 | 0.386 | 0.030 | 0.203 | 0.29 | -0.395 | -0.434 | -0.460 | -0.512 | **FREE** |  |
| `g_loop_left_over_ink_width` | 28 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.030 | 0.644 | 0.11 | 0.000 | 0.000 | 0.000 | 0.000 | **INVARIANT** |  |
| `g_loop_right_over_ink_width` | 28 | 0.886 | 1.000 | 0.958 | 0.036 | 0.114 | 0.030 | 0.038 | 0.09 | 0.965 | 0.969 | 0.919 | 0.953 | **FREE** |  |
| `g_tail_terminal_over_descender` | 20 | -0.636 | -0.080 | -0.312 | 0.139 | 0.556 | 0.030 | 0.445 | 0.27 | -0.342 | -0.391 | -0.278 | -0.080 | **FREE** | SUBSET-POPULATION |

Extremes: `g_depth_over_descender` lo@face-07 hi@face-02; `g_ear_end_h_over_ink_width` lo@face-10 hi@face-01; `g_ear_end_v_over_x_height` lo@face-15 hi@face-32; `g_counter_bottom_over_x_height` lo@face-11 hi@face-05; `g_counter_counter_bottom_over_x_height` lo@face-11 hi@face-05; `g_counter_counter_left_over_ink_width` lo@face-01 hi@face-40; `g_counter_counter_right_over_ink_width` lo@face-39 hi@face-09; `g_counter_counter_top_over_x_height` lo@face-10 hi@face-11; `g_counter_height_over_loop_height` lo@face-20 hi@face-58; `g_counter_ink_bottom_over_x_height` lo@face-10 hi@face-19; `g_counter_ink_left_over_ink_width` lo@face-67 hi@face-32; `g_counter_ink_right_over_ink_width` lo@face-39 hi@face-09; `g_counter_ink_top_over_x_height` lo@face-15 hi@face-11; `g_counter_left_over_ink_width` lo@face-67 hi@face-40; `g_counter_right_over_ink_width` lo@face-39 hi@face-09; `g_counter_top_over_x_height` lo@face-05 hi@face-11; `g_link_waist_h_over_ink_width` lo@face-16 hi@face-54; `g_link_waist_over_lc_stem` lo@face-54 hi@face-16; `g_link_waist_v_over_x_height` lo@face-10 hi@face-54; `g_loop_depth_over_x_height` lo@face-20 hi@face-41; `g_loop_left_over_ink_width` lo@face-05 hi@face-11; `g_loop_right_over_ink_width` lo@face-39 hi@face-15; `g_tail_terminal_over_descender` lo@face-07 hi@face-39

### Spur reach and stem inset

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `a_stem_inset_over_lc_stem` | 46 | 0.000 | 1.297 | 0.435 | 0.454 | 1.297 | 0.100 | 1.044 | 0.64 | 0.314 | 0.248 | 0.037 | 0.958 | **BANDED** |  |
| `a_stem_inset_over_ink_width` | 46 | 0.000 | 0.252 | 0.083 | 0.087 | 0.252 | 0.030 | 1.049 | 0.68 | 0.055 | 0.047 | 0.005 | 0.186 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |

Extremes: `a_stem_inset_over_lc_stem` lo@face-07 hi@face-20; `a_stem_inset_over_ink_width` lo@face-07 hi@face-20

### l and t tails

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `l_tail_reach_over_lc_stem` | 46 | -0.001 | 1.839 | 0.515 | 0.544 | 1.840 | 0.100 | 1.056 | 0.16 | 0.387 | 0.382 | 0.343 | 0.844 | **FREE** | CONTRADICTS-3FONT |
| `l_tail_reach_over_ink_width` | 46 | -0.001 | 0.641 | 0.206 | 0.216 | 0.642 | 0.030 | 1.047 | 0.10 | 0.175 | 0.189 | 0.125 | 0.304 | **FREE** | CONTRADICTS-3FONT |
| `l_tail_terminal_over_x_height` | 25 | 0.043 | 0.319 | 0.100 | 0.055 | 0.276 | 0.030 | 0.551 | 0.42 | 0.133 | 0.152 | 0.120 | 0.070 | **FREE** | SERIF-OUTSIDE-SANS-RANGE |
| `t_tail_reach_over_lc_stem` | 46 | -0.004 | 2.636 | 1.465 | 0.621 | 2.640 | 0.100 | 0.424 | 0.17 | 1.446 | 1.760 | 1.036 | 1.575 | **FREE** |  |
| `t_tail_reach_over_ink_width` | 46 | -0.001 | 0.532 | 0.391 | 0.145 | 0.533 | 0.030 | 0.372 | 0.30 | 0.413 | 0.465 | 0.245 | 0.424 | **FREE** |  |
| `t_tail_terminal_over_x_height` | 41 | 0.089 | 0.199 | 0.133 | 0.020 | 0.110 | 0.030 | 0.153 | 0.13 | 0.139 | 0.136 | 0.139 | 0.123 | **FREE** |  |

Extremes: `l_tail_reach_over_lc_stem` lo@face-63 hi@face-60; `l_tail_reach_over_ink_width` lo@face-63 hi@face-60; `l_tail_terminal_over_x_height` lo@face-11 hi@face-01; `t_tail_reach_over_lc_stem` lo@face-72 hi@face-44; `t_tail_reach_over_ink_width` lo@face-72 hi@face-60; `t_tail_terminal_over_x_height` lo@face-48 hi@face-74

### Digit lower terminals

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `five_lower_terminal_shear_h_over_ink_width` | 45 | 0.031 | 0.898 | 0.126 | 0.129 | 0.868 | 0.030 | 1.020 | 0.07 | 0.107 | 0.085 | 0.180 | 0.134 | **FREE** |  |
| `five_lower_terminal_shear_left_over_ink_width` | 45 | 0.000 | 0.819 | 0.061 | 0.124 | 0.819 | 0.030 | 2.033 | 0.08 | 0.034 | 0.036 | 0.125 | 0.057 | **FREE** | CONTRADICTS-3FONT |
| `five_lower_terminal_v_over_ink_height` | 46 | 0.071 | 0.447 | 0.230 | 0.069 | 0.376 | 0.030 | 0.302 | 0.32 | 0.264 | 0.189 | 0.277 | 0.196 | **FREE** | CONTRADICTS-3FONT |
| `nine_lower_terminal_shear_h_over_ink_width` | 39 | 0.073 | 0.511 | 0.297 | 0.173 | 0.438 | 0.030 | 0.584 | 0.28 | 0.190 | 0.399 | 0.228 | 0.372 | **FREE** | CONTRADICTS-3FONT |
| `nine_lower_terminal_shear_left_over_ink_width` | 39 | 0.005 | 0.382 | 0.202 | 0.148 | 0.378 | 0.030 | 0.736 | 0.30 | 0.101 | 0.284 | 0.151 | 0.273 | **FREE** | CONTRADICTS-3FONT |
| `nine_lower_terminal_v_over_ink_height` | 46 | 0.015 | 0.450 | 0.217 | 0.113 | 0.435 | 0.030 | 0.521 | 0.09 | 0.255 | 0.161 | 0.229 | 0.216 | **FREE** | CONTRADICTS-3FONT |
| `three_lower_terminal_shear_h_over_ink_width` | 45 | 0.036 | 0.226 | 0.102 | 0.031 | 0.191 | 0.030 | 0.305 | 0.17 | 0.102 | 0.083 | 0.100 | 0.118 | **FREE** |  |
| `three_lower_terminal_shear_left_over_ink_width` | 45 | 0.000 | 0.129 | 0.036 | 0.037 | 0.129 | 0.030 | 1.027 | 0.03 | 0.026 | 0.035 | 0.042 | 0.041 | **FREE** | CONTRADICTS-3FONT |
| `three_lower_terminal_v_over_ink_height` | 46 | 0.091 | 0.385 | 0.237 | 0.065 | 0.294 | 0.030 | 0.276 | 0.19 | 0.271 | 0.198 | 0.257 | 0.221 | **FREE** |  |

Extremes: `five_lower_terminal_shear_h_over_ink_width` lo@face-47 hi@face-60; `five_lower_terminal_shear_left_over_ink_width` lo@face-47 hi@face-60; `five_lower_terminal_v_over_ink_height` lo@face-20 hi@face-60; `nine_lower_terminal_shear_h_over_ink_width` lo@face-45 hi@face-23; `nine_lower_terminal_shear_left_over_ink_width` lo@face-58 hi@face-72; `nine_lower_terminal_v_over_ink_height` lo@face-34 hi@face-39; `three_lower_terminal_shear_h_over_ink_width` lo@face-50 hi@face-39; `three_lower_terminal_shear_left_over_ink_width` lo@face-47 hi@face-34; `three_lower_terminal_v_over_ink_height` lo@face-43 hi@face-39

### Optical centre (B / eight waist vs H bar)

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `B_waist_over_cap_height` | 46 | 0.505 | 0.582 | 0.529 | 0.015 | 0.077 | 0.030 | 0.029 | 0.23 | 0.520 | 0.527 | 0.526 | 0.539 | **FREE** |  |
| `B_vs_H_waist_bar_delta` | 46 | -0.009 | 0.078 | 0.015 | 0.016 | 0.087 | 0.030 | 1.093 | 0.23 | 0.006 | 0.012 | 0.013 | 0.026 | **FREE** |  |
| `eight_vs_H_waist_bar_delta` | 46 | -0.035 | 0.050 | 0.014 | 0.018 | 0.085 | 0.030 | 1.255 | 0.19 | 0.010 | 0.003 | 0.018 | 0.024 | **FREE** |  |
| `eight_waist_over_cap_height` | 46 | 0.475 | 0.572 | 0.528 | 0.016 | 0.097 | 0.030 | 0.031 | 0.19 | 0.524 | 0.518 | 0.532 | 0.537 | **FREE** |  |

Extremes: `B_waist_over_cap_height` lo@face-32 hi@face-11; `B_vs_H_waist_bar_delta` lo@face-41 hi@face-11; `eight_vs_H_waist_bar_delta` lo@face-65 hi@face-59; `eight_waist_over_cap_height` lo@face-01 hi@face-40

### Descending tails (j / y / g)

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `j_depth_over_descender` | 46 | 0.809 | 1.000 | 0.976 | 0.042 | 0.191 | 0.030 | 0.043 | 0.12 | 0.982 | 0.976 | 0.949 | 0.988 | **FREE** |  |
| `j_tail_left_travel_over_descender` | 46 | 0.000 | 0.984 | 0.577 | 0.210 | 0.984 | 0.030 | 0.364 | 0.03 | 0.567 | 0.514 | 0.603 | 0.610 | **FREE** |  |
| `j_tail_terminal_over_descender` | 37 | -0.805 | -0.205 | -0.593 | 0.110 | 0.600 | 0.030 | 0.185 | 0.05 | -0.594 | -0.634 | -0.561 | -0.581 | **FREE** |  |
| `y_depth_over_descender` | 46 | 0.864 | 1.000 | 0.978 | 0.029 | 0.136 | 0.030 | 0.030 | 0.12 | 0.977 | 0.966 | 0.971 | 0.992 | **FREE** |  |
| `y_tail_terminal_over_descender` | 25 | -0.735 | -0.195 | -0.583 | 0.105 | 0.540 | 0.030 | 0.180 | 0.08 | -0.575 | -0.644 | -0.607 | -0.558 | **FREE** | CONTRADICTS-3FONT |

Extremes: `j_depth_over_descender` lo@face-60 hi@face-01; `j_tail_left_travel_over_descender` lo@face-59 hi@face-19; `j_tail_terminal_over_descender` lo@face-48 hi@face-19; `y_depth_over_descender` lo@face-63 hi@face-02; `y_tail_terminal_over_descender` lo@face-09 hi@face-19

### Sharing congruence (cross-glyph)

| Property | n | min | max | mean | sd | range | tol | CV | eta2 | grot | hum | geom | serif | verdict | flags |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |
| `P_vs_B_upper_foot_delta` | 44 | -0.141 | -0.028 | -0.074 | 0.028 | 0.114 | 0.030 | 0.378 | 0.20 | -0.054 | -0.080 | -0.076 | -0.086 | **FREE** |  |
| `P_vs_B_upper_reach_delta` | 44 | 0.017 | 0.133 | 0.059 | 0.025 | 0.116 | 0.030 | 0.430 | 0.20 | 0.043 | 0.063 | 0.058 | 0.073 | **FREE** |  |
| `P_vs_B_upper_widest_delta` | 44 | -0.087 | -0.009 | -0.048 | 0.015 | 0.077 | 0.030 | 0.313 | 0.13 | -0.039 | -0.051 | -0.052 | -0.050 | **FREE** |  |
| `P_vs_R_bowl_widest_delta` | 44 | -0.048 | 0.011 | -0.015 | 0.014 | 0.059 | 0.030 | 0.915 | 0.31 | -0.014 | -0.017 | -0.003 | -0.025 | **FREE** |  |
| `R_vs_B_upper_widest_delta` | 46 | -0.087 | -0.000 | -0.032 | 0.017 | 0.087 | 0.030 | 0.539 | 0.31 | -0.025 | -0.034 | -0.049 | -0.025 | **FREE** |  |
| `a@double_storey_vs_b_bowl_ceiling_delta` | 40 | -0.501 | -0.355 | -0.402 | 0.029 | 0.147 | 0.030 | 0.073 | 0.10 | -0.395 | -0.393 | -0.404 | -0.413 | **FREE** | CONTRADICTS-3FONT |
| `a@double_storey_vs_b_bowl_floor_delta` | 40 | -0.019 | 0.051 | 0.005 | 0.018 | 0.069 | 0.030 | 3.688 | 0.65 | -0.004 | -0.004 | -0.011 | 0.024 | **BANDED** | SERIF-OUTSIDE-SANS-RANGE |
| `a@double_storey_vs_b_bowl_left_delta` | 40 | -0.002 | 0.164 | 0.058 | 0.050 | 0.166 | 0.030 | 0.870 | 0.03 | 0.058 | 0.059 | 0.035 | 0.065 | **FREE** |  |
| `a@double_storey_vs_b_bowl_max_delta` | 40 | 0.355 | 0.501 | 0.402 | 0.029 | 0.147 | 0.030 | 0.073 | 0.10 | 0.395 | 0.393 | 0.404 | 0.413 | **FREE** | CONTRADICTS-3FONT |
| `a@double_storey_vs_b_bowl_right_delta` | 40 | -0.054 | 0.017 | -0.013 | 0.017 | 0.071 | 0.030 | 1.237 | 0.38 | -0.002 | -0.006 | -0.024 | -0.024 | **FREE** |  |
| `a@single_storey_vs_b_bowl_ceiling_delta` | 6 | -0.002 | 0.000 | -0.000 | 0.001 | 0.002 | 0.030 | 1.659 | — | — | 0.000 | -0.001 | — | **INVARIANT** | SUBSET-POPULATION |
| `a@single_storey_vs_b_bowl_floor_delta` | 6 | -0.001 | 0.002 | 0.000 | 0.001 | 0.003 | 0.030 | 6.259 | — | — | 0.000 | 0.000 | — | **INVARIANT** | SUBSET-POPULATION |
| `a@single_storey_vs_b_bowl_left_delta` | 6 | -0.000 | 0.016 | 0.003 | 0.006 | 0.016 | 0.030 | 1.932 | — | — | 0.016 | 0.001 | — | **FREE** | SUBSET-POPULATION |
| `a@single_storey_vs_b_bowl_max_delta` | 6 | 0.000 | 0.016 | 0.005 | 0.006 | 0.016 | 0.030 | 1.273 | — | — | 0.016 | 0.003 | — | **FREE** | SUBSET-POPULATION |
| `a@single_storey_vs_b_bowl_right_delta` | 6 | -0.010 | 0.003 | -0.001 | 0.004 | 0.013 | 0.030 | 2.992 | — | — | 0.003 | -0.002 | — | **FREE** | SUBSET-POPULATION |
| `five_vs_nine_terminal_shear_delta` | 38 | -0.434 | 0.652 | -0.159 | 0.216 | 1.087 | 0.030 | 1.361 | 0.23 | -0.083 | -0.301 | -0.035 | -0.221 | **FREE** | CONTRADICTS-3FONT |
| `five_vs_nine_terminal_height_delta` | 46 | -0.304 | 0.252 | 0.013 | 0.101 | 0.556 | 0.030 | 7.767 | 0.07 | 0.009 | 0.029 | 0.048 | -0.020 | **FREE** |  |
| `l_vs_t_tail_reach_delta` | 10 | -1.160 | -0.019 | -0.572 | 0.313 | 1.141 | 0.030 | 0.548 | 0.37 | -0.381 | -0.783 | -0.533 | — | **FREE** | SUBSET-POPULATION |
| `l_vs_t_tail_terminal_delta` | 10 | -0.064 | 0.001 | -0.016 | 0.020 | 0.065 | 0.030 | 1.290 | 0.03 | -0.020 | -0.013 | -0.014 | — | **FREE** | SUBSET-POPULATION |
| `three_vs_five_terminal_shear_delta` | 45 | -0.802 | 0.128 | -0.024 | 0.128 | 0.930 | 0.030 | 5.298 | 0.06 | -0.005 | -0.002 | -0.080 | -0.016 | **FREE** |  |
| `three_vs_five_terminal_height_delta` | 46 | -0.229 | 0.138 | 0.007 | 0.047 | 0.368 | 0.030 | 6.858 | 0.12 | 0.007 | 0.008 | -0.020 | 0.026 | **FREE** |  |
| `three_vs_nine_terminal_shear_delta` | 38 | -0.426 | 0.004 | -0.187 | 0.170 | 0.430 | 0.030 | 0.909 | 0.25 | -0.088 | -0.304 | -0.135 | -0.240 | **FREE** | CONTRADICTS-3FONT |
| `three_vs_nine_terminal_height_delta` | 46 | -0.289 | 0.268 | 0.020 | 0.102 | 0.556 | 0.030 | 5.149 | 0.01 | 0.015 | 0.037 | 0.028 | 0.006 | **FREE** |  |

Extremes: `P_vs_B_upper_foot_delta` lo@face-44 hi@face-07; `P_vs_B_upper_reach_delta` lo@face-07 hi@face-10; `P_vs_B_upper_widest_delta` lo@face-44 hi@face-39; `P_vs_R_bowl_widest_delta` lo@face-14 hi@face-34; `R_vs_B_upper_widest_delta` lo@face-44 hi@face-14; `a@double_storey_vs_b_bowl_ceiling_delta` lo@face-20 hi@face-66; `a@double_storey_vs_b_bowl_floor_delta` lo@face-32 hi@face-40; `a@double_storey_vs_b_bowl_left_delta` lo@face-43 hi@face-20; `a@double_storey_vs_b_bowl_max_delta` lo@face-66 hi@face-20; `a@double_storey_vs_b_bowl_right_delta` lo@face-20 hi@face-02; `a@single_storey_vs_b_bowl_ceiling_delta` lo@face-34 hi@face-45; `a@single_storey_vs_b_bowl_floor_delta` lo@face-72 hi@face-34; `a@single_storey_vs_b_bowl_left_delta` lo@face-52 hi@face-45; `a@single_storey_vs_b_bowl_max_delta` lo@face-59 hi@face-45; `a@single_storey_vs_b_bowl_right_delta` lo@face-34 hi@face-45; `five_vs_nine_terminal_shear_delta` lo@face-01 hi@face-60; `five_vs_nine_terminal_height_delta` lo@face-11 hi@face-34; `l_vs_t_tail_reach_delta` lo@face-65 hi@face-05; `l_vs_t_tail_terminal_delta` lo@face-74 hi@face-53; `three_vs_five_terminal_shear_delta` lo@face-60 hi@face-39; `three_vs_five_terminal_height_delta` lo@face-60 hi@face-39; `three_vs_nine_terminal_shear_delta` lo@face-10 hi@face-74; `three_vs_nine_terminal_height_delta` lo@face-11 hi@face-34

### Other settling rows

* `b_bowl_reach_over_lc_stem` — n 46, mean 5.466, range 2.905, **FREE**
* `font_stem_reach_asc_over_desc_span` — n 46, mean 1.014, range 0.226, **FREE**

### Per-font probe failures (settling round)

* **face-15** (serif)
  * bowl[P]: P has no closed counter on this face — its bowl does not meet the stem
  * pr_bowls[P_bowl]: P has no closed counter — its bowl does not meet the stem, so it has no measurable foot and no bowl band
* **face-20** (serif)
  * bowl[P]: P has no closed counter on this face — its bowl does not meet the stem
  * pr_bowls[P_bowl]: P has no closed counter — its bowl does not meet the stem, so it has no measurable foot and no bowl band

### Measurement method (settling probes)

Reproduced from `tools/measure_settling.py`; every probe states its construction and its known sensitivities, and every probe is verified on the three narrow references against a value measured elsewhere in the repository (`--verify`).

* **overlap removal (differs from measure_wide)** — every probe here reads an ALWAYS-simplified outline. measure_wide simplifies only when the contour count changes, so that the three known faces reproduce refdata/metrics bit-for-bit; five faces (face-61, face-32, face-44, face-30, face-66) draw b or a as two overlapping contours that simplify to two contours, pass that test, and keep an outline on which 'the counter' is not a contour at all.
* **bowl counter box** — the bounding box of the bowl's closed counter, h over the glyph's own ink width and v over x- or cap-height. Exact: it is a contour bounding box, not a sampled extremum. The outer contour is taken as the one with the largest bounding-box AREA rather than the one containing the rest, because containment-by-bbox fails by a rounding unit on faces whose counter touches the outer extreme.
* **attachment band** — the span over which the counter's stem-side boundary IS the straight stem edge: walk the counter's height, read the white gap containing the counter's mid-x, take that gap's stem-side endpoint, and keep the contiguous run that stays within 1.5% of the ink width of its extreme. Sensitivity: the band's LENGTH moves by under 0.02 of x-height for the tolerance anywhere in 1.0-2.5% of the ink width. Domain caveat: this is an INK span. The authored `attach:` band places branch nodes on the stem CENTRELINE, and recovering that would need a junction model this tool does not have; what the band is good for is comparing one glyph's attachment with another's, measured identically.
* **crown** — the horizontal centre of the bowl's topmost ink band (every column within 1% of the reference of the highest), restricted to the bowl's side of the stem AND to ink runs that top out at or below 1.15 x-height. Both filters are needed: the junction where the bowl meets an ascending stem widens that stem by about 0.02 of the ink width, so a column-side restriction alone still leaves three or four ascender-high columns in the search and reports the stem's top as the crown. Not measured for P, R or B: there the bowl's frame top IS the stem's top, the topmost ink is one flat band spanning both, and the crown is not separable in the ink domain.
* **P / R bowl-widest** — the furthest right reach inside [the bowl counter's floor - 0.10 of the reference, the ink top], over the glyph's own ink height. Starting the band at the counter floor is what keeps a serif P's foot serif and R's leg out of the search. Verified by applying the same recipe to B: it reproduces the published waist-band B_upper_widest_v_over_ink_height to 0.0013 on all three narrow references, so a P-vs-B difference is a letter difference, not a method difference.
* **mirror defects (b -> d / p / q)** — b is transformed by the letter's declared §5.1 transform and compared with the real letter two ways: 1 - IoU of the ink (area, not edge-pairing, for the reason analysis.md gives for S_point_symmetry_defect) and an rms over paired run midpoints, which is the centreline claim `strength: like` actually makes. The band is the x-height band for all three, because that is the only band the three transforms share; mirror-v maps p's descender onto b's ascender and that length difference is reported separately as font_stem_reach_asc_over_desc_span. Alignment is ink-left to ink-left, so sidebearings cannot leak in and an ink-width difference deliberately can.
* **skeleton symmetry (s / S)** — the centreline counterpart of *_point_symmetry_defect: run midpoints of the glyph against run midpoints of its own 180-degree rotation (and, separately, its mirror). A face can draw a point-symmetric spine and hang asymmetric terminals on it, and the ink-area residual cannot tell those apart. Scanlines where the two disagree about how many strokes there are are counted separately rather than folded in.
* **binocular g** — detection is by the EYE'S FLOOR, not by counting closed counters: a counter whose floor is above 0.25 x-height and whose ceiling is above 0.70 is an eye (single-storey bowls run 0.10-0.20 to 0.84-0.98 and never qualify). Three faces in the corpus draw a binocular g whose lower loop is OPEN, and any counter-count test calls those single-storey. The eye is reported in three domains — counter, ink and centreline — because V2 §8.8's authored box mixes them: `top: 1.0` sits on the frame limit and is ink-pinned by the resolver's inset pass, while `left`, `right` and `bottom` are interior and are centreline values. The centreline box is the counter grown outward by half the local stroke thickness, read at the counter's own mid-height and mid-width.
* **digit lower terminals** — the free lower-left terminal is where its ink STOPS going up — the construction three.yaml, five.yaml and nine.yaml state and this probe reproduces to 0.002 on all nine (3 digits x 3 faces) published values. Over the left 40% of the ink width, take every ink run topping out below 0.45 of the ink height with at least 0.06 of the ink height of open sky above it; the second condition is what separates the terminal from the notch a 3 makes at its waist, which also tops out under white but only a 0.05-high gap of it.
* **l / t tails** — both measured by one construction so they are comparable: the foot band's rightmost ink minus the stem's right edge, over the lowercase stem, plus the height the tail climbs back to. The stem is read at 0.50 x-height for l and 0.55 for t (above t's foot curve, below its bar bracket, exactly as measure_wide.m_t does). An l counts as tailed only when its foot reaches more than 0.35 stems right AND is that much asymmetric — a serif l reaches both ways.
* **descending tails (j / y / g)** — the terminal is where the left-hand tail run lets go of the left side: walk the scanline up from the ink bottom until the leftmost ink jumps right by more than 5% of the ink width. This is g.yaml's own construction and reproduces its three published values to 0.0013 of x-height. Sensitivity: g is insensitive to the threshold (0.05 through 0.25 give the identical answer on all three references); j is not — its hook is narrow, and above 0.05 the probe misses face-77's and face-78's j entirely.
* **optical centre** — B's and eight's waists are restated over CAP height before differencing them against H_bar_centre_over_cap_height, because B_waist_over_ink_height is over B's own ink height and differencing the two as they stand would difference two references. The remaining domain caveat is recorded in domains.json: the waist is an ink-edge extremum and the bar centre is a run midpoint (centreline).
* **subset populations** — single-storey a (6 faces), binocular g (28), tailed l (see the census) are subsets of the corpus. Their rows are classified with the same verdict bar but a relaxed n-floor, and carry the SUBSET-POPULATION flag and a `population` field. A verdict on 6 faces is a weaker statement than a verdict on 46 and is labelled so.

### Verification

`python tools/measure_settling.py --verify` compares each new probe with a number measured independently, on the same three faces, by a construction stated in prose in a corpus header:

| probe | source | agreement |
| --- | --- | --- |
| a crown centre | `a.yaml`: topmost ink band centred at 0.523 / 0.467 / 0.534 | 0.522 / 0.472 / 0.535 |
| a stem inset | `a.yaml`: spur overhangs the stem plateau by 0.057 / 0.118 / none | 0.058 / 0.117 / 0.000 |
| a bowl counter box | `a.yaml`: face-76 x 0.197-0.754, v top 0.501 | 0.196 / 0.756 / 0.502 |
| three lower terminal | `three.yaml`: 0.290 / 0.325 / 0.258 | 0.292 / 0.325 / 0.259 |
| five lower terminal | `five.yaml`: 0.288 / 0.277 / 0.262 | 0.289 / 0.278 / 0.262 |
| nine lower terminal | `nine.yaml`: 0.255 / 0.263 / 0.261 | 0.254 / 0.262 / 0.261 |
| descending-tail terminal | `g.yaml`: -0.0830 / -0.1245 / -0.1075 | -0.0832 / -0.1248 / -0.1087 |
| P/R bowl recipe applied to B | published `B_upper_widest_v_over_ink_height` 0.7438 / 0.7510 / 0.7358 | 0.7451 / 0.7517 / 0.7359 |
| mirror machinery | identity and double-mirror defects must be 0 | 0.00e+00 |

Debug overlays for every new probe, on at least three faces including a serif, are in `refdata/wide/debug/`.

<!-- END settling addendum -->
