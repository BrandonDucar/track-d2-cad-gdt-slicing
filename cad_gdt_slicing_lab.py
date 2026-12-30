"""Track D-2: Pure-Python GD&T, ISO 286 Fits, Sheet-Metal Bend, STL Slicer & G-Code Lab."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

P3 = Tuple[float, float, float]
Tri = Tuple[P3, P3, P3]
ISO286_UM = (
  (3.,6.,{"H7":(12,0),"g6":(-4,-12),"k6":(9,1),"p6":(20,12)}),
  (6.,10.,{"H7":(15,0),"g6":(-5,-14),"k6":(10,1),"p6":(24,15)}),
  (10.,18.,{"H7":(18,0),"g6":(-6,-17),"k6":(12,1),"p6":(29,18)}),
  (18.,30.,{"H7":(21,0),"g6":(-7,-20),"k6":(15,2),"p6":(35,22)}),
  (30.,50.,{"H7":(25,0),"g6":(-9,-25),"k6":(18,2),"p6":(42,26)}),
)

def _fin(*vs: float) -> None:
  for v in vs:
    if isinstance(v, bool) or not math.isfinite(float(v)): raise ValueError(f"Non-finite: {v!r}")

def _r(d: Dict[str, Any], n: int = 6) -> Dict[str, Any]:
  return {k: round(v, n) if isinstance(v, float) else v for k, v in d.items()}

def analyze_gdt_true_position(feature_type: str, d_mmc_mm: float, d_lmc_mm: float, d_actual_mm: float, t_geo_mm: float, dx_mm: float, dy_mm: float) -> Dict[str, Any]:
  """ASME Y14.5 true-position diametral zone, MMC bonus tolerance & virtual condition."""
  if feature_type not in ("hole","pin"): raise ValueError("bad feature_type")
  _fin(d_mmc_mm, d_lmc_mm, d_actual_mm, t_geo_mm, dx_mm, dy_mm)
  if min(d_mmc_mm, d_lmc_mm, d_actual_mm) <= 0. or t_geo_mm < 0.: raise ValueError("bad GD&T dims")
  if feature_type == "hole":
    if d_mmc_mm > d_lmc_mm or d_mmc_mm - t_geo_mm <= 0.: raise ValueError("bad hole MMC/VC")
    vc, sz = d_mmc_mm - t_geo_mm, d_mmc_mm - 1e-12 <= d_actual_mm <= d_lmc_mm + 1e-12
    bon = max(0., min(d_actual_mm, d_lmc_mm) - d_mmc_mm) if sz else 0.
  else:
    if d_mmc_mm < d_lmc_mm: raise ValueError("bad pin MMC/LMC")
    vc, sz = d_mmc_mm + t_geo_mm, d_lmc_mm - 1e-12 <= d_actual_mm <= d_mmc_mm + 1e-12
    bon = max(0., d_mmc_mm - max(d_actual_mm, d_lmc_mm)) if sz else 0.
  dp, tt = 2.*math.hypot(dx_mm, dy_mm), t_geo_mm + bon
  po = dp <= tt + 1e-12
  return _r({"feature_type":feature_type,"d_mmc_mm":d_mmc_mm,"d_lmc_mm":d_lmc_mm,"d_actual_mm":d_actual_mm,"t_geo_mm":t_geo_mm,"t_bonus_mm":bon,"t_total_mm":tt,"d_pos_mm":dp,"virtual_condition_mm":vc,"size_pass":sz,"position_pass":po,"overall_pass":sz and po})

def check_virtual_condition_assembly(hole_d_mmc_mm: float, hole_t_geo_mm: float, pin_d_mmc_mm: float, pin_t_geo_mm: float) -> Dict[str, Any]:
  """Verify worst-case Virtual Condition assembly (VC_hole >= VC_pin)."""
  _fin(hole_d_mmc_mm, hole_t_geo_mm, pin_d_mmc_mm, pin_t_geo_mm)
  if min(hole_d_mmc_mm, pin_d_mmc_mm) <= 0. or min(hole_t_geo_mm, pin_t_geo_mm) < 0. or hole_d_mmc_mm - hole_t_geo_mm <= 0.: raise ValueError("bad VC input")
  vh, vp = hole_d_mmc_mm - hole_t_geo_mm, pin_d_mmc_mm + pin_t_geo_mm
  m = vh - vp
  return _r({"vc_hole_mm":vh,"vc_pin_mm":vp,"assembly_margin_mm":m,"guaranteed_assembly":m >= -1e-12})

def classify_iso_fit(nominal_mm: float, hole_es_um: float, hole_ei_um: float, shaft_es_um: float, shaft_ei_um: float) -> Dict[str, Any]:
  """Classify ISO fit (clearance/transition/interference) from um deviations."""
  _fin(nominal_mm, hole_es_um, hole_ei_um, shaft_es_um, shaft_ei_um)
  if nominal_mm <= 0. or hole_es_um < hole_ei_um or shaft_es_um < shaft_ei_um: raise ValueError("bad ISO fit")
  c0, c1 = (hole_ei_um - shaft_es_um)/1e3, (hole_es_um - shaft_ei_um)/1e3
  cls = "clearance" if (c0 >= 0. and c1 > 0.) else ("interference" if (c1 <= 0. and c0 < 0.) else "transition")
  return _r({"nominal_mm":nominal_mm,"hole_limits_mm":[round(nominal_mm+hole_ei_um/1e3,6),round(nominal_mm+hole_es_um/1e3,6)],"shaft_limits_mm":[round(nominal_mm+shaft_ei_um/1e3,6),round(nominal_mm+shaft_es_um/1e3,6)],"min_clearance_mm":c0,"max_clearance_mm":c1,"fit_class":cls})

def analyze_iso286_fit(nominal_mm: float, fit_code: str = "H7/g6") -> Dict[str, Any]:
  """Look up ISO 286-2 deviations for H7/g6, H7/k6, or H7/p6 over (3, 50] mm."""
  _fin(nominal_mm)
  if "/" not in fit_code: raise ValueError("bad fit_code")
  hs, ss = fit_code.split("/", 1)
  row = next((d for lo, hi, d in ISO286_UM if lo < nominal_mm <= hi), None)
  if row is None or hs not in row or ss not in row: raise ValueError("unsupported nominal_mm or fit_code")
  r = classify_iso_fit(nominal_mm, float(row[hs][0]), float(row[hs][1]), float(row[ss][0]), float(row[ss][1]))
  r["fit_code"] = fit_code; return r

def compute_sheet_metal_bend(angle_deg: float, r_inside_mm: float, thickness_mm: float, k_factor: float = .40) -> Dict[str, Any]:
  """Compute Bend Allowance (BA), Outside Setback (OSSB), and Bend Deduction (BD)."""
  _fin(angle_deg, r_inside_mm, thickness_mm, k_factor)
  if not (0. < angle_deg < 180.) or r_inside_mm <= 0. or thickness_mm <= 0. or not (0. <= k_factor <= 1.): raise ValueError("bad bend params")
  ba = (math.pi/180.)*angle_deg*(r_inside_mm + k_factor*thickness_mm)
  ob = math.tan(math.radians(angle_deg/2.))*(r_inside_mm + thickness_mm)
  return _r({"angle_deg":angle_deg,"r_inside_mm":r_inside_mm,"thickness_mm":thickness_mm,"k_factor":k_factor,"bend_allowance_mm":ba,"outside_setback_mm":ob,"bend_deduction_mm":2.*ob - ba})

def parse_stl_ascii(stl_text: str) -> List[Tri]:
  """Parse ASCII STL string into triangle vertex triples."""
  if not isinstance(stl_text, str) or not stl_text.strip(): raise ValueError("empty STL")
  tris: List[Tri] = []; vs: List[P3] = []
  for raw in stl_text.splitlines():
    p = raw.strip().split()
    if len(p) == 4 and p[0].lower() == "vertex":
      x, y, z = float(p[1]), float(p[2]), float(p[3]); _fin(x, y, z); vs.append((x, y, z))
      if len(vs) == 3: tris.append((vs[0], vs[1], vs[2])); vs = []
  if vs or not tris: raise ValueError("bad STL")
  return tris

def _tri_stl(t: Tri) -> str:
  a, b, c = t
  ux, uy, uz = b[0]-a[0], b[1]-a[1], b[2]-a[2]; vx, vy, vz = c[0]-a[0], c[1]-a[1], c[2]-a[2]
  nx, ny, nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx; m = math.sqrt(nx*nx+ny*ny+nz*nz)
  nx, ny, nz = (nx/m, ny/m, nz/m) if m > 1e-12 else (0.,0.,0.)
  vs = "".join(f" vertex {q[0]:.6f} {q[1]:.6f} {q[2]:.6f}\n" for q in t)
  return f" facet normal {nx:.6e} {ny:.6e} {nz:.6e}\n  outer loop\n{vs}  endloop\n endfacet\n"

def _extrude_poly_stl(poly: Sequence[Tuple[float,float]], caps: Sequence[Tuple[int,int,int]], h: float, name: str) -> str:
  out = [_tri_stl(((poly[i][0],poly[i][1],0.),(poly[j][0],poly[j][1],0.),(poly[k][0],poly[k][1],0.))) for i,j,k in caps]
  out += [_tri_stl(((poly[i][0],poly[i][1],h),(poly[k][0],poly[k][1],h),(poly[j][0],poly[j][1],h))) for i,j,k in caps]
  for i in range(len(poly)):
    x0,y0 = poly[i]; x1,y1 = poly[(i+1)%len(poly)]
    out += [_tri_stl(((x0,y0,0.),(x1,y1,0.),(x1,y1,h))), _tri_stl(((x0,y0,0.),(x1,y1,h),(x0,y0,h)))]
  return f"solid {name}\n" + "".join(out) + f"endsolid {name}\n"

def build_parametric_prism_stl(lx_mm: float = 20., ly_mm: float = 20., lz_mm: float = 10., name: str = "prism") -> str:
  """Watertight ASCII STL prism [0,lx]x[0,ly]x[0,lz]."""
  _fin(lx_mm, ly_mm, lz_mm)
  if min(lx_mm, ly_mm, lz_mm) <= 0.: raise ValueError("prism dims > 0")
  return _extrude_poly_stl([(0.,0.),(lx_mm,0.),(lx_mm,ly_mm),(0.,ly_mm)], ((0,2,1),(0,3,2)), lz_mm, name)

def build_parametric_bracket_stl(base_mm: float = 20., arm_mm: float = 16., width_mm: float = 12., wall_mm: float = 4.) -> str:
  """Watertight ASCII STL C-bracket (0% overhang flat, horizontal ceiling upright)."""
  _fin(base_mm, arm_mm, width_mm, wall_mm)
  if min(base_mm, arm_mm, width_mm, wall_mm) <= 0. or 2.*wall_mm >= arm_mm or wall_mm >= base_mm: raise ValueError("bad bracket")
  q = [(0.,0.),(base_mm,0.),(base_mm,wall_mm),(wall_mm,wall_mm),(wall_mm,arm_mm-wall_mm),(base_mm,arm_mm-wall_mm),(base_mm,arm_mm),(0.,arm_mm)]
  return _extrude_poly_stl(q, ((0,2,1),(0,3,2),(0,4,3),(0,7,4),(4,7,6),(4,6,5)), width_mm, "c_bracket")

def rotate_triangles_x(triangles: Sequence[Tri], angle_deg: float) -> List[Tri]:
  """Rotate mesh around X-axis by angle_deg."""
  _fin(angle_deg)
  if not triangles: raise ValueError("empty triangles")
  r = math.radians(angle_deg); c, s = math.cos(r), math.sin(r)
  return [tuple((x, y*c - z*s, y*s + z*c) for x, y, z in t) for t in triangles]  # type: ignore[misc]

def translate_to_bed(triangles: Sequence[Tri]) -> List[Tri]:
  """Shift mesh in Z so min(Z) == 0.0 mm."""
  if not triangles: raise ValueError("empty triangles")
  zm = min(v[2] for t in triangles for v in t)
  return [tuple((x, y, z - zm) for x, y, z in t) for t in triangles]  # type: ignore[misc]

def analyze_overhangs(triangles: Sequence[Tri], max_overhang_deg: float = 45.) -> Dict[str, Any]:
  """Flag downward non-bed faces exceeding max_overhang_deg from vertical."""
  _fin(max_overhang_deg)
  if not triangles or not (0. < max_overhang_deg < 90.): raise ValueError("bad overhang input")
  zm = min(v[2] for t in triangles for v in t); tot = dwn = sup = mov = 0.
  for a, b, c in triangles:
    ux,uy,uz = b[0]-a[0],b[1]-a[1],b[2]-a[2]; vx,vy,vz = c[0]-a[0],c[1]-a[1],c[2]-a[2]
    nx,ny,nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx; m = math.sqrt(nx*nx+ny*ny+nz*nz)
    if m <= 1e-12: continue
    area = .5*m; tot += area; nzu = nz/m
    if nzu < -1e-6 and max(a[2],b[2],c[2]) > zm + 1e-4:
      dwn += area; ov = 90. - math.degrees(math.acos(max(-1., min(1., -nzu)))); mov = max(mov, ov)
      if ov > max_overhang_deg: sup += area
  if tot <= 0.: raise ValueError("zero-area mesh")
  return _r({"total_surface_area_mm2":tot,"downward_non_bed_area_mm2":dwn,"support_overhang_area_mm2":sup,"overhang_support_pct":100.*sup/tot,"max_overhang_from_vertical_deg":mov,"needs_supports":sup>1e-6}, 4)

def slice_and_estimate_gcode(
  triangles: Sequence[Tri], layer_height_mm: float = .20, line_width_mm: float = .40, filament_d_mm: float = 1.75,
  print_speed_mm_s: float = 50., density_g_cm3: float = 1.27, cost_per_kg_usd: float = 22., perimeters: int = 1, max_overhang_deg: float = 45.,
) -> Dict[str, Any]:
  """Slice STL triangles across Z planes and estimate FDM extrusion, time, mass & cost."""
  if not triangles: raise ValueError("empty triangles")
  _fin(layer_height_mm, line_width_mm, filament_d_mm, print_speed_mm_s, density_g_cm3, cost_per_kg_usd, max_overhang_deg)
  if min(layer_height_mm,line_width_mm,filament_d_mm,print_speed_mm_s,density_g_cm3) <= 0. or cost_per_kg_usd < 0. or perimeters < 1 or isinstance(perimeters, bool):
    raise ValueError("bad slicer param")
  xs, ys, zs = zip(*(v for t in triangles for v in t))
  z0, z1 = min(zs), max(zs)
  if z1 - z0 <= 1e-9: raise ValueError("zero-height mesh")
  n, clen, layers = max(1, math.ceil((z1-z0)/layer_height_mm - 1e-9)), 0., 0
  for k in range(n):
    zp = z0 + (k + .5)*layer_height_mm
    if zp >= z1: continue
    layers += 1
    for a, b, c in triangles:
      pts = [(p0[0]+(zp-p0[2])/(p1[2]-p0[2])*(p1[0]-p0[0]), p0[1]+(zp-p0[2])/(p1[2]-p0[2])*(p1[1]-p0[1])) for p0,p1 in ((a,b),(b,c),(c,a)) if (p0[2]>zp)!=(p1[2]>zp)]
      if len(pts) == 2: clen += math.hypot(pts[1][0]-pts[0][0], pts[1][1]-pts[0][1])
  plen = clen*perimeters; vol = line_width_mm*layer_height_mm*plen; mass = (vol/1e3)*density_g_cm3
  r = _r({"triangle_count":len(triangles),"layer_height_mm":layer_height_mm,"layer_count":layers,"contour_perimeter_mm":clen,"path_len_mm":plen,"extruded_volume_mm3":vol,"extrusion_e_mm":vol/(math.pi*(filament_d_mm/2.)**2),"filament_mass_g":mass,"filament_cost_usd":(mass/1e3)*cost_per_kg_usd,"print_time_min":plen/(print_speed_mm_s*60.)})
  r["bbox_mm"] = {"x":[round(min(xs),4),round(max(xs),4)],"y":[round(min(ys),4),round(max(ys),4)],"z":[round(z0,4),round(z1,4)]}
  r["overhang"] = analyze_overhangs(triangles, max_overhang_deg=max_overhang_deg)
  return r

def compare_orientations(triangles: Sequence[Tri], **kw: Any) -> Dict[str, Any]:
  """Compare flat XY orientation vs upright (+90 deg X) orientation."""
  f, u = slice_and_estimate_gcode(translate_to_bed(triangles), **kw), slice_and_estimate_gcode(translate_to_bed(rotate_triangles_x(triangles, 90.)), **kw)
  f["fiber_alignment"] = "continuous XY hoop fibers; zero Z-delamination"
  u["fiber_alignment"] = "hoop bending loads weak Z-interlayer bonds; needs supports"
  return {"flat_on_side":f,"upright_rot90x":u,"recommended":"flat_on_side" if f["overhang"]["overhang_support_pct"]<=u["overhang"]["overhang_support_pct"] else "upright_rot90x"}

def run_lab_demo(stl_path: Optional[Path] = None) -> Dict[str, Any]:
  """Run deterministic Module 1 (GD&T/ISO286/Sheet) & Module 2 (STL Slicer) lab."""
  tris = parse_stl_ascii(Path(stl_path).read_text(encoding="utf-8") if stl_path else build_parametric_bracket_stl())
  return {
    "module_1_gdt_iso_sheet": {
      "hole_mmc": analyze_gdt_true_position("hole", 4.30, 4.45, 4.38, .25, .12, .08),
      "pin_mmc": analyze_gdt_true_position("pin", 4.00, 3.88, 3.94, .05, .03, .04),
      "virtual_condition": check_virtual_condition_assembly(4.30, .25, 4.00, .05),
      "iso286_25mm": {fc: analyze_iso286_fit(25., fc) for fc in ("H7/g6","H7/k6","H7/p6")},
      "sheet_bend": compute_sheet_metal_bend(90., 2., 1.5, .40),
    },
    "module_2_slicing": {"stl_source": Path(stl_path).name if stl_path else "built_in_parametric_bracket", "orientations": compare_orientations(tris, layer_height_mm=.20, line_width_mm=.40, filament_d_mm=1.75)},
  }

def main(argv: Optional[Sequence[str]] = None) -> int:
  ap = argparse.ArgumentParser(description="Track D-2 GD&T/ISO286/Slicing Lab")
  ap.add_argument("--stl", type=Path, default=None); ap.add_argument("--json", action="store_true")
  a = ap.parse_args(argv); rep = run_lab_demo(a.stl)
  if a.json: print(json.dumps(rep, indent=2))
  else:
    m1, m2 = rep["module_1_gdt_iso_sheet"], rep["module_2_slicing"]
    print(f"GD&T t_tot={m1['hole_mmc']['t_total_mm']} d_pos={m1['hole_mmc']['d_pos_mm']} VC={m1['virtual_condition']['guaranteed_assembly']}")
    for k, v in m1["iso286_25mm"].items(): print(f"{k}: {v['fit_class']} [{v['min_clearance_mm']},{v['max_clearance_mm']}]")
    for ok in ("flat_on_side","upright_rot90x"):
      o = m2["orientations"][ok]; print(f"{m2['stl_source']} {ok}: L={o['layer_count']} E={o['extrusion_e_mm']} ov={o['overhang']['overhang_support_pct']}% t={o['print_time_min']}m")
  return 0

if __name__ == "__main__":
  raise SystemExit(main())
