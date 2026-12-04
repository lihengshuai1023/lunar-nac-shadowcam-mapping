#!/usr/bin/env python3
"""List, initialize, check and execute the documented reference-case stages."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

from project_config import ProjectPaths

REPO = Path(__file__).resolve().parent
STAGES = {
    "prepare": ("prepare_shadowcam.py", [], "清理CUB并初始化SPICE"),
    "matching-maps": ("project_matching_maps.py", [], "生成4 m匹配图"),
    "match": ("match_shadowcam_features.py", [], "特征匹配与初步轨迹"),
    "merge": ("merge_tracks_with_nac.py", [], "粗匹配、NAC参考点和轨迹合并"),
    "compile": (None, [], "编译map_back和image_rays"),
    "network": ("build_control_network.py", [], "构建含NAC约束的控制网"),
    "solve-initial": ("solve_bundle.sh", ["combined_input", "trial0"], "第一次jigsaw平差"),
    "filter": ("filter_bundle_outliers.py", [], "筛除错误量测"),
    "solve-final": ("solve_bundle.sh", ["filtered_input", "trial1"], "筛选后复算"),
    "apply": (None, [], "把H5改正应用到工作CUB一次"),
    "evaluate": ("evaluate_bundle.py", [], "检查残差及独立NAC位置"),
    "project": ("project_shadowcam_dom.py", [], "逐景生成2 m DOM"),
    "mosaic": ("mosaic_nac_shadowcam.py", [], "NAC与30景DOM加权镶嵌"),
    "blend": ("blend_rim_details.py", [], "按参考案例权重改善局部坡面"),
    "enhance": ("enhance_dom_clarity.py", [], "输出2 m增强和1 m格网成果"),
    "reference-prepare": ("prepare_nac_reference.py", [], "准备23景基础NAC参考"),
    "reference-match": ("match_nac_control_points.py", [], "构建基础NAC约束网"),
    "reference-solve": ("solve_reference_bundle.sh", ["nac"], "基础NAC约束平差"),
    "reference-project-two": ("project_two_scene_example.py", [], "两景10 m检查投影与相机工作副本"),
    "reference-dom-2m": ("project_reference_dom_2m.py", [], "两景2 m DOM及2 m NAC参考"),
    "reference-project": ("project_seed_dom.py", [], "基础23景2 m DOM"),
    "reference-mosaic": ("mosaic_seed_dom.py", [], "基础23景加权镶嵌"),
    "reference-network": (None, [], "导出后续建网所需的基础PVL"),
}


def manifest():
    return json.loads((REPO / "program_manifest.json").read_text(encoding="utf-8"))


def workspace_program(name):
    return next(item["workspace_path"] for item in manifest() if item["file"] == "programs/" + name)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        if dst.is_file() and digest(src) == digest(dst):
            return
        raise FileExistsError(f"Preserving existing file: {dst}")
    shutil.copy2(src, dst)

def install_parts(src, dst):
    info = json.loads(src.read_text())
    if info.get("format") != "split-npz":
        raise ValueError(f"Unknown asset format: {src}")
    pieces = []
    for name in info["parts"]:
        path = Path(name)
        if path.name != name:
            raise ValueError(f"Invalid asset part: {name}")
        pieces.append((src.parent / name).read_bytes())
    data = b"".join(pieces)
    if len(data) != info["bytes"] or hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise ValueError(f"Incomplete or damaged case asset: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        if digest(dst) == info["sha256"]:
            return
        raise FileExistsError(f"Preserving existing file: {dst}")
    dst.write_bytes(data)


def initialize(paths):
    if paths.workspace in (REPO, paths.seed_workspace, paths.seed_camera_project):
        raise ValueError("Use a separate working directory, not the repository or a seed-data directory.")
    paths.workspace.mkdir(parents=True, exist_ok=True)
    for item in manifest():
        installer = install_parts if item.get("format") == "split-npz" else install_file
        installer(REPO / item["file"], paths.workspace / item["workspace_path"])
    for name in [
        "outputs/NAC_ShadowCam_supplement/preprocessing",
        "outputs/NAC_ShadowCam_supplement/initial_cubs",
        "outputs/NAC_ShadowCam_supplement/matching_orthos",
        "outputs/NAC_ShadowCam_seam_revision",
        "outputs/NAC_ShadowCam_clarity",
        "work/official_rim_search", "work/seam_revision", "work/clarity",
        "work/nac_auto_example", "work/nac_23scene_2m", "work/registration_check",
    ]:
        (paths.workspace / name).mkdir(parents=True, exist_ok=True)
    record = paths.workspace / ".lunar_project.json"
    record.write_text(json.dumps({"repository": str(REPO), "config": str(paths.config_file)}, indent=2))
    print(f"Initialized: {paths.workspace}")


def relocate_string(value, paths):
    if not isinstance(value, str) or not value.startswith("/"):
        return value
    for anchor in [
        "/outputs/NAC_ShadowCam_auto_BA/", "/outputs/NAC_ShadowCam_23scene_2m/",
        "/work/supplement/", "/work/nac_auto_example/",
    ]:
        if anchor in value:
            return str(paths.workspace / value[value.index(anchor)+1:])
    anchor = "/outputs/ShadowCam_full23_jigsaw/"
    if anchor in value:
        return str(paths.seed_camera_project / value[value.index(anchor)+1:])
    return value


def relocate_json(value, paths):
    if isinstance(value, dict):
        return {key: relocate_json(item, paths) for key, item in value.items()}
    if isinstance(value, list):
        return [relocate_json(item, paths) for item in value]
    return relocate_string(value, paths)


def import_seed(paths):
    if paths.workspace == paths.seed_workspace:
        raise ValueError("Seed data and working outputs must be separate directories.")
    for folder in ["outputs/NAC_ShadowCam_auto_BA", "outputs/NAC_ShadowCam_23scene_2m"]:
        source = paths.seed_workspace / folder
        if not source.is_dir():
            raise FileNotFoundError(source)
        for src in sorted(source.rglob("*")):
            if not src.is_file():
                continue
            dest = paths.workspace / folder / src.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() or dest.is_symlink():
                continue
            if src.suffix == ".json":
                value = relocate_json(json.loads(src.read_text(encoding="utf-8")), paths)
                dest.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
            elif src.suffix == ".lis":
                dest.write_text("\n".join(relocate_string(s, paths) for s in src.read_text().splitlines()) + "\n")
            else:
                dest.symlink_to(src.resolve())
    for relative in ["work/supplement/prior_solved.pvl"]:
        src = paths.seed_workspace / relative
        if not src.is_file():
            raise FileNotFoundError(src)
        dest = paths.workspace / relative
        if not dest.exists():
            dest.symlink_to(src.resolve())
    labels = paths.seed_workspace / "outputs/NAC_ShadowCam_official_candidates"
    for src in labels.glob("*_official_label.xml"):
        dest = paths.workspace / "outputs/NAC_ShadowCam_official_candidates" / src.name
        if not dest.exists():
            dest.symlink_to(src.resolve())
    print("Imported reference metadata; large seed files are linked as inputs.")


def environment(paths):
    env = os.environ.copy()
    env.update(
        LUNAR_PROJECT_CONFIG=str(paths.config_file),
        LUNAR_WORKSPACE=str(paths.workspace),
        LUNAR_SEED_CAMERA_PROJECT=str(paths.seed_camera_project),
        LUNAR_ISIS_ROOT=str(paths.isis_root),
        LUNAR_ISIS_DATA=str(paths.isis_data),
        ISISROOT=str(paths.isis_root), ISISDATA=str(paths.isis_data),
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
    )
    env["PATH"] = str(paths.isis_root / "bin") + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = str(REPO) + os.pathsep + env.get("PYTHONPATH", "")
    return env


def stage_commands(stage, paths):
    folder = paths.workspace / "outputs/NAC_ShadowCam_supplement"
    if stage == "compile":
        includes = ["isis", "cspice", "eigen3", "tnt", "jama", "qt6", "qt6/QtCore",
                    "qt6/QtXml", "qt6/QtGui", "qt6/QtWidgets", "qt6/QtCore5Compat"]
        common = ["g++", "-std=c++17", "-O3", "-fPIC", "-I" + str(paths.isis_root / "include")]
        common.extend("-I" + str(paths.isis_root / "include" / item) for item in includes)
        result = []
        for name in ["map_back", "image_rays"]:
            result.append(common + [str(paths.workspace / "work/supplement" / (name + ".cpp")),
                "-L" + str(paths.isis_root / "lib"), "-Wl,-rpath," + str(paths.isis_root / "lib"),
                "-lisis", "-lcore", "-lQt6Core", "-o", str(paths.workspace / "work/supplement" / name)])
        return result
    if stage == "apply":
        return [["jigsaw", "fromlist=" + str(folder / "all_images.lis"),
                 "adjustment_input=" + str(folder / "trial1/run__adjustment_out.h5")]]
    if stage == "reference-network":
        return [["cnetbin2pvl", "from=" + str(paths.workspace / "outputs/NAC_ShadowCam_auto_BA/nac/solved.net"),
                 "to=" + str(paths.workspace / "work/supplement/prior_solved.pvl")]]
    file, arguments, _ = STAGES[stage]
    script = paths.workspace / workspace_program(file)
    args = list(arguments)
    if stage in ("solve-initial", "solve-final"):
        args[0] = str(folder / args[0])
    return [["bash" if script.suffix == ".sh" else sys.executable, str(script), *args]]


def required_inputs(stage, paths):
    r = paths.workspace
    f = r / "outputs/NAC_ShadowCam_supplement"
    needed = {
        "prepare": [paths.raw_cubes, paths.isis_data],
        "matching-maps": [f / "initial_cubs", r / "outputs/NAC_ShadowCam_auto_BA/NAC_reference_10m.tif"],
        "match": [f / "matching_orthos", r / "outputs/NAC_ShadowCam_23scene_2m/DOMs"],
        "merge": [r / "work/supplement/tracks_4m.json", r / "outputs/NAC_ShadowCam_auto_BA/NAC_reference_10m.tif"],
        "network": [r / "work/supplement/map_back", r / "work/supplement/tracks_all.json",
                    r / "work/supplement/nac_gcps_all.json", r / "work/supplement/prior_solved.pvl",
                    r / "outputs/NAC_ShadowCam_23scene_2m/camera_solution.json"],
        "solve-initial": [f / "combined_input.pvl", f / "all_images.lis"],
        "filter": [f / "combined_input.pvl", f / "trial0/run__residuals.csv"],
        "solve-final": [f / "filtered_input.pvl", f / "all_images.lis"],
        "apply": [f / "trial1/run__adjustment_out.h5", f / "all_images.lis"],
        "evaluate": [r / "work/supplement/image_rays", f / ".camera_applied.json",
                     f / "trial1/run__residuals.csv", f / "new_nac_check_points.json"],
        "project": [f / "accepted_solution.json", f / ".camera_applied.json", f / "working_cubs_initialized.json"],
        "mosaic": [f / "scene_products.json", r / "outputs/NAC_ShadowCam_rim_coverage/rim_check_mask_2m.tif",
                   r / "outputs/NAC_ShadowCam_23scene_2m/valid_ShadowCam_scene_count_2m.tif"],
        "blend": [f / "NAC_ShadowCam_30scene_rim_mosaic_2m.tif", f / "scene_products.json",
                  r / "work/seam_revision/blend_300.npz"],
        "enhance": [r / "outputs/NAC_ShadowCam_seam_revision/NAC_ShadowCam_30scene_rim_mosaic_2m.tif", paths.nac_dom],
        "reference-prepare": [paths.seed_doms, paths.nac_dom,
                              paths.seed_camera_project / "outputs/ShadowCam_full23_jigsaw/jigsaw_final.net"],
        "reference-dom-2m": [paths.nac_dom,
                            r / "outputs/NAC_ShadowCam_auto_BA/adjusted_cubs/M046499489SC.cub",
                            r / "outputs/NAC_ShadowCam_auto_BA/adjusted_cubs/M046654413SC.cub"],
        "reference-network": [r / "outputs/NAC_ShadowCam_auto_BA/nac/solved.net"],
    }
    result = needed.get(stage, [])
    if stage == "prepare" and paths.raw_cubes.is_dir():
        cubes = sorted(paths.raw_cubes.glob("*.cub"))
        if len(cubes) != paths.profile_input_scenes:
            raise ValueError(f"Expected {paths.profile_input_scenes} calibrated input CUBs, found {len(cubes)}.")
        result += [r / "outputs/NAC_ShadowCam_official_candidates" / (p.stem + "_official_label.xml") for p in cubes]
    return result


def check(paths, stage=None, imaging=True):
    missing = []
    for tool in ["jigsaw", "cam2map", "mask", "spiceinit", "cnetpvl2bin"]:
        if not (paths.isis_root / "bin" / tool).is_file():
            missing.append(str(paths.isis_root / "bin" / tool))
    if imaging:
        for module in ["numpy", "cv2", "osgeo", "PIL"]:
            if importlib.util.find_spec(module) is None:
                missing.append("Python module: " + module)
        if importlib.util.find_spec("osgeo") is not None:
            from osgeo import gdal
            if gdal.GetDriverByName("ISIS3") is None:
                missing.append("GDAL ISIS3 driver")
    if stage == "compile" and shutil.which("g++", path=environment(paths)["PATH"]) is None:
        missing.append("C++ compiler: g++")
    if stage:
        missing += [str(p) for p in required_inputs(stage, paths) if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing inputs/dependencies:\n" + "\n".join(missing))
    print("Check passed" + (": " + stage if stage else ""))


def prevent_reapply(paths, stage):
    marker = paths.workspace / "outputs/NAC_ShadowCam_supplement/.camera_applied.json"
    if marker.exists() and stage in {"network", "solve-initial", "solve-final", "apply"}:
        raise RuntimeError(
            "Camera corrections have already been applied in this workspace. "
            "Use a fresh working directory and unmodified input camera copies for another bundle solution."
        )


def execute(stage, paths, dry_run=False):
    commands = stage_commands(stage, paths)
    for command in commands:
        print(shlex.join(command), flush=True)
    if dry_run:
        return
    prevent_reapply(paths, stage)
    if not (paths.workspace / ".lunar_project.json").exists():
        raise RuntimeError("Initialize the workspace first: python run.py init")
    check(paths, stage)
    for command in commands:
        subprocess.run(command, cwd=paths.workspace, env=environment(paths), check=True)
    if stage == "apply":
        f = paths.workspace / "outputs/NAC_ShadowCam_supplement"
        h5 = f / "trial1/run__adjustment_out.h5"
        (f / ".camera_applied.json").write_text(json.dumps({"h5": str(h5), "sha256": digest(h5)}, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(REPO / "config.toml"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="List executable stages; configuration is not required.")
    sub.add_parser("init", help="Install program copies and small reference-case assets.")
    sub.add_parser("import-seed", help="Import reference metadata and link large seed inputs.")
    c = sub.add_parser("check", help="Check dependencies and stage inputs.")
    c.add_argument("--stage", choices=STAGES)
    p = sub.add_parser("run", help="Run one stage, or print commands without executing.")
    p.add_argument("stage", choices=STAGES)
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("program", help="Run an auxiliary Python/shell program inside the configured workspace.")
    p.add_argument("filename", choices=[Path(m["file"]).name for m in manifest()
                                       if Path(m["file"]).suffix in (".py", ".sh")])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("arguments", nargs="*")
    args = parser.parse_args(argv)
    if args.command == "list":
        for stage, (_, _, description) in STAGES.items():
            print(f"{stage:25} {description}")
        return 0
    paths = ProjectPaths(args.config)
    if args.command == "init":
        initialize(paths)
    elif args.command == "import-seed":
        import_seed(paths)
    elif args.command == "check":
        check(paths, args.stage)
    elif args.command == "run":
        execute(args.stage, paths, args.dry_run)
    elif args.command == "program":
        if args.filename in ("solve_bundle.sh", "build_control_network.py"):
            raise ValueError("Use the named run stage for control-network construction and bundle adjustment.")
        script = paths.workspace / workspace_program(args.filename)
        command = ["bash" if script.suffix == ".sh" else sys.executable, str(script), *args.arguments]
        print(shlex.join(command), flush=True)
        if not args.dry_run:
            if not (paths.workspace / ".lunar_project.json").exists():
                raise RuntimeError("Initialize the workspace first.")
            subprocess.run(command, cwd=paths.workspace, env=environment(paths), check=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
