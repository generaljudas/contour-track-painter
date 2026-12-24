"""Concrete installation plans for reviewed Contour overlays."""
import hashlib
from pathlib import Path
from project import game, read
from painter import DATA, packed, write_atomic
from scene import fingerprint
from deployment import RECEIPT, closed, digest, validate_root
from menu_swap import require_file, switch

def prepare(folder):
    source=Path(folder).resolve(strict=True)
    if source.parent!=(DATA/"builds").resolve():raise ValueError("Choose a completed Contour build folder.")
    audit=read(source/"audit.json");snapshot=read(source/"project.trackpaint.json")
    if audit.get('new_stage'):
        from new_stage_install import prepare as prepare_imported
        return prepare_imported(source)
    if audit.get('include_baseline'):
        from scenery_audit import verify_coverage
        verify_coverage(audit,snapshot)
    g=game();mods=validate_root(g.paks/"~mods")
    if g.build!=audit["game_build"]:raise ValueError("Game build changed.")
    owner=read(RECEIPT)
    if Path(owner["destination"])!=mods:raise ValueError("Installed ownership directory differs.")
    from build_modes import prefix as stage_prefix, version
    prefix=stage_prefix(audit['stage'])
    stems={Path(n).stem for n in audit['files']}
    if len(stems)!=1:raise ValueError('Expected one complete Contour container trio.')
    stem=stems.pop();incoming_version=version(audit['stage'],stem)
    if set(audit["files"])!={stem+ext for ext in (".pak",".utoc",".ucas")}:raise ValueError("Unexpected output file list.")
    incoming={}
    for name in audit["files"]:
        f=source/name
        if (mods/name).exists():raise ValueError("A Contour overlay is already installed. Restore it before installing this revision.")
        incoming[name]={"bytes":f.stat().st_size,"sha256":digest(f)}
    from stagegen.extract.iostore import Container
    candidate=Container(str(source/(stem+".utoc")))
    if set(candidate.files)!=set(audit["chunks"]):raise ValueError("Built chunk list changed.")
    for path in candidate.files:
        if hashlib.sha256(candidate.read(path)).hexdigest()!=audit["chunks"][path]:raise ValueError("Built chunk changed.")
    # All source providers stay covered by their ownership record at apply time.
    for provider in audit["providers"]:
        if provider["source"] not in owner["files"]:raise ValueError("Source provider is outside the managed stage receipt.")
        archive=Container(str(mods/provider["source"]))
        if hashlib.sha256(archive.read(provider["path"])).hexdigest()!=provider["prior_sha256"]:
            raise ValueError("Installed source changed after this build: "+provider["path"])
    targets=set(candidate.files)
    for f in mods.glob("*.utoc"):
        other=Container(str(f))
        if targets.intersection(other.files) and f.name not in owner["files"]:
            raise ValueError("An unmanaged overlay conflicts with this build: "+f.name)
    owned={n:{"bytes":(mods/n).stat().st_size,"sha256":h} for n,h in owner["files"].items()}
    outgoing={n:r for n,r in owned.items() if n.startswith(prefix+'_')}
    backup=source/"backup"
    if outgoing:
        if len(outgoing)!=3:raise ValueError("The installed painted overlay is incomplete.")
        old_stems={Path(n).stem for n in outgoing}
        if len(old_stems)!=1 or incoming_version<=version(audit['stage'],old_stems.pop()):
            raise ValueError('Build a newer container revision before replacing the installed painting.')
        matches=[]
        for folder in (DATA/"builds").iterdir():
            receipt=folder/"installation.json"
            if receipt.is_file() and read(receipt).get("files")==outgoing and all((folder/n).is_file() for n in outgoing):
                matches.append(folder)
        if len(matches)!=1:raise ValueError("An unambiguous recoverable prior painting build is required.")
        backup=matches[0]
        for n,r in outgoing.items():require_file(backup/n,r)
    retain={n:r for n,r in owned.items() if n not in outgoing}
    plan={"build":g.build,"destination":str(mods),"source":str(source),
        "actions":{"remove":outgoing,"install":incoming},"retain":retain,"backup":str(backup),
        "project_revision":audit["revision"],"stage":audit["stage"],
        "physical_destination":str(mods.resolve()),
        "painting_revision":audit.get('project_sha256',fingerprint(snapshot)),
        "painted_placements":len(snapshot["added"]),"menu_tables_changed":0,
        "representation":audit.get("representation","baked"),
        "scenery_audit":dict(
            full_baseline_conversion=audit.get('include_baseline',False),
            original_objects=audit.get('baseline_total_instances'),
            original_native=audit.get('baseline_native_instances'),
            original_baked_remaining=audit.get('baseline_baked_instances_remaining'),
            checked_cells=audit.get('scenery_coverage',{}).get('original_scenery_cells_checked')
        ) if audit.get('scenery_coverage') else None,
        "retained_verification":"Managed ownership receipt and file sizes; incoming, outgoing and rollback files use SHA-256.",
        "packages":sorted(audit["chunks"]),"providers":audit["providers"]}
    token=fingerprint(plan)[:16];plan={"plan_id":token,**plan}
    file=source/"install-plan.json";write_atomic(file,packed(plan))
    return plan

def apply(file,approval,*,replace_content=None):
    file=Path(file).resolve(strict=True);plan=read(file)
    if plan.get('kind')=='contour-lidar-stage/1':
        from new_stage_install import apply as apply_imported
        return apply_imported(file,approval,replace_content=replace_content)
    content={k:v for k,v in plan.items() if k!="plan_id"}
    if approval!=plan["plan_id"] or fingerprint(content)[:16]!=approval:raise ValueError("Approve the exact plan ID.")
    g=game();mods=validate_root(g.paks/"~mods")
    if mods!=Path(plan["destination"]) or g.build!=plan["build"]:raise ValueError("Game installation changed.")
    closed()
    source=Path(plan["source"]);outgoing=plan["actions"]["remove"];incoming=plan["actions"]["install"]
    if file.parent!=source or source.parent!=(DATA/"builds").resolve():raise ValueError("Unexpected install plan scope.")
    if any(Path(n).name!=n or not n.startswith("pakchunk99-ContourPaint") for n in incoming):raise ValueError("Unexpected install file.")
    from build_modes import version
    incoming_stems={Path(n).stem for n in incoming}
    if len(incoming_stems)!=1:raise ValueError('Unexpected incoming overlay scope.')
    incoming_stem=incoming_stems.pop();new_version=version(plan['stage'],incoming_stem)
    if set(incoming)!={incoming_stem+e for e in ('.pak','.utoc','.ucas')}:raise ValueError('Incomplete incoming overlay.')
    if outgoing:
        old_stems={Path(n).stem for n in outgoing}
        if len(old_stems)!=1:raise ValueError('Unexpected outgoing overlay scope.')
        old_stem=old_stems.pop()
        if set(outgoing)!={old_stem+e for e in ('.pak','.utoc','.ucas')} or new_version<=version(plan['stage'],old_stem):
            raise ValueError('Unexpected outgoing overlay scope.')
    backup=Path(plan.get("backup",source/"backup"))
    if outgoing and backup.resolve().parent!=(DATA/"builds").resolve():raise ValueError("Unexpected rollback location.")
    for name,record in incoming.items():require_file(source/name,record)
    from stagegen.extract.iostore import Container
    for provider in plan["providers"]:
        archive=Container(str(mods/provider["source"]))
        if hashlib.sha256(archive.read(provider["path"])).hexdigest()!=provider["prior_sha256"]:
            raise ValueError("Installed source changed since approval: "+provider["path"])
    owned=set(outgoing)|set(plan["retain"])
    for candidate in mods.glob("*.utoc"):
        if candidate.name not in owned and set(Container(str(candidate)).files).intersection(plan["packages"]):
            raise ValueError("An unmanaged overlay now conflicts with the approved build: "+candidate.name)
    # Reuse the managed installer, including copied-file hashes and rollback on failure.
    switch(mods,outgoing,incoming,backup,source,RECEIPT,False,plan["retain"],fast_retained=True)
    for name,record in incoming.items():require_file(mods/name,record)
    receipt={"plan_id":approval,"destination":str(mods),"files":incoming,"source":str(source),
             "stage":plan["stage"],"state":"installed"}
    write_atomic(source/"installation.json",packed(receipt))
    return receipt

def restore(file,approval):
    file=Path(file).resolve(strict=True);plan=read(file)
    if plan.get('kind')=='contour-lidar-stage/1':
        from new_stage_install import restore as restore_imported
        return restore_imported(file,approval)
    content={k:v for k,v in plan.items() if k!="plan_id"}
    if approval!=plan["plan_id"] or fingerprint(content)[:16]!=approval:raise ValueError("Approve the exact plan ID.")
    source=Path(plan["source"])
    if source!=file.parent or source.parent!=(DATA/"builds").resolve():raise ValueError("Unexpected restore scope.")
    g=game();mods=validate_root(g.paks/"~mods")
    if mods!=Path(plan["destination"]) or g.build!=plan["build"]:raise ValueError("Game installation changed.")
    closed()
    backup=Path(plan.get("backup",source/"backup"))
    switch(mods,plan["actions"]["install"],plan["actions"]["remove"],source,backup,RECEIPT,False,plan["retain"],fast_retained=True)
    return {"state":"restored","plan_id":approval}

