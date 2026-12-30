"""Unit tests for Track D-2 CAD, GD&T, ISO 286, Sheet-Metal & STL Slicing Lab."""
from __future__ import annotations
import hashlib, json, math, unittest
import cad_gdt_slicing_lab as lab

class TestCadGdtSlicingLab(unittest.TestCase):
  def test_01_gdt_hole_mmc_bonus_pass(self) -> None:
    r = lab.analyze_gdt_true_position("hole", 10., 10.4, 10.3, .20, .15, .20)
    self.assertTrue(r["overall_pass"] and abs(r["t_bonus_mm"]-.30)<1e-6 and abs(r["t_total_mm"]-.50)<1e-6 and abs(r["d_pos_mm"]-.50)<1e-6 and abs(r["virtual_condition_mm"]-9.80)<1e-6)

  def test_02_gdt_pin_and_fail_cases(self) -> None:
    p = lab.analyze_gdt_true_position("pin", 9.7, 9.5, 9.6, .10, .06, .08)
    self.assertTrue(p["overall_pass"] and abs(p["t_bonus_mm"]-.10)<1e-6 and abs(p["virtual_condition_mm"]-9.80)<1e-6)
    self.assertFalse(lab.analyze_gdt_true_position("hole", 10., 10.2, 10., .15, .10, .05)["position_pass"])
    self.assertFalse(lab.analyze_gdt_true_position("hole", 10., 10.2, 9.95, .20, 0., 0.)["size_pass"])

  def test_03_virtual_condition_assembly(self) -> None:
    ok, bad = lab.check_virtual_condition_assembly(10., .20, 9.7, .10), lab.check_virtual_condition_assembly(10., .25, 9.8, .10)
    self.assertTrue(ok["guaranteed_assembly"] and abs(ok["assembly_margin_mm"]) < 1e-9)
    self.assertTrue(not bad["guaranteed_assembly"] and abs(bad["assembly_margin_mm"] + .15) < 1e-6)

  def test_04_iso286_fit_classes(self) -> None:
    c, t, i = lab.analyze_iso286_fit(25., "H7/g6"), lab.analyze_iso286_fit(25., "H7/k6"), lab.analyze_iso286_fit(25., "H7/p6")
    self.assertEqual((c["fit_class"], t["fit_class"], i["fit_class"]), ("clearance", "transition", "interference"))
    self.assertTrue(c["min_clearance_mm"] > 0. and t["min_clearance_mm"] < 0. < t["max_clearance_mm"] and i["max_clearance_mm"] < 0.)

  def test_05_custom_iso_fit(self) -> None:
    r = lab.classify_iso_fit(20., 21., 0., 0., -13.)
    self.assertTrue(r["fit_class"] == "clearance" and abs(r["min_clearance_mm"]) < 1e-6 and abs(r["max_clearance_mm"] - .034) < 1e-6)

  def test_06_sheet_metal_bend(self) -> None:
    r = lab.compute_sheet_metal_bend(90., 3., 2., .40)
    ba = (math.pi / 180.) * 90. * (3. + .40 * 2.)
    self.assertTrue(abs(r["bend_allowance_mm"]-ba)<1e-6 and abs(r["outside_setback_mm"]-5.)<1e-6 and abs(r["bend_deduction_mm"]-(10.-ba))<1e-6)

  def test_07_prism_exact_perimeter(self) -> None:
    r = lab.slice_and_estimate_gcode(lab.parse_stl_ascii(lab.build_parametric_prism_stl(15., 15., 4.)), layer_height_mm=.20)
    self.assertTrue(r["layer_count"] == 20 and abs(r["contour_perimeter_mm"] / r["layer_count"] - 60.) < 1e-9)

  def test_08_rect_prism_bbox_perimeters(self) -> None:
    r = lab.slice_and_estimate_gcode(lab.parse_stl_ascii(lab.build_parametric_prism_stl(24., 10., 6.)), layer_height_mm=.20, perimeters=2)
    self.assertEqual((r["layer_count"], r["bbox_mm"]), (30, {"x": [0., 24.], "y": [0., 10.], "z": [0., 6.]}))
    self.assertTrue(abs(r["contour_perimeter_mm"] - 30.*68.) < 1e-9 and abs(r["path_len_mm"] - 2.*r["contour_perimeter_mm"]) < 1e-9)

  def test_09_overhang_flat_vs_upright(self) -> None:
    c = lab.compare_orientations(lab.parse_stl_ascii(lab.build_parametric_bracket_stl()), layer_height_mm=.20)
    self.assertEqual((c["flat_on_side"]["overhang"]["overhang_support_pct"], c["recommended"]), (0., "flat_on_side"))
    self.assertFalse(c["flat_on_side"]["overhang"]["needs_supports"])
    self.assertTrue(c["upright_rot90x"]["overhang"]["needs_supports"] and c["upright_rot90x"]["overhang"]["overhang_support_pct"] > 0.)

  def test_10_overhang_angle_threshold(self) -> None:
    bed, t30, t60 = (((0.,0.,0.),(0.,1.,0.),(1.,0.,0.)),), (((0.,0.,1.),(1.,0.,1.),(0.,-.5,1.+math.sqrt(3.)/2.)),), (((0.,0.,1.),(1.,0.,1.),(0.,-math.sqrt(3.)/2.,1.5)),)
    r30, r60 = lab.analyze_overhangs(lab.translate_to_bed(bed+t30), 45.), lab.analyze_overhangs(lab.translate_to_bed(bed+t60), 45.)
    self.assertTrue(not r30["needs_supports"] and abs(r30["max_overhang_from_vertical_deg"] - 30.) < 1e-3)
    self.assertTrue(r60["needs_supports"] and abs(r60["max_overhang_from_vertical_deg"] - 60.) < 1e-3)

  def test_11_gcode_volume_conservation(self) -> None:
    lw, lh, fd, rho, ckg = .45, .20, 1.75, 1.27, 22.
    r = lab.slice_and_estimate_gcode(lab.parse_stl_ascii(lab.build_parametric_prism_stl(10., 10., 5.)), layer_height_mm=lh, line_width_mm=lw, filament_d_mm=fd, density_g_cm3=rho, cost_per_kg_usd=ckg)
    ve, vf = lw * lh * r["path_len_mm"], r["extrusion_e_mm"] * math.pi * (fd / 2.) ** 2
    self.assertTrue(abs(ve-vf)<1e-6 and abs(r["filament_mass_g"]-(ve/1e3)*rho)<1e-5 and abs(r["filament_cost_usd"]-(r["filament_mass_g"]/1e3)*ckg)<1e-5)

  def test_12_demo_and_value_error_guards(self) -> None:
    d = lab.run_lab_demo(None)
    self.assertTrue(d["module_2_slicing"]["stl_source"]=="built_in_parametric_bracket" and d["module_1_gdt_iso_sheet"]["virtual_condition"]["guaranteed_assembly"])
    for fn in (
      lambda: lab.analyze_gdt_true_position("slot",4.,4.2,4.1,.1,0.,0.), lambda: lab.analyze_gdt_true_position("hole",5.,4.,4.5,.1,0.,0.),
      lambda: lab.analyze_gdt_true_position("pin",4.,5.,4.5,.1,0.,0.), lambda: lab.analyze_gdt_true_position("hole",4.,4.2,4.1,-.1,0.,0.),
      lambda: lab.check_virtual_condition_assembly(2.,2.5,1.,.1), lambda: lab.analyze_iso286_fit(2.,"H7/g6"), lambda: lab.analyze_iso286_fit(25.,"H7/z9"),
      lambda: lab.classify_iso_fit(25.,0.,10.,0.,-5.), lambda: lab.compute_sheet_metal_bend(180.,2.,1.,.4), lambda: lab.compute_sheet_metal_bend(90.,0.,1.,.4),
      lambda: lab.parse_stl_ascii("solid e\nendsolid e\n"), lambda: lab.slice_and_estimate_gcode(lab.parse_stl_ascii(lab.build_parametric_prism_stl()),layer_height_mm=0.),
      lambda: lab.slice_and_estimate_gcode(lab.parse_stl_ascii(lab.build_parametric_prism_stl()),perimeters=0), lambda: lab.rotate_triangles_x([],90.),
    ):
      with self.assertRaises(ValueError): fn()

  def test_13_bit_for_bit_determinism(self) -> None:
    h = lambda: hashlib.sha256(json.dumps(lab.run_lab_demo(None), sort_keys=True).encode()).hexdigest()
    self.assertEqual(h(), h())

if __name__ == "__main__":
  unittest.main(verbosity=2)
